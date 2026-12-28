"""Types shared by the REST endpoints and the live messages.

Rules for every model in the contract:
- unknown fields are rejected;
- numbers, booleans and strings are not coerced from other types;
- every field is always present, "no value" is an explicit null.
"""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StrictBool


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("time must be in UTC")
    return value


# --- Board -----------------------------------------------------------------

type Grid = Annotated[
    str,
    Field(
        strict=True,
        min_length=81,
        max_length=81,
        pattern=r"^[0-9]{81}$",
        description="81 characters, row by row; 0 is empty, 1-9 are digits.",
    ),
]
type CellIndex = Annotated[
    int, Field(strict=True, ge=0, le=80, description="0-80, row * 9 + column.")
]
type Digit = Annotated[int, Field(strict=True, ge=1, le=9)]
type CellValue = Annotated[int, Field(strict=True, ge=0, le=9, description="0 is empty.")]
type NoteMask = Annotated[
    int,
    Field(
        strict=True,
        ge=0,
        le=511,
        description="Pencil notes of one cell as bits: digit d is bit (d - 1). 0 is no notes.",
    ),
]
type Notes = Annotated[
    list[NoteMask],
    Field(min_length=81, max_length=81, description="One NoteMask per cell, by CellIndex."),
]

# --- Games -----------------------------------------------------------------

type Difficulty = Literal["easy", "medium", "hard", "expert"]
type GameMode = Literal["solo", "race", "coop"]
type RoomMode = Literal["race", "coop"]
type GameStatus = Literal["waiting", "countdown", "active", "finished", "abandoned"]
type Outcome = Literal["won", "lost", "solved", "failed", "gave_up", "abandoned"]

# --- Identifiers, counters, time -------------------------------------------

type Id = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{1,64}$")]
type MoveId = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="Chosen by the client, unique per move (a UUID fits). Reused only to resend.",
    ),
]
type JoinCode = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[A-HJKMNP-Z2-9]{6}$",
        description="6 upper-case letters and digits, without I, L, O, 0 and 1.",
    ),
]
type Seq = Annotated[
    int,
    Field(
        strict=True,
        ge=0,
        description="Number of accepted moves applied to the board the receiver sees.",
    ),
]
type Count = Annotated[int, Field(strict=True, ge=0)]
type FilledCount = Annotated[
    int,
    Field(
        strict=True,
        ge=0,
        le=81,
        description="Cells that are not givens and hold a digit, right or wrong.",
    ),
]
type DurationMs = Annotated[int, Field(strict=True, ge=0, description="Milliseconds.")]
type UtcDatetime = Annotated[AwareDatetime, AfterValidator(_require_utc)]


# --- Moves -----------------------------------------------------------------


class SetDigit(ContractModel):
    kind: Literal["set"]
    cell: CellIndex
    digit: Digit


class ClearCell(ContractModel):
    """Removes the digit and the notes of a cell."""

    kind: Literal["clear"]
    cell: CellIndex


class ToggleNote(ContractModel):
    kind: Literal["toggle_note"]
    cell: CellIndex
    digit: Digit


type MoveAction = Annotated[SetDigit | ClearCell | ToggleNote, Field(discriminator="kind")]

type MoveRejectReason = Literal[
    "game_not_active",
    "game_paused",
    "given_cell",
    "cell_filled",
    "move_id_reused",
    "rate_limited",
    "penalty",
]


class CellState(ContractModel):
    """A cell as it is after a move."""

    cell: CellIndex
    digit: CellValue
    notes: NoteMask
    wrong: StrictBool
    """Always false in a solo game that hides mistakes."""


class BoardState(ContractModel):
    """One board. It never says what the correct digits are."""

    puzzle: Grid
    """The givens only."""
    grid: Grid
    """Givens plus the digits entered so far."""
    notes: Notes
    wrong_cells: list[CellIndex]
    """Cells whose entered digit is wrong. Always empty in a solo game that hides mistakes."""


class PlayerResult(ContractModel):
    player_id: Id
    outcome: Outcome
    filled_cells: FilledCount
    mistakes: Count | None
    """Null in a solo game that hides mistakes, also after it has ended."""
    duration_ms: DurationMs | None
    """Null if the player did not complete the grid."""


# --- Errors ----------------------------------------------------------------

type ErrorCode = (
    Literal[
        "validation_error",
        "unauthorized",
        "forbidden",
        "not_found",
        "room_full",
        "not_joined",
        "internal_error",
        "method_not_allowed",
        "service_unavailable",
        "username_taken",
        "email_taken",
        "already_signed_in",
        "invalid_credentials",
        "invalid_token",
        "tournament_not_running",
        "tournament_started",
        "join_closed",
        "limit_reached",
        "wrong_puzzle",
        "skip_not_ready",
        "own_account",
        "blocked_by_you",
        "hints_off",
        "wrong_player",
        "wrong_grid",
        "push_unavailable",
        "push_endpoint_refused",
        "email_unavailable",
    ]
    | MoveRejectReason
)
