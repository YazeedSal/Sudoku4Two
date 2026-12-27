"""Levels given out to be played without a connection, and the results sent back.

The device can work the solution out from the clues, and nothing it says about time or
mistakes can be checked. So the server takes one thing from it, a finished grid, which it
checks itself; see xp/rules.py for what that earns and how many a day.
"""

import uuid
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.contract import offline as contract
from app.errors import ApiError
from app.game import clock, hooks
from app.game.models import OfflineLevelRow, SoloGameRow
from app.identity.models import User
from app.puzzles.models import LEVEL_POOL, Puzzle
from app.xp import rules
from app.xp.service import solo_gain


async def download(
    db: AsyncSession, user: User, request: contract.OfflineDownloadRequest
) -> contract.OfflineLevels:
    solved = select(SoloGameRow.puzzle_id).where(
        SoloGameRow.user_id == user.id, SoloGameRow.status == "finished"
    )
    excluded = []
    for level_id in request.exclude:
        try:
            excluded.append(uuid.UUID(level_id))
        except ValueError:
            continue  # Not a level, so there is nothing to leave out.
    puzzles = list(
        await db.scalars(
            select(Puzzle)
            .where(
                Puzzle.pool == LEVEL_POOL,
                Puzzle.difficulty == request.difficulty,
                Puzzle.id.not_in(solved),
                Puzzle.id.not_in(excluded),
            )
            .order_by(Puzzle.number)
            .limit(request.count)
        )
    )
    tickets: dict[uuid.UUID, uuid.UUID] = {}
    if puzzles:
        now = clock.now()
        await db.execute(
            insert(OfflineLevelRow)
            .values(
                [
                    {
                        "user_id": user.id,
                        "puzzle_id": p.id,
                        "ticket": uuid.uuid4(),
                        "granted_at": now,
                    }
                    for p in puzzles
                ]
            )
            .on_conflict_do_nothing()
        )
        rows = await db.execute(
            select(OfflineLevelRow.puzzle_id, OfflineLevelRow.ticket).where(
                OfflineLevelRow.user_id == user.id,
                OfflineLevelRow.puzzle_id.in_([p.id for p in puzzles]),
            )
        )
        tickets = dict(rows.all())
        await db.commit()
    return contract.OfflineLevels(
        levels=[
            contract.OfflineLevel(
                ticket=str(tickets[p.id]),
                level_id=str(p.id),
                difficulty=p.difficulty,
                number=p.number,
                puzzle=p.clues,
            )
            for p in puzzles
        ],
    )


async def _answer(db: AsyncSession, game: SoloGameRow) -> contract.OfflineResult:
    return contract.OfflineResult(
        result_id=str(game.client_result_id),
        game_id=str(game.id),
        xp=await solo_gain(db, game),
    )


def _seconds_to_next_day(now: datetime) -> int:
    tomorrow = datetime.combine(now.date() + timedelta(days=1), time(), UTC)
    return max(int((tomorrow - now).total_seconds()), 1)


async def submit(
    db: AsyncSession, user: User, request: contract.OfflineResultRequest
) -> contract.OfflineResult:
    """Counts a game once, however often and from however many tabs it is sent."""
    unknown = ApiError(404, "not_found", "This level was not downloaded.")
    try:
        ticket = uuid.UUID(request.ticket)
    except ValueError:
        raise unknown from None
    result_id = uuid.UUID(request.result_id)
    # One submission of a player at a time: the daily count and the resend check hold.
    locked = await db.scalar(
        select(User.id).where(User.id == user.id).with_for_update(key_share=True)
    )
    if locked is None:
        raise ApiError(401, "unauthorized", "You are not signed in.")

    grant = await db.scalar(select(OfflineLevelRow).where(OfflineLevelRow.ticket == ticket))
    if grant is None:
        raise unknown
    if grant.user_id != user.id:
        raise ApiError(409, "wrong_player", "This result belongs to another player.")
    puzzle = await db.get_one(Puzzle, grant.puzzle_id)

    earlier = await db.scalar(
        select(SoloGameRow)
        .options(joinedload(SoloGameRow.puzzle, innerjoin=True))
        .where(SoloGameRow.user_id == user.id, SoloGameRow.client_result_id == result_id)
    )
    if earlier is not None:
        if earlier.puzzle_id != puzzle.id or earlier.grid != request.grid:
            raise ApiError(409, "move_id_reused", "This id was used for another result.")
        return await _answer(db, earlier)
    if request.grid != puzzle.solution:
        raise ApiError(409, "wrong_grid", "That is not the solution of this level.")

    now = clock.now()
    today = datetime.combine(now.astimezone(UTC).date(), time(), UTC)
    taken = await db.scalar(
        select(func.count())
        .select_from(SoloGameRow)
        .where(
            SoloGameRow.user_id == user.id,
            SoloGameRow.client_result_id.is_not(None),
            SoloGameRow.ended_at >= today,
        )
    )
    if taken >= rules.OFFLINE_GAMES_PER_DAY:
        raise ApiError(
            429,
            "limit_reached",
            "Enough offline games for today. Send this one again tomorrow.",
            headers={"Retry-After": str(_seconds_to_next_day(now))},
        )

    game = SoloGameRow(
        user_id=user.id,
        puzzle=puzzle,
        puzzle_id=puzzle.id,
        status="finished",
        show_mistakes=False,
        grid=request.grid,
        notes=[0] * 81,
        seq=0,
        mistakes=0,
        hints_used=0,
        elapsed_ms=0,
        clock_at=None,
        started_at=now,
        ended_at=now,
        client_result_id=result_id,
    )
    db.add(game)
    await db.flush()
    await hooks.game_over(db, game)
    answer = await _answer(db, game)
    await db.commit()
    return answer
