"""A player's own numbers. Days are UTC days, for everyone the same."""

import uuid
from datetime import date, timedelta

from sqlalchemy import (
    CompoundSelect,
    Date,
    DateTime,
    Integer,
    String,
    Uuid,
    cast,
    func,
    literal,
    null,
    select,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import stats as contract
from app.game import clock
from app.game.models import SoloGameRow
from app.identity.models import User
from app.live.models import LiveGame, LiveSeat
from app.puzzles.models import Puzzle
from app.xp import rules, service
from app.xp.models import PlayerXp, XpAward


def streaks(days: list[date], today: date) -> tuple[int, int]:
    """(current, longest) from the days with a finished game, ascending and distinct.

    The current streak still stands on a day without a game yet: it ends when a whole
    day has passed without one.
    """
    longest = run = 0
    previous = None
    for day in days:
        run = run + 1 if previous == day - timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    alive = previous is not None and previous >= today - timedelta(days=1)
    return (run if alive else 0), longest


async def _days(db: AsyncSession, user_id: uuid.UUID) -> list[date]:
    day = cast(func.timezone("UTC", XpAward.earned_at), Date)
    return list(
        await db.scalars(
            select(day)
            .where(XpAward.user_id == user_id, XpAward.source_kind.in_(service.GAME_KINDS))
            .distinct()
            .order_by(day)
        )
    )


async def player_stats(db: AsyncSession, user: User) -> contract.PlayerStats:
    total = await db.scalar(select(PlayerXp.total).where(PlayerXp.user_id == user.id)) or 0
    level = rules.level_for(total)
    current, longest = streaks(await _days(db, user.id), clock.now().date())
    rows = (
        await db.execute(
            select(
                Puzzle.difficulty,
                SoloGameRow.status,
                func.count().label("games"),
                func.count(SoloGameRow.puzzle_id.distinct()).label("levels"),
                func.min(SoloGameRow.elapsed_ms)
                .filter(SoloGameRow.hints_used == 0, SoloGameRow.client_result_id.is_(None))
                .label("best"),
                # An offline game has no known time.
                func.round(
                    func.avg(SoloGameRow.elapsed_ms).filter(SoloGameRow.client_result_id.is_(None))
                ).label("average"),
                func.sum(SoloGameRow.elapsed_ms).label("time"),
            )
            .join(Puzzle, Puzzle.id == SoloGameRow.puzzle_id)
            .where(SoloGameRow.user_id == user.id)
            .group_by(Puzzle.difficulty, SoloGameRow.status)
        )
    ).all()
    finished = {row.difficulty: row for row in rows if row.status == "finished"}
    difficulties = []
    for difficulty in rules.SOLO:
        row = finished.get(difficulty)
        difficulties.append(
            contract.DifficultyStats(
                difficulty=difficulty,
                finished=row.games if row else 0,
                levels_completed=row.levels if row else 0,
                best_time_ms=row.best if row else None,
                average_time_ms=int(row.average) if row and row.average is not None else None,
            )
        )

    def games(status: str) -> int:
        return sum(row.games for row in rows if row.status == status)

    live = await _live_counts(db, user.id)
    start = rules.xp_for_level(level)
    return contract.PlayerStats(
        xp=total,
        level=level,
        level_xp=total - start,
        level_xp_needed=rules.xp_for_level(level + 1) - start,
        current_streak=current,
        longest_streak=longest,
        difficulties=difficulties,
        games_finished=games("finished"),
        games_failed=games("failed"),
        games_abandoned=games("abandoned"),
        play_time_ms=sum(int(row.time) for row in rows),
        races_won=live.get(("race", "won"), 0),
        races_lost=sum(live.get(("race", o), 0) for o in ("lost", "gave_up", "abandoned")),
        coop_solved=live.get(("coop", "solved"), 0),
    )


async def _live_counts(db: AsyncSession, user_id: uuid.UUID) -> dict[tuple[str, str], int]:
    """Finished races and co-op games by (mode, outcome)."""
    rows = await db.execute(
        select(LiveGame.mode, LiveSeat.outcome, func.count())
        .join(LiveGame, LiveGame.id == LiveSeat.game_id)
        .where(
            LiveSeat.user_id == user_id,
            LiveSeat.ended_at.is_not(None),
            LiveGame.status == "finished",
        )
        .group_by(LiveGame.mode, LiveSeat.outcome)
    )
    return {(mode, outcome): count for mode, outcome, count in rows}


_LIVE_DONE = ("won", "lost", "solved")


def _history(user_id: uuid.UUID, limit: int) -> CompoundSelect:
    """The latest `limit` ended games of each sort, each read from its index."""
    solo = (
        select(
            literal("solo").label("kind"),
            SoloGameRow.id.label("game_id"),
            SoloGameRow.puzzle_id.label("level_id"),
            Puzzle.number,
            Puzzle.difficulty,
            SoloGameRow.status.label("status"),
            cast(null(), String).label("outcome"),
            SoloGameRow.elapsed_ms,
            SoloGameRow.client_result_id.is_not(None).label("offline"),
            cast(null(), DateTime(timezone=True)).label("starts_at"),
            SoloGameRow.ended_at,
        )
        .join(Puzzle, Puzzle.id == SoloGameRow.puzzle_id)
        .where(SoloGameRow.user_id == user_id, SoloGameRow.status != "active")
        .order_by(SoloGameRow.ended_at.desc(), SoloGameRow.id.desc())
        .limit(limit)
    )
    live = (
        select(
            LiveGame.mode,
            LiveSeat.game_id,
            cast(null(), Uuid),
            cast(null(), Integer),
            LiveGame.difficulty,
            LiveGame.status,
            LiveSeat.outcome,
            LiveSeat.duration_ms,
            literal(False),
            LiveGame.starts_at,
            LiveSeat.ended_at,
        )
        .join(LiveGame, LiveGame.id == LiveSeat.game_id)
        .where(LiveSeat.user_id == user_id, LiveSeat.ended_at.is_not(None))
        .order_by(LiveSeat.ended_at.desc(), LiveSeat.game_id.desc())
        .limit(limit)
    )
    return union_all(solo, live)


def _history_game(row, xp: int | None) -> contract.HistoryGame:
    status, elapsed = row.status, row.elapsed_ms
    if row.kind != "solo":
        status = "finished" if status == "finished" and row.outcome in _LIVE_DONE else "abandoned"
        if elapsed is None:
            elapsed = max((row.ended_at - row.starts_at) // timedelta(milliseconds=1), 0)
    return contract.HistoryGame(
        game_id=str(row.game_id),
        kind=row.kind,
        level_id=None if row.level_id is None else str(row.level_id),
        number=row.number,
        difficulty=row.difficulty,
        status=status,
        outcome=row.outcome,
        elapsed_ms=elapsed,
        offline=row.offline,
        ended_at=row.ended_at,
        xp=xp,
    )


async def game_history(
    db: AsyncSession, user: User, query: contract.GameHistoryQuery
) -> contract.GameHistoryPage:
    solo = await db.scalar(
        select(func.count())
        .select_from(SoloGameRow)
        .where(SoloGameRow.user_id == user.id, SoloGameRow.status != "active")
    )
    live = await db.scalar(
        select(func.count())
        .select_from(LiveSeat)
        .where(LiveSeat.user_id == user.id, LiveSeat.ended_at.is_not(None))
    )
    total = solo + live
    offset = (query.page - 1) * query.page_size
    rows, earned = [], {}
    # Not asking past the end also keeps an absurd page number out of the database.
    if offset < total:
        both = _history(user.id, offset + query.page_size).subquery()
        rows = (
            await db.execute(
                select(both)
                .order_by(both.c.ended_at.desc(), both.c.game_id.desc())
                .offset(offset)
                .limit(query.page_size)
            )
        ).all()
        awards = await db.execute(
            select(XpAward.source_kind, XpAward.source_id, XpAward.amount).where(
                XpAward.user_id == user.id, XpAward.source_id.in_([r.game_id for r in rows])
            )
        )
        earned = {(kind, source): amount for kind, source, amount in awards}
    return contract.GameHistoryPage(
        items=[_history_game(row, earned.get((row.kind, row.game_id))) for row in rows],
        page=query.page,
        page_size=query.page_size,
        total=total,
    )
