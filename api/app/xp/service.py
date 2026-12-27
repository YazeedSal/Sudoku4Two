"""Adding awards, and reading what a game gave.

award() is the only writer of xp_awards and player_xp. It locks the player's total until
the transaction ends, so awards of one player are added one at a time. A transaction that
awards several players (co-op, tournaments) must do it in the order of their user ids, or
two such transactions can deadlock.
"""

import uuid
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract.xp import XpGain, XpPart
from app.game.models import OfflineLevelRow, SoloGameRow
from app.xp import rules
from app.xp.models import PlayerXp, WeeklyXp, XpAward

SOLO = "solo"
TOURNAMENT = "tournament"
# Kinds whose awards are finished games, which keep a streak going.
GAME_KINDS = (SOLO, "race", "coop", TOURNAMENT)


async def _locked_total(db: AsyncSession, user_id: uuid.UUID) -> PlayerXp:
    await db.execute(insert(PlayerXp).values(user_id=user_id, total=0).on_conflict_do_nothing())
    return await db.scalar(
        select(PlayerXp)
        .where(PlayerXp.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def lock_totals(db: AsyncSession, user_ids: Sequence[uuid.UUID]) -> None:
    """Locks these players' totals until the transaction ends. Give the ids in order."""
    for user_id in user_ids:
        await _locked_total(db, user_id)


async def find_award(
    db: AsyncSession, user_id: uuid.UUID, source_kind: str, source_id: uuid.UUID
) -> XpAward | None:
    return await db.scalar(
        select(XpAward).where(
            XpAward.user_id == user_id,
            XpAward.source_kind == source_kind,
            XpAward.source_id == source_id,
        )
    )


async def award(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    source_kind: str,
    source_id: uuid.UUID,
    reason: str,
    parts: Sequence[rules.Part],
    earned_at: datetime,
) -> bool:
    """Adds an award, unless this player already has one for this source. The caller commits."""
    total = await _locked_total(db, user_id)
    if await find_award(db, user_id, source_kind, source_id) is not None:
        return False
    amount = sum(part.xp for part in parts)
    total.total += amount
    db.add(
        XpAward(
            user_id=user_id,
            source_kind=source_kind,
            source_id=source_id,
            reason=reason,
            amount=amount,
            parts=[asdict(part) for part in parts],
            total_after=total.total,
            earned_at=earned_at,
        )
    )
    weekly = insert(WeeklyXp).values(week=rules.week_of(earned_at), user_id=user_id, total=amount)
    await db.execute(
        weekly.on_conflict_do_update(
            index_elements=[WeeklyXp.week, WeeklyXp.user_id],
            set_={"total": WeeklyXp.total + weekly.excluded.total},
        )
    )
    await db.flush()
    return True


async def award_solo(db: AsyncSession, game: SoloGameRow) -> bool:
    """The award of an ended solo game, if it gets one. game.puzzle must be loaded.

    The history is read from the games, not from the awards, so it does not matter in which
    order games are awarded (see backfill.py).
    """
    if game.status != "finished":
        return False
    others = (
        SoloGameRow.user_id == game.user_id,
        SoloGameRow.puzzle_id == game.puzzle_id,
        SoloGameRow.id != game.id,
    )
    solved_before = select(SoloGameRow.id).where(
        *others, SoloGameRow.status == "finished", SoloGameRow.ended_at <= game.ended_at
    )
    tried_before = select(SoloGameRow.id).where(*others, SoloGameRow.started_at <= game.started_at)
    # A downloaded puzzle could have been studied before the clock ran.
    downloaded_before = select(OfflineLevelRow.user_id).where(
        OfflineLevelRow.user_id == game.user_id,
        OfflineLevelRow.puzzle_id == game.puzzle_id,
        OfflineLevelRow.granted_at <= game.started_at,
    )
    repeat, tried = (
        await db.execute(
            select(solved_before.exists(), tried_before.exists() | downloaded_before.exists())
        )
    ).one()
    parts = rules.solo_parts(
        game.puzzle.difficulty,
        mistakes=game.mistakes,
        elapsed_ms=game.elapsed_ms,
        repeat=repeat,
        first_attempt=not tried,
        hints=game.hints_used,
        offline=game.client_result_id is not None,
    )
    return await award(
        db,
        user_id=game.user_id,
        source_kind=SOLO,
        source_id=game.id,
        reason="solved",
        parts=parts,
        earned_at=game.ended_at,
    )


def gain(row: XpAward) -> XpGain:
    return XpGain(
        amount=row.amount,
        parts=[XpPart(**part) for part in row.parts],
        level_before=rules.level_for(row.total_after - row.amount),
        level_after=rules.level_for(row.total_after),
    )


async def solo_gain(db: AsyncSession, game: SoloGameRow) -> XpGain | None:
    if game.status != "finished":
        return None
    row = await find_award(db, game.user_id, SOLO, game.id)
    return None if row is None else gain(row)


async def recompute_total(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Sets a player's total to the sum of the record. The caller commits."""
    total = await _locked_total(db, user_id)
    total.total = await db.scalar(
        select(func.coalesce(func.sum(XpAward.amount), 0)).where(XpAward.user_id == user_id)
    )
    return total.total
