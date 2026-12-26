"""Standings, cached for a moment so that many players can poll them cheaply."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import tournaments as contract
from app.contract.common import Id
from app.game import clock
from app.identity.models import User
from app.tournaments import play, rules, service
from app.tournaments.models import TournamentEntry, TournamentRow

DELETED_NAME = "Deleted player"
_CACHED_MAX = 1000


@dataclass(frozen=True)
class Row:
    user_id: uuid.UUID | None
    display_name: str
    solved: int
    last_solve_ms: int | None
    place: int | None
    """Null while the result is not counted."""


@dataclass(frozen=True)
class Table:
    until: datetime
    final: bool
    count: int
    top: list[Row]
    by_user: dict[uuid.UUID, Row]


_cache: dict[uuid.UUID, Table] = {}
_locks: dict[uuid.UUID, asyncio.Lock] = {}


def reset() -> None:
    _cache.clear()
    _locks.clear()


async def _read(db: AsyncSession, tournament: TournamentRow) -> Table:
    found = (
        await db.execute(
            select(
                TournamentEntry.user_id,
                User.display_name,
                TournamentEntry.solved_count,
                TournamentEntry.last_solve_ms,
                TournamentEntry.review,
                TournamentEntry.final_place,
            )
            .outerjoin(User, User.id == TournamentEntry.user_id)
            .where(TournamentEntry.tournament_id == tournament.id)
        )
    ).all()
    final = tournament.finalized_at is not None
    counted = [r for r in found if r.review not in ("pending", "rejected")]
    if final:
        place_of = {id(r): r.final_place for r in counted}
    else:
        places = rules.places([(r.solved_count, r.last_solve_ms) for r in counted])
        place_of = {id(r): place for r, place in zip(counted, places, strict=True)}
    rows = [
        Row(
            user_id=r.user_id,
            display_name=r.display_name or DELETED_NAME,
            solved=r.solved_count,
            last_solve_ms=r.last_solve_ms,
            place=place_of.get(id(r)),
        )
        for r in found
    ]
    ranked = sorted(
        (r for r in rows if r.place is not None), key=lambda r: (r.place, r.display_name)
    )
    return Table(
        until=clock.now() + rules.STANDINGS_CACHE,
        final=final,
        count=len(rows),
        top=ranked[: rules.TOP],
        by_user={r.user_id: r for r in rows if r.user_id is not None},
    )


async def _table(db: AsyncSession, tournament: TournamentRow, user_id: uuid.UUID | None) -> Table:
    """user_id: a player who must be in it, if they joined."""

    def fresh() -> Table | None:
        table = _cache.get(tournament.id)
        if table is None or clock.now() >= table.until:
            return None
        if table.final != (tournament.finalized_at is not None):
            return None
        if user_id is not None and user_id not in table.by_user:
            return None
        return table

    if table := fresh():
        return table
    # One read at a time per tournament, however many ask at once.
    async with _locks.setdefault(tournament.id, asyncio.Lock()):
        if table := fresh():
            return table
        table = await _read(db, tournament)
        if len(_cache) >= _CACHED_MAX:
            reset()
        _cache[tournament.id] = table
        return table


def _standing(row: Row, user_id: uuid.UUID) -> contract.Standing:
    return contract.Standing(
        place=row.place,
        display_name=row.display_name,
        solved=row.solved,
        last_solve_ms=row.last_solve_ms,
        you=row.user_id == user_id,
    )


async def standings(db: AsyncSession, user: User, tournament_id: Id) -> contract.Standings:
    tournament = await service.load(db, tournament_id)
    entry = await service.require_visible(db, tournament, user)
    status = service.status_of(tournament, clock.now())
    table = await _table(db, tournament, user.id if entry else None)
    started = status in ("running", "ended")
    mine = table.by_user.get(user.id) if started else None
    return contract.Standings(
        tournament_id=str(tournament.id),
        status=status,
        final=table.final,
        participant_count=table.count,
        top=[_standing(row, user.id) for row in table.top] if started else [],
        you=None if mine is None else _standing(mine, user.id),
        review_notice=play.review_notice(entry),
    )
