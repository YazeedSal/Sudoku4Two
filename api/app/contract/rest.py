"""Request and response bodies of the REST endpoints (listed in routes.py)."""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from app.contract.common import (
    BoardState,
    CellIndex,
    CellState,
    ContractModel,
    Count,
    Difficulty,
    Digit,
    DurationMs,
    ErrorCode,
    FilledCount,
    GameStatus,
    Grid,
    Id,
    JoinCode,
    MoveAction,
    MoveId,
    PlayerResult,
    RoomMode,
    Seq,
    UtcDatetime,
)
from app.contract.xp import XpGain

type SoloStatus = Literal["active", "finished", "failed", "abandoned"]

SOLO_MISTAKE_LIMIT = 3
type ShownMistakes = Annotated[
    Count | None, Field(description="Null while the game hides mistakes.")
]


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
    completed: StrictBool
    """Whether this player has ever finished it."""
    best_time_ms: DurationMs | None
    """This player's fastest finished game without hints. Null if there is none."""
    active_game_id: Id | None
    """This player's unfinished game on this level, to continue. Null if there is none."""

    @model_validator(mode="after")
    def best_time_means_completed(self) -> Self:
        if not self.completed and self.best_time_ms is not None:
            raise ValueError("only a completed level has a best time")
        return self


class LevelPage(ContractModel):
    items: list[LevelSummary]
    page: int = Field(strict=True, ge=1)
    page_size: int = Field(strict=True, ge=1, le=100)
    total: Count
    """Number of levels of this difficulty, over all pages."""


class StartSoloGameRequest(ContractModel):
    level_id: Id
    show_mistakes: StrictBool
    """The player's setting. It is fixed for the whole game."""


type HintKind = Literal["logic", "wrong_digit", "reveal"]
type HintTechnique = Literal[
    "naked_single",
    "hidden_single",
    "pointing",
    "claiming",
    "naked_pair",
    "hidden_pair",
    "naked_triple",
    "hidden_triple",
    "x_wing",
    "xy_wing",
    "naked_quad",
    "hidden_quad",
    "swordfish",
]


class HintDigit(ContractModel):
    cell: CellIndex
    digit: Digit


class HintStep(ContractModel):
    technique: HintTechnique | None
    """Null for a wrong digit and for reveal."""
    name: str
    """The technique's name, or what else the step is about."""
    where: str
    """The first stage: where to look."""
    why: str
    action: str
    """What to do with it: which candidates to rule out, or which digit to put where."""
    area: list[CellIndex]
    """The cells to look at."""
    cells: list[CellIndex]
    """The cells that make the step work."""
    remove: list[HintDigit]
    """Candidates the step rules out. Empty if it places a digit."""
    place: HintDigit | None


class SoloHint(ContractModel):
    kind: HintKind
    """logic: the steps lead to a digit to place. wrong_digit: a digit on the board is wrong.
    reveal: no technique helps, so one digit is given."""
    seq: Seq
    grid: Grid
    """The digits the hint is about. It is out of date once they change."""
    hints_used: Count
    """Hints counted in this game, this one included."""
    steps: list[HintStep] = Field(min_length=1)


class SoloGame(ContractModel):
    game_id: Id
    level_id: Id
    difficulty: Difficulty
    status: SoloStatus
    paused: StrictBool
    seq: Seq
    board: BoardState
    show_mistakes: StrictBool
    mistake_limit: Annotated[int, Field(strict=True, ge=1)] | None
    """The game fails at this many mistakes. Null when mistakes are hidden: there is no limit."""
    mistakes: ShownMistakes
    filled_cells: FilledCount
    elapsed_ms: DurationMs
    """Playing time without pauses, measured by the server, at the time of the response."""
    started_at: UtcDatetime
    hints_used: Count
    """Always 0 while the game hides mistakes: there are no hints then."""
    result: PlayerResult | None
    """Set once the status is no longer active."""
    xp: XpGain | None
    """What a finished game earned. Null otherwise: failed and abandoned games earn nothing."""

    @model_validator(mode="after")
    def hidden_mistakes_stay_hidden(self) -> Self:
        if self.show_mistakes:
            if self.mistakes is None or self.mistake_limit is None:
                raise ValueError("a game that shows mistakes needs a count and a limit")
        elif self.board.wrong_cells or not (self.mistakes is self.mistake_limit is None):
            raise ValueError("a game that hides mistakes must not reveal them")
        if not self.show_mistakes and self.hints_used:
            raise ValueError("a game that hides mistakes has no hints")
        if not self.show_mistakes and self.result and self.result.mistakes is not None:
            raise ValueError("a game that hides mistakes must not reveal them")
        if self.xp and self.status != "finished":
            raise ValueError("only a finished game earns XP")
        return self


class SoloMoveRequest(ContractModel):
    move_id: MoveId
    action: MoveAction


class SoloMoveResponse(ContractModel):
    move_id: MoveId
    seq: Seq
    """The seq of this move. A resend returns the original seq and changes."""
    changes: list[CellState]
    mistakes: ShownMistakes
    filled_cells: FilledCount
    status: SoloStatus
    elapsed_ms: DurationMs
    result: PlayerResult | None
    xp: XpGain | None
    """As in SoloGame."""

    @model_validator(mode="after")
    def only_finished_games_earn(self) -> Self:
        if self.xp and self.status != "finished":
            raise ValueError("only a finished game earns XP")
        return self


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
