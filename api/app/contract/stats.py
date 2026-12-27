"""The signed-in player's own statistics and history, guest or account.

The counters of games and times are about solo play; races and co-op have their own.
"""

from typing import Literal

from pydantic import Field, StrictBool

from app.contract.common import (
    ContractModel,
    Count,
    Difficulty,
    DurationMs,
    GameMode,
    Id,
    Outcome,
    UtcDatetime,
)
from app.contract.xp import PlayerLevel


class DifficultyStats(ContractModel):
    difficulty: Difficulty
    finished: Count
    """Finished games, repeats included."""
    levels_completed: Count
    """Different levels among them."""
    best_time_ms: DurationMs | None
    """The fastest game without hints. Null until there is one."""
    average_time_ms: DurationMs | None
    """Of all finished games, without those played offline. Null until there is one."""


class PlayerStats(ContractModel):
    xp: Count
    level: PlayerLevel
    level_xp: Count
    """XP gained within this level."""
    level_xp_needed: int = Field(strict=True, ge=1)
    """XP this level takes from its start to the next."""
    current_streak: Count
    """Consecutive UTC days with a finished game, up to today or yesterday. 0 if broken.
    A race or co-op game counts if it earned XP."""
    longest_streak: Count
    difficulties: list[DifficultyStats] = Field(min_length=4, max_length=4)
    """Every difficulty, easiest first."""
    games_finished: Count
    games_failed: Count
    games_abandoned: Count
    play_time_ms: DurationMs
    """Of all solo games, also unfinished ones."""
    races_won: Count
    races_lost: Count
    """Also the ones given up or left."""
    coop_solved: Count


class GameHistoryQuery(ContractModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class HistoryGame(ContractModel):
    game_id: Id
    kind: GameMode
    level_id: Id | None
    """Null for a race or co-op game, like number."""
    number: int | None = Field(strict=True, ge=1)
    difficulty: Difficulty
    status: Literal["finished", "failed", "abandoned"]
    """A race or co-op game is finished if this player saw it to the end, else abandoned."""
    outcome: Outcome | None
    """How a race or co-op game ended for this player. Null for solo."""
    elapsed_ms: DurationMs
    """Playing time without pauses. Race and co-op: from the start to the end."""
    offline: StrictBool
    """A solo game played without a connection. Its time is not known: elapsed_ms is 0."""
    ended_at: UtcDatetime
    xp: Count | None
    """Null if the game earned nothing."""


class GameHistoryPage(ContractModel):
    items: list[HistoryGame]
    """Ended games, newest first."""
    page: int = Field(strict=True, ge=1)
    page_size: int = Field(strict=True, ge=1, le=100)
    total: Count
