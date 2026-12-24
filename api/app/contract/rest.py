"""Request and response bodies of the REST endpoints (listed in routes.py)."""

from typing import Literal

from pydantic import Field, StrictBool

from app.contract.common import (
    BoardState,
    CellState,
    ContractModel,
    Count,
    Difficulty,
    DurationMs,
    ErrorCode,
    FilledCount,
    GameStatus,
    Id,
    JoinCode,
    MoveAction,
    MoveId,
    PlayerResult,
    RoomMode,
    Seq,
    UtcDatetime,
)

type SoloStatus = Literal["active", "finished", "abandoned"]


class FieldError(ContractModel):
    field: str
    message: str


class ErrorInfo(ContractModel):
    code: ErrorCode
    message: str
    """For people. Programs use the code."""
    fields: list[FieldError]
    """Filled for validation_error, otherwise empty."""


class ErrorResponse(ContractModel):
    error: ErrorInfo


class LevelQuery(ContractModel):
    difficulty: Difficulty
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class LevelSummary(ContractModel):
    level_id: Id
    difficulty: Difficulty
    number: int = Field(strict=True, ge=1)
    """Position within its difficulty, for display."""


class LevelPage(ContractModel):
    items: list[LevelSummary]
    page: int = Field(strict=True, ge=1)
    page_size: int = Field(strict=True, ge=1, le=100)
    total: Count
    """Number of levels of this difficulty, over all pages."""


class StartSoloGameRequest(ContractModel):
    level_id: Id


class SoloGame(ContractModel):
    game_id: Id
    level_id: Id
    difficulty: Difficulty
    status: SoloStatus
    paused: StrictBool
    seq: Seq
    board: BoardState
    mistakes: Count
    filled_cells: FilledCount
    elapsed_ms: DurationMs
    """Playing time without pauses, measured by the server, at the time of the response."""
    started_at: UtcDatetime
    result: PlayerResult | None
    """Set once the status is finished or abandoned."""


class SoloMoveRequest(ContractModel):
    move_id: MoveId
    action: MoveAction


class SoloMoveResponse(ContractModel):
    move_id: MoveId
    seq: Seq
    """The seq of this move. A resend returns the original seq and changes."""
    changes: list[CellState]
    mistakes: Count
    filled_cells: FilledCount
    status: SoloStatus
    elapsed_ms: DurationMs
    result: PlayerResult | None


class CreateRoomRequest(ContractModel):
    mode: RoomMode
    difficulty: Difficulty


class Room(ContractModel):
    """A room, seen from outside. It carries no puzzle."""

    game_id: Id
    join_code: JoinCode
    mode: RoomMode
    difficulty: Difficulty
    status: GameStatus
    player_count: int = Field(strict=True, ge=0, le=2)
