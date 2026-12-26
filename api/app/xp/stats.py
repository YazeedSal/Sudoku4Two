"""A player's own numbers. Days are UTC days, for everyone the same."""

import uuid
from datetime import date, timedelta

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import stats as contract
from app.game import clock
from app.game.models import SoloGameRow
from app.identity.models import User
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
                func.min(SoloGameRow.elapsed_ms).label("best"),
                func.round(func.avg(SoloGameRow.elapsed_ms)).label("average"),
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
                average_time_ms=int(row.average) if row else None,
            )
        )

    def games(status: str) -> int:
        return sum(row.games for row in rows if row.status == status)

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
    )


async def game_history(
    db: AsyncSession, user: User, query: contract.GameHistoryQuery
) -> contract.GameHistoryPage:
    where = (SoloGameRow.user_id == user.id, SoloGameRow.status != "active")
    total = await db.scalar(select(func.count()).select_from(SoloGameRow).where(*where))
    offset = (query.page - 1) * query.page_size
    rows = []
    # Not asking past the end also keeps an absurd page number out of the database.
    if offset < total:
        rows = (
            await db.execute(
                select(
                    SoloGameRow.id,
                    SoloGameRow.puzzle_id,
                    Puzzle.number,
                    Puzzle.difficulty,
                    SoloGameRow.status,
                    SoloGameRow.elapsed_ms,
                    SoloGameRow.ended_at,
                    XpAward.amount,
                )
                .join(Puzzle, Puzzle.id == SoloGameRow.puzzle_id)
                .outerjoin(
                    XpAward,
                    (XpAward.user_id == SoloGameRow.user_id)
                    & (XpAward.source_kind == service.SOLO)
                    & (XpAward.source_id == SoloGameRow.id),
                )
                .where(*where)
                .order_by(SoloGameRow.ended_at.desc(), SoloGameRow.id.desc())
                .offset(offset)
                .limit(query.page_size)
            )
        ).all()
    return contract.GameHistoryPage(
        items=[
            contract.HistoryGame(
                game_id=str(row.id),
                level_id=str(row.puzzle_id),
                number=row.number,
                difficulty=row.difficulty,
                status=row.status,
                elapsed_ms=row.elapsed_ms,
                ended_at=row.ended_at,
                xp=row.amount,
            )
            for row in rows
        ],
        page=query.page,
        page_size=query.page_size,
        total=total,
    )
