"""A rough idea of how fast somebody solves one difficulty, to pair players who are alike.

The rule: take the last SAMPLES grids of that difficulty that the player finished, alone or in
a race (a lost race counts as the winner's time and a quarter). Each is measured in doublings
of the time xp/rules.py calls fast: 0 is that time, 1 twice as long, -1 half. The result is the
median, pulled towards DEFAULT while there are few. Without any of that difficulty the other
difficulties serve, and without anything DEFAULT itself.

It is used by the server only and never told to anybody.
"""

import uuid
from math import log2
from statistics import median

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.contract.common import Difficulty
from app.game.models import SoloGameRow
from app.live.models import LiveGame, LiveSeat
from app.puzzles.models import Puzzle
from app.xp import rules

SAMPLES = 10
# A new player: somewhat slower than fast.
DEFAULT = 0.5
# The default weighs as much as this many games.
DEFAULT_WEIGHT = 2
LOST_RACE_FACTOR = 1.25


async def _samples(db: AsyncSession, user_id: uuid.UUID, difficulty: Difficulty | None) -> list:
    """(ended_at, doublings) of the latest finished grids, at most SAMPLES."""
    solo = (
        select(SoloGameRow.ended_at, SoloGameRow.elapsed_ms, Puzzle.difficulty)
        .join(Puzzle, Puzzle.id == SoloGameRow.puzzle_id)
        .where(
            SoloGameRow.user_id == user_id,
            SoloGameRow.status == "finished",
            # A time with hints says little about how fast somebody is.
            SoloGameRow.hints_used == 0,
            # Nor does an offline game, whose time is not known.
            SoloGameRow.client_result_id.is_(None),
        )
        .order_by(SoloGameRow.ended_at.desc())
        .limit(SAMPLES)
    )
    other = aliased(LiveSeat)
    races = (
        select(
            LiveSeat.ended_at,
            LiveSeat.duration_ms,
            other.duration_ms,
            LiveGame.difficulty,
        )
        .join(LiveGame, LiveGame.id == LiveSeat.game_id)
        .join(other, (other.game_id == LiveGame.id) & (other.seat != LiveSeat.seat))
        .where(
            LiveSeat.user_id == user_id,
            LiveGame.mode == "race",
            LiveSeat.outcome.in_(("won", "lost")),
            # Somebody completed the grid: not a race given up.
            (LiveSeat.duration_ms.is_not(None)) | (other.duration_ms.is_not(None)),
        )
        .order_by(LiveSeat.ended_at.desc())
        .limit(SAMPLES)
    )
    if difficulty is not None:
        solo = solo.where(Puzzle.difficulty == difficulty)
        races = races.where(LiveGame.difficulty == difficulty)

    found = [(ended, ms, level) for ended, ms, level in await db.execute(solo)]
    for ended, mine, theirs, level in await db.execute(races):
        ms = mine if mine is not None else theirs * LOST_RACE_FACTOR
        found.append((ended, ms, level))
    found.sort(key=lambda row: row[0], reverse=True)
    return [
        (ended, log2(max(ms, 1000) / rules.SOLO[level].speed_limit_ms))
        for ended, ms, level in found[:SAMPLES]
    ]


async def of(db: AsyncSession, user_id: uuid.UUID, difficulty: Difficulty) -> float:
    found = await _samples(db, user_id, difficulty) or await _samples(db, user_id, None)
    if not found:
        return DEFAULT
    count = len(found)
    middle = median(value for _, value in found)
    return (count * middle + DEFAULT_WEIGHT * DEFAULT) / (count + DEFAULT_WEIGHT)
