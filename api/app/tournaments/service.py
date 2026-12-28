"""Creating, finding, joining, starting and cancelling tournaments."""

import logging
import secrets
import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.contract import tournaments as contract
from app.contract.common import Id
from app.errors import ApiError
from app.game import clock
from app.identity import ratelimit as limits
from app.identity.models import User
from app.notifications import dispatch as notifications
from app.tournaments import bank, rules
from app.tournaments.models import TournamentEntry, TournamentPuzzle, TournamentRow

log = logging.getLogger(__name__)
_warned: set[date] = set()

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CREATES_PER_USER = limits.Limit("tournament-create-user", 10, limits.HOUR)
# Lookups and wrong codes are limited so that join codes cannot be guessed.
LOOKUPS_PER_USER = limits.Limit("tournament-lookup-user", 30, 10 * limits.MINUTES)
LOOKUPS_PER_IP = limits.Limit("tournament-lookup-ip", 60, 10 * limits.MINUTES)


def not_found() -> ApiError:
    return ApiError(404, "not_found", "There is no such tournament.")


def status_of(tournament: TournamentRow, now: datetime) -> contract.TournamentStatus:
    if tournament.cancelled_at is not None:
        return "cancelled"
    if now < tournament.starts_at:
        return "upcoming"
    # At the very moment of the end, it is over.
    return "running" if now < tournament.ends_at else "ended"


def join_closes_at(tournament: TournamentRow) -> datetime:
    return max(tournament.starts_at, tournament.ends_at - rules.JOIN_CLOSES_BEFORE_END)


async def load(db: AsyncSession, tournament_id: Id, *, lock: str | None = None) -> TournamentRow:
    """lock: "share" or "update", held until the transaction ends."""
    try:
        parsed = uuid.UUID(tournament_id)
    except ValueError:
        raise not_found() from None
    if str(parsed) != tournament_id:
        raise not_found()
    query = select(TournamentRow).where(TournamentRow.id == parsed)
    if lock:
        query = query.with_for_update(read=lock == "share")
    tournament = await db.scalar(query.execution_options(populate_existing=True))
    if tournament is None:
        raise not_found()
    return tournament


async def entry_of(
    db: AsyncSession, tournament: TournamentRow, user: User, *, lock: bool = False
) -> TournamentEntry | None:
    query = select(TournamentEntry).where(
        TournamentEntry.tournament_id == tournament.id, TournamentEntry.user_id == user.id
    )
    if lock:
        query = query.with_for_update()
    return await db.scalar(query.execution_options(populate_existing=True))


async def require_visible(
    db: AsyncSession, tournament: TournamentRow, user: User
) -> TournamentEntry | None:
    """A private tournament exists only for its host and players. Returns the caller's entry."""
    entry = await entry_of(db, tournament, user)
    if tournament.kind == "private" and entry is None and tournament.host_id != user.id:
        raise not_found()
    return entry


async def views(
    db: AsyncSession, tournaments: list[TournamentRow], user: User
) -> list[contract.Tournament]:
    ids = [t.id for t in tournaments]
    counts = dict(
        (
            await db.execute(
                select(TournamentEntry.tournament_id, func.count())
                .where(TournamentEntry.tournament_id.in_(ids))
                .group_by(TournamentEntry.tournament_id)
            )
        ).all()
    )
    joined = set(
        await db.scalars(
            select(TournamentEntry.tournament_id).where(
                TournamentEntry.tournament_id.in_(ids), TournamentEntry.user_id == user.id
            )
        )
    )
    now = clock.now()
    return [
        contract.Tournament(
            tournament_id=str(t.id),
            name=t.name,
            kind=t.kind,
            difficulty=t.difficulty,
            status=status_of(t, now),
            starts_at=t.starts_at,
            ends_at=t.ends_at,
            join_closes_at=join_closes_at(t),
            participant_count=counts.get(t.id, 0),
            joined=t.id in joined,
            is_host=t.host_id == user.id,
            join_code=t.join_code if t.id in joined or t.host_id == user.id else None,
            results_final=t.finalized_at is not None,
            server_time=now,
        )
        for t in tournaments
    ]


async def view(db: AsyncSession, tournament: TournamentRow, user: User) -> contract.Tournament:
    return (await views(db, [tournament], user))[0]


async def list_tournaments(db: AsyncSession, user: User) -> contract.TournamentList:
    mine = select(TournamentEntry.tournament_id).where(TournamentEntry.user_id == user.id)
    rows = list(
        await db.scalars(
            select(TournamentRow)
            .where(
                TournamentRow.ends_at > clock.now() - rules.LISTED_AFTER_END,
                or_(
                    TournamentRow.kind == "public",
                    TournamentRow.host_id == user.id,
                    TournamentRow.id.in_(mine),
                ),
            )
            # If there are ever more, the oldest are left out.
            .order_by(TournamentRow.starts_at.desc(), TournamentRow.id)
            .limit(100)
        )
    )
    return contract.TournamentList(items=await views(db, rows[::-1], user))


async def get(db: AsyncSession, user: User, tournament_id: Id) -> contract.Tournament:
    tournament = await load(db, tournament_id)
    await require_visible(db, tournament, user)
    return await view(db, tournament, user)


async def get_by_code(db: AsyncSession, user: User, join_code: str) -> contract.Tournament:
    tournament = await db.scalar(
        select(TournamentRow).where(
            TournamentRow.join_code == join_code,
            TournamentRow.cancelled_at.is_(None),
            TournamentRow.ends_at > clock.now(),
        )
    )
    if tournament is None:
        raise not_found()
    return await view(db, tournament, user)


def _add_sequence(db: AsyncSession, tournament: TournamentRow, puzzles: list[uuid.UUID]) -> None:
    db.add_all(
        TournamentPuzzle(tournament_id=tournament.id, position=position, puzzle_id=puzzle_id)
        for position, puzzle_id in enumerate(puzzles)
    )


async def _new_code(db: AsyncSession) -> str:
    """Call under bank.lock."""
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if await db.scalar(select(TournamentRow.id).where(TournamentRow.join_code == code)) is None:
            return code


def _entry(tournament: TournamentRow, user: User) -> TournamentEntry:
    # When it was joined decides whether a reminder is sent (app/notifications/rules.py).
    return TournamentEntry(
        tournament_id=tournament.id, user_id=user.id, entry_ms=[], created_at=clock.now()
    )


async def create(
    db: AsyncSession, user: User, request: contract.CreateTournamentRequest
) -> contract.Tournament:
    now = clock.now()
    starts_at = request.starts_at or now + rules.DEFAULT_START_DELAY
    if not now <= starts_at <= now + rules.SCHEDULE_AHEAD:
        raise ApiError(422, "validation_error", "The start must be within the next 7 days.")
    limits.check(CREATES_PER_USER, str(user.id))
    # One creation at a time per host, so that the limit holds.
    locked = await db.scalar(
        select(User.id).where(User.id == user.id).with_for_update(key_share=True)
    )
    if locked is None:
        raise ApiError(401, "unauthorized", "You are not signed in.")
    hosted = await db.scalar(
        select(func.count()).where(
            TournamentRow.host_id == user.id,
            TournamentRow.cancelled_at.is_(None),
            TournamentRow.ends_at > now,
        )
    )
    if hosted >= rules.HOSTED_OPEN_MAX:
        raise ApiError(409, "limit_reached", "You already host as many tournaments as allowed.")
    await bank.lock(db)
    puzzles = await bank.choose(db, "private", request.difficulty, request.length_minutes)
    if puzzles is None:
        raise ApiError(503, "service_unavailable", "There are not enough puzzles for this.")
    tournament = TournamentRow(
        id=uuid.uuid4(),
        name=request.name,
        kind="private",
        host_id=user.id,
        join_code=await _new_code(db),
        difficulty=request.difficulty,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=request.length_minutes),
    )
    db.add(tournament)
    await db.flush()
    _add_sequence(db, tournament, puzzles)
    db.add(_entry(tournament, user))
    await db.commit()
    return await view(db, tournament, user)


async def join(
    db: AsyncSession, user: User, tournament_id: Id, join_code: str | None, address: str
) -> contract.Tournament:
    # Locked, so that the number of players and the start stay as checked.
    tournament = await load(db, tournament_id, lock="update")
    entry = await entry_of(db, tournament, user)
    if entry is None:
        if tournament.kind == "public":
            if user.is_guest:
                raise ApiError(403, "forbidden", "Public tournaments need an account.")
        elif tournament.host_id != user.id:
            keys = ((LOOKUPS_PER_IP, address), (LOOKUPS_PER_USER, str(user.id)))
            # Asked first: once used up, not even the right code is told apart.
            if any(limits.rate_limiter.exhausted(limit, key) for limit, key in keys):
                raise ApiError(429, "rate_limited", "Too many attempts. Try again later.")
            if join_code != tournament.join_code:
                for limit, key in keys:
                    limits.rate_limiter.hit(limit, key)
                raise not_found()
        now = clock.now()
        if status_of(tournament, now) in ("cancelled", "ended"):
            raise ApiError(409, "tournament_not_running", "This tournament is over.")
        if now >= join_closes_at(tournament):
            raise ApiError(409, "join_closed", "It is too late to join this tournament.")
        if tournament.kind == "private":
            players = await db.scalar(
                select(func.count()).where(TournamentEntry.tournament_id == tournament.id)
            )
            if players >= rules.PRIVATE_PLAYERS_MAX:
                raise ApiError(409, "limit_reached", "This tournament is full.")
        db.add(_entry(tournament, user))
        await db.commit()
    return await view(db, tournament, user)


async def _hosted(db: AsyncSession, user: User, tournament_id: Id) -> TournamentRow:
    tournament = await load(db, tournament_id, lock="update")
    await require_visible(db, tournament, user)
    if tournament.host_id != user.id:
        raise ApiError(403, "forbidden", "Only the host can do that.")
    return tournament


async def start(db: AsyncSession, user: User, tournament_id: Id) -> contract.Tournament:
    """Starts early. Repeating it, or starting what is about to start, changes nothing."""
    tournament = await _hosted(db, user, tournament_id)
    now = clock.now()
    status = status_of(tournament, now)
    if status == "cancelled" or status == "ended":
        raise ApiError(409, "tournament_not_running", "This tournament is over.")
    starts_at = now + rules.EARLY_START_DELAY
    early = starts_at < tournament.starts_at
    if early:
        tournament.ends_at = starts_at + (tournament.ends_at - tournament.starts_at)
        tournament.starts_at = starts_at
    await db.commit()
    if early:
        notifications.started_early(tournament.id)
    return await view(db, tournament, user)


async def cancel(db: AsyncSession, user: User, tournament_id: Id) -> contract.Tournament:
    tournament = await _hosted(db, user, tournament_id)
    now = clock.now()
    if tournament.cancelled_at is None:
        if now >= tournament.starts_at:
            raise ApiError(409, "tournament_started", "It has started: it cannot be cancelled.")
        tournament.cancelled_at = now
    await db.commit()
    return await view(db, tournament, user)


async def ensure_public(db_factory) -> int:
    """Creates the daily public tournaments that are missing. Returns how many.

    Safe to run at any time and from several places: there is one per day.
    """
    if not settings.tournament_daily_time:
        return 0
    at = time.fromisoformat(settings.tournament_daily_time)
    now = clock.now()
    created = 0
    for ahead in range(settings.tournament_days_ahead + 1):
        day = now.date() + timedelta(days=ahead)
        starts_at = datetime.combine(day, at, UTC)
        # A day that was missed while the server was down is not made up for.
        if starts_at <= now:
            continue
        async with db_factory() as db, db.begin():
            await bank.lock(db)
            exists = select(TournamentRow.id).where(TournamentRow.public_date == day)
            if await db.scalar(exists) is not None:
                continue
            puzzles = await bank.choose(db, "public", rules.PUBLIC_DIFFICULTY, rules.PUBLIC_MINUTES)
            if puzzles is None:
                # Tried again every few seconds, but said once.
                if day not in _warned:
                    _warned.add(day)
                    log.warning("Not enough room puzzles for the public tournament of %s", day)
                continue
            tournament = TournamentRow(
                id=uuid.uuid4(),
                name=f"Daily tournament, {day.day} {day:%B}",
                kind="public",
                difficulty=rules.PUBLIC_DIFFICULTY,
                starts_at=starts_at,
                ends_at=starts_at + timedelta(minutes=rules.PUBLIC_MINUTES),
                public_date=day,
            )
            db.add(tournament)
            await db.flush()
            _add_sequence(db, tournament, puzzles)
            created += 1
    return created
