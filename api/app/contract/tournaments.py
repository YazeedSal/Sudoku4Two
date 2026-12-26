"""Timed tournaments: who solves the most puzzles before the time is up.

A puzzle is only ever in TournamentPlay, and only the one the caller is at.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StrictBool

from app.contract.auth import _printable
from app.contract.common import (
    BoardState,
    CellState,
    ContractModel,
    Count,
    Difficulty,
    DurationMs,
    Id,
    JoinCode,
    MoveAction,
    MoveId,
    Seq,
    UtcDatetime,
)

TOURNAMENT_MIN_MINUTES = 10
TOURNAMENT_MAX_MINUTES = 120

type TournamentKind = Literal["public", "private"]
type TournamentDifficulty = Difficulty | Literal["mix"]
type TournamentStatus = Literal["upcoming", "running", "ended", "cancelled"]
type TournamentName = Annotated[
    str, Field(strict=True, min_length=1, max_length=40), AfterValidator(_printable)
]
type PuzzleNumber = Annotated[
    int, Field(strict=True, ge=1, description="Position in the tournament's sequence, from 1.")
]


class Tournament(ContractModel):
    """A tournament seen from outside. It carries no puzzle and not even how many there are."""

    tournament_id: Id
    name: str
    kind: TournamentKind
    difficulty: TournamentDifficulty
    """mix starts easy and gets harder."""
    status: TournamentStatus
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    join_closes_at: UtcDatetime
    participant_count: Count
    joined: StrictBool
    is_host: StrictBool
    join_code: JoinCode | None
    """Of a private tournament, for its host and players. Otherwise null."""
    results_final: StrictBool
    server_time: UtcDatetime


class TournamentList(ContractModel):
    items: list[Tournament]
    """Public ones and the caller's private ones, by start. Ended ones for 7 days."""


class CreateTournamentRequest(ContractModel):
    name: TournamentName
    difficulty: TournamentDifficulty
    length_minutes: int = Field(strict=True, ge=TOURNAMENT_MIN_MINUTES, le=TOURNAMENT_MAX_MINUTES)
    starts_at: UtcDatetime | None
    """Null: in 15 minutes. The host can always start earlier."""


class JoinTournamentRequest(ContractModel):
    join_code: JoinCode | None
    """Needed for a private tournament, null for a public one."""


class TournamentPuzzle(ContractModel):
    number: PuzzleNumber
    difficulty: Difficulty
    seq: Seq
    """Accepted moves on this puzzle."""
    mistakes: Count
    """Wrong digits entered on this puzzle."""
    board: BoardState


class TournamentPlay(ContractModel):
    tournament_id: Id
    status: TournamentStatus
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    server_time: UtcDatetime
    solved_count: Count
    puzzle: TournamentPuzzle | None
    """Null unless the tournament is running and there is a puzzle left."""
    all_solved: StrictBool
    """The player has been through the whole sequence: nothing more is sent."""
    locked_until: UtcDatetime | None
    """No moves or skips before this, after a wrong digit."""
    skip_available_at: UtcDatetime | None
    """Null: a puzzle may be skipped now."""
    review_notice: str | None
    """Set while or after the result is checked. Show it to the player."""


class TournamentMoveRequest(ContractModel):
    move_id: MoveId
    puzzle_number: PuzzleNumber
    """The puzzle the move is meant for, so that a late move never lands on the next one."""
    action: MoveAction


class TournamentMoveResponse(ContractModel):
    move_id: MoveId
    puzzle_number: PuzzleNumber
    seq: Seq
    changes: list[CellState]
    """On puzzle_number. A resend returns the original seq and changes."""
    solved: StrictBool
    """This move completed the puzzle."""
    play: TournamentPlay
    """As it is now: after solving, it holds the next puzzle."""


class SkipPuzzleRequest(ContractModel):
    puzzle_number: PuzzleNumber
    """The puzzle to give up. Sending it again does not skip another one."""


class Standing(ContractModel):
    place: Annotated[int, Field(strict=True, ge=1)] | None
    """Equal results share a place. Null for your own result while it is not counted."""
    display_name: str
    solved: Count
    last_solve_ms: DurationMs | None
    """From the start of the tournament to the last solve. Null with nothing solved."""
    you: StrictBool


class Standings(ContractModel):
    tournament_id: Id
    status: TournamentStatus
    final: StrictBool
    """The stored result. A reviewed result can still be added to it."""
    participant_count: Count
    top: list[Standing]
    """At most 20, best first. Empty before the start."""
    you: Standing | None
    """The caller's own row, wherever it is. Null if not playing, or before the start."""
    review_notice: str | None
