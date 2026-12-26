"""The signed-in player's own statistics and history, guest or account."""

from typing import Literal

from pydantic import Field

from app.contract.common import ContractModel, Count, Difficulty, DurationMs, Id, UtcDatetime
from app.contract.xp import PlayerLevel


class DifficultyStats(ContractModel):
    difficulty: Difficulty
    finished: Count
    """Finished games, repeats included."""
    levels_completed: Count
    """Different levels among them."""
    best_time_ms: DurationMs | None
    """Null until one is finished, like average_time_ms."""
    average_time_ms: DurationMs | None


class PlayerStats(ContractModel):
    xp: Count
    level: PlayerLevel
    level_xp: Count
    """XP gained within this level."""
    level_xp_needed: int = Field(strict=True, ge=1)
    """XP this level takes from its start to the next."""
    current_streak: Count
    """Consecutive UTC days with a finished game, up to today or yesterday. 0 if broken."""
    longest_streak: Count
    difficulties: list[DifficultyStats] = Field(min_length=4, max_length=4)
    """Every difficulty, easiest first."""
    games_finished: Count
    games_failed: Count
    games_abandoned: Count
    play_time_ms: DurationMs
    """Of all games, also unfinished ones."""


class GameHistoryQuery(ContractModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class HistoryGame(ContractModel):
    game_id: Id
    level_id: Id
    number: int = Field(strict=True, ge=1)
    difficulty: Difficulty
    status: Literal["finished", "failed", "abandoned"]
    elapsed_ms: DurationMs
    """Playing time without pauses."""
    ended_at: UtcDatetime
    xp: Count | None
    """Null if the game earned nothing."""


class GameHistoryPage(ContractModel):
    items: list[HistoryGame]
    """Ended games, newest first."""
    page: int = Field(strict=True, ge=1)
    page_size: int = Field(strict=True, ge=1, le=100)
    total: Count
