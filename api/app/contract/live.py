"""Messages of the live (WebSocket) connection for race and co-op games.

The connection is opened at LIVE_PATH. The server knows the game from the path
and the player from the connection, so messages never say who sent them.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, TypeAdapter, model_validator

from app.contract.common import (
    BoardState,
    CellIndex,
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
    MoveRejectReason,
    PlayerResult,
    RoomMode,
    Seq,
    UtcDatetime,
)
from app.contract.xp import XpGain

LIVE_PATH = "/api/live/{game_id}"

type PingId = Annotated[int, Field(strict=True, ge=0)]

type ReactionId = Literal[
    "well_played",
    "good_luck",
    "wow",
    "oops",
    "thanks",
    "hurry_up",
    "heart",
    "laugh",
    "look_here",
]
"""All that players can say to each other: there is no free text."""


class _Reacting(ContractModel):
    reaction: ReactionId
    cell: CellIndex | None
    """The cell pointed at, with look_here (co-op only). Null with every other reaction."""

    @model_validator(mode="after")
    def cell_only_when_pointing(self) -> Self:
        if (self.cell is not None) != (self.reaction == "look_here"):
            raise ValueError("a cell goes with look_here, and with nothing else")
        return self


# --- Client to server ------------------------------------------------------


class Join(ContractModel):
    """Must be the first message on every connection."""

    type: Literal["join"]
    last_seq: Seq | None
    """Null on the first join, otherwise the last seq the client applied."""


class Ready(ContractModel):
    type: Literal["ready"]
    ready: StrictBool


class Move(ContractModel):
    type: Literal["move"]
    move_id: MoveId
    action: MoveAction


class Cursor(ContractModel):
    """Co-op only."""

    type: Literal["cursor"]
    cell: CellIndex | None


class React(_Reacting):
    """To the other player. Allowed before, during and after the game."""

    type: Literal["react"]


class GiveUp(ContractModel):
    type: Literal["give_up"]


class Leave(ContractModel):
    """Gives the seat up on purpose. The server then closes the connection."""

    type: Literal["leave"]


class Rematch(ContractModel):
    """After the end: asks for another game with the same player, mode and difficulty."""

    type: Literal["rematch"]


class Ping(ContractModel):
    type: Literal["ping"]
    ping_id: PingId


type ClientMessage = Annotated[
    Join | Ready | Move | Cursor | React | GiveUp | Leave | Rematch | Ping,
    Field(discriminator="type"),
]

# --- Server to client ------------------------------------------------------


class PlayerInfo(ContractModel):
    player_id: Id
    """Identifies a seat in this game. Not an account id."""
    display_name: str
    connected: StrictBool
    ready: StrictBool


class Progress(ContractModel):
    """All that a player in a race learns about the other's board: counts."""

    player_id: Id
    filled_cells: FilledCount
    mistakes: Count


class Joined(ContractModel):
    type: Literal["joined"] = "joined"
    game_id: Id
    join_code: JoinCode
    mode: RoomMode
    difficulty: Difficulty
    you: Id
    """The receiver's player_id."""
    players: list[PlayerInfo] = Field(max_length=2)
    quick: StrictBool
    """A quick match with a stranger: nobody else can join, and both must be ready in time."""


class State(ContractModel):
    """Full snapshot. The client replaces what it has with it."""

    type: Literal["state"] = "state"
    seq: Seq
    status: GameStatus
    players: list[PlayerInfo] = Field(max_length=2)
    board: BoardState | None
    """Race: the receiver's own board. Co-op: the shared one. Null before the start."""
    mistakes: Count
    """Race: the receiver's own. Co-op: the team's."""
    opponents: list[Progress] = Field(max_length=1)
    """Race only, empty in co-op."""
    starts_at: UtcDatetime | None
    """Set from the countdown on."""
    server_time: UtcDatetime
    elapsed_ms: DurationMs
    results: list[PlayerResult] | None
    """Set once the status is finished or abandoned."""
    locked_until: UtcDatetime | None
    """Race: the receiver may not move before this (penalty for a wrong digit). Else null."""
    xp: XpGain | None
    """What the finished game gave the receiver. Null before the end or if it gave nothing."""
    entered_by: list[Id | None] | None = Field(min_length=81, max_length=81)
    """Co-op only, null in a race: per cell, the player_id that entered its digit."""
    ready_by: UtcDatetime | None
    """Quick match, before the start: both must be ready by then. Else null."""

    @model_validator(mode="after")
    def no_board_before_start(self) -> Self:
        if self.status in ("waiting", "countdown") and self.board is not None:
            raise ValueError("the puzzle must not be sent before the game starts")
        return self

    @model_validator(mode="after")
    def only_finished_games_earn(self) -> Self:
        if self.xp and self.status != "finished":
            raise ValueError("only a finished game earns XP")
        return self

    @model_validator(mode="after")
    def authors_only_in_coop(self) -> Self:
        if self.entered_by is not None and (self.board is None or self.opponents):
            raise ValueError("who entered a digit is told only about a shared board")
        return self


class PlayerJoined(ContractModel):
    type: Literal["player_joined"] = "player_joined"
    player: PlayerInfo


class PlayerLeft(ContractModel):
    """The player's connection is gone. The seat stays theirs."""

    type: Literal["player_left"] = "player_left"
    player_id: Id


class PlayerReconnected(ContractModel):
    type: Literal["player_reconnected"] = "player_reconnected"
    player_id: Id


class PlayerQuit(ContractModel):
    """The player left on purpose. Before the start their seat is free again."""

    type: Literal["player_quit"] = "player_quit"
    player_id: Id


class PlayerReady(ContractModel):
    type: Literal["player_ready"] = "player_ready"
    player_id: Id
    ready: StrictBool


class Countdown(ContractModel):
    type: Literal["countdown"] = "countdown"
    starts_at: UtcDatetime
    server_time: UtcDatetime
    """Server clock when sent, to correct for a wrong client clock."""


class CountdownCancelled(ContractModel):
    """The game is waiting again: somebody is no longer ready or no longer there."""

    type: Literal["countdown_cancelled"] = "countdown_cancelled"
    ready_by: UtcDatetime | None
    """Quick match: the new time to be ready by. Else null."""


class MoveAccepted(ContractModel):
    """Race: sent only to the player who moved. Co-op: sent to both."""

    type: Literal["move_accepted"] = "move_accepted"
    seq: Seq
    move_id: MoveId
    player_id: Id
    """Who made the move."""
    changes: list[CellState]
    mistakes: Count
    filled_cells: FilledCount
    locked_until: UtcDatetime | None
    """Race: set when the mover is frozen by a penalty. Else null."""


class MoveRejected(ContractModel):
    """Sent only to the player who tried the move. Nothing changed."""

    type: Literal["move_rejected"] = "move_rejected"
    move_id: MoveId
    reason: MoveRejectReason


class OpponentProgress(Progress):
    """Race only."""

    type: Literal["opponent_progress"] = "opponent_progress"


class PartnerCursor(ContractModel):
    """Co-op only, never sent in a race."""

    type: Literal["partner_cursor"] = "partner_cursor"
    player_id: Id
    cell: CellIndex | None


class Finished(ContractModel):
    type: Literal["finished"] = "finished"
    status: Literal["finished", "abandoned"]
    results: list[PlayerResult] = Field(max_length=2)
    xp: XpGain | None
    """What the receiver earned, never what the other did. Null if nothing."""

    @model_validator(mode="after")
    def only_finished_games_earn(self) -> Self:
        if self.xp and self.status != "finished":
            raise ValueError("only a finished game earns XP")
        return self


class RematchRequested(ContractModel):
    """Sent to the other player: this one wants a rematch."""

    type: Literal["rematch_requested"] = "rematch_requested"
    player_id: Id


class RematchReady(ContractModel):
    """Both want it: connect to this new room."""

    type: Literal["rematch_ready"] = "rematch_ready"
    game_id: Id
    join_code: JoinCode


class Reaction(_Reacting):
    """From the other player. The sender gets nothing back."""

    type: Literal["reaction"] = "reaction"
    player_id: Id


class ReactionRefused(ContractModel):
    """Too many reactions: this one was not passed on."""

    type: Literal["reaction_refused"] = "reaction_refused"
    retry_after_ms: DurationMs


class MatchClosed(ContractModel):
    """A quick match that did not start: somebody was not there or not ready. The room is
    gone and the connection is closed."""

    type: Literal["match_closed"] = "match_closed"
    reason: Literal["you_missing", "partner_missing"]


class ErrorMessage(ContractModel):
    """A message could not be handled. Moves are refused with move_rejected."""

    type: Literal["error"] = "error"
    code: ErrorCode
    message: str


class Pong(ContractModel):
    type: Literal["pong"] = "pong"
    ping_id: PingId
    server_time: UtcDatetime


type ServerMessage = Annotated[
    Joined
    | State
    | PlayerJoined
    | PlayerLeft
    | PlayerReconnected
    | PlayerQuit
    | PlayerReady
    | Countdown
    | CountdownCancelled
    | MoveAccepted
    | MoveRejected
    | OpponentProgress
    | PartnerCursor
    | Finished
    | RematchRequested
    | RematchReady
    | Reaction
    | ReactionRefused
    | MatchClosed
    | ErrorMessage
    | Pong,
    Field(discriminator="type"),
]

client_message: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)
server_message: TypeAdapter[ServerMessage] = TypeAdapter(ServerMessage)
