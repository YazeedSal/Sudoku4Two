/* eslint-disable */
// GENERATED FILE - DO NOT EDIT.
// Source: api/app/contract/ (via contract/live.schema.json). Regenerate with `make contract`.

/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ClientMessage".
 */
export type ClientMessage = Join | Ready | Move | Cursor | React | GiveUp | Leave | Rematch | Ping;
/**
 * Number of accepted moves applied to the board the receiver sees.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Seq".
 */
export type Seq = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MoveAction".
 */
export type MoveAction = SetDigit | ClearCell | ToggleNote;
/**
 * 0-80, row * 9 + column.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "CellIndex".
 */
export type CellIndex = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Digit".
 */
export type Digit = number;
/**
 * Chosen by the client, unique per move (a UUID fits). Reused only to resend.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MoveId".
 */
export type MoveId = string;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ReactionId".
 */
export type ReactionId =
  "well_played" | "good_luck" | "wow" | "oops" | "thanks" | "hurry_up" | "heart" | "laugh" | "look_here";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PingId".
 */
export type PingId = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Difficulty".
 */
export type Difficulty = "easy" | "medium" | "hard" | "expert";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "GameMode".
 */
export type GameMode = "solo" | "race" | "coop";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "GameStatus".
 */
export type GameStatus = "waiting" | "countdown" | "active" | "finished" | "abandoned";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ServerMessage".
 */
export type ServerMessage =
  | Joined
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
  | Pong;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Id".
 */
export type Id = string;
/**
 * 6 upper-case letters and digits, without I, L, O, 0 and 1.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "JoinCode".
 */
export type JoinCode = string;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "RoomMode".
 */
export type RoomMode = "race" | "coop";
/**
 * 81 characters, row by row; 0 is empty, 1-9 are digits.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Grid".
 */
export type Grid = string;
/**
 * Pencil notes of one cell as bits: digit d is bit (d - 1). 0 is no notes.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "NoteMask".
 */
export type NoteMask = number;
/**
 * One NoteMask per cell, by CellIndex.
 *
 * @minItems 81
 * @maxItems 81
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Notes".
 */
export type Notes = NoteMask[];
/**
 * Milliseconds.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "DurationMs".
 */
export type DurationMs = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "UtcDatetime".
 */
export type UtcDatetime = string;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Count".
 */
export type Count = number;
/**
 * Cells that are not givens and hold a digit, right or wrong.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "FilledCount".
 */
export type FilledCount = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Outcome".
 */
export type Outcome = "won" | "lost" | "solved" | "failed" | "gave_up" | "abandoned";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerLevel".
 */
export type PlayerLevel = number;
/**
 * 0 is empty.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "CellValue".
 */
export type CellValue = number;
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MoveRejectReason".
 */
export type MoveRejectReason =
  "game_not_active" | "game_paused" | "given_cell" | "cell_filled" | "move_id_reused" | "rate_limited" | "penalty";
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ErrorCode".
 */
export type ErrorCode =
  | (
      | "validation_error"
      | "unauthorized"
      | "forbidden"
      | "not_found"
      | "room_full"
      | "not_joined"
      | "internal_error"
      | "method_not_allowed"
      | "service_unavailable"
      | "username_taken"
      | "email_taken"
      | "already_signed_in"
      | "invalid_credentials"
      | "invalid_token"
      | "tournament_not_running"
      | "tournament_started"
      | "join_closed"
      | "limit_reached"
      | "wrong_puzzle"
      | "skip_not_ready"
      | "own_account"
      | "blocked_by_you"
      | "hints_off"
      | "wrong_player"
      | "wrong_grid"
      | "push_unavailable"
      | "push_endpoint_refused"
      | "email_unavailable"
    )
  | MoveRejectReason;

/**
 * Messages on the WebSocket at /api/live/{game_id}.
 */
export interface LiveContract {
  client: ClientMessage;
  difficulty: Difficulty;
  game_mode: GameMode;
  game_status: GameStatus;
  server: ServerMessage;
}
/**
 * Must be the first message on every connection.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Join".
 */
export interface Join {
  last_seq: Seq | null;
  type: "join";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Ready".
 */
export interface Ready {
  ready: boolean;
  type: "ready";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Move".
 */
export interface Move {
  action: MoveAction;
  move_id: MoveId;
  type: "move";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "SetDigit".
 */
export interface SetDigit {
  cell: CellIndex;
  digit: Digit;
  kind: "set";
}
/**
 * Removes the digit and the notes of a cell.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ClearCell".
 */
export interface ClearCell {
  cell: CellIndex;
  kind: "clear";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ToggleNote".
 */
export interface ToggleNote {
  cell: CellIndex;
  digit: Digit;
  kind: "toggle_note";
}
/**
 * Co-op only.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Cursor".
 */
export interface Cursor {
  cell: CellIndex | null;
  type: "cursor";
}
/**
 * To the other player. Allowed before, during and after the game.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "React".
 */
export interface React {
  cell: CellIndex | null;
  reaction: ReactionId;
  type: "react";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "GiveUp".
 */
export interface GiveUp {
  type: "give_up";
}
/**
 * Gives the seat up on purpose. The server then closes the connection.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Leave".
 */
export interface Leave {
  type: "leave";
}
/**
 * After the end: asks for another game with the same player, mode and difficulty.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Rematch".
 */
export interface Rematch {
  type: "rematch";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Ping".
 */
export interface Ping {
  ping_id: PingId;
  type: "ping";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Joined".
 */
export interface Joined {
  difficulty: Difficulty;
  game_id: Id;
  join_code: JoinCode;
  mode: RoomMode;
  /**
   * @maxItems 2
   */
  players: PlayerInfo[];
  quick: boolean;
  type: "joined";
  you: Id;
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerInfo".
 */
export interface PlayerInfo {
  connected: boolean;
  display_name: string;
  player_id: Id;
  ready: boolean;
}
/**
 * Full snapshot. The client replaces what it has with it.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "State".
 */
export interface State {
  board: BoardState | null;
  elapsed_ms: DurationMs;
  entered_by: (Id | null)[] | null;
  locked_until: UtcDatetime | null;
  mistakes: Count;
  /**
   * @maxItems 1
   */
  opponents: Progress[];
  /**
   * @maxItems 2
   */
  players: PlayerInfo[];
  ready_by: UtcDatetime | null;
  results: PlayerResult[] | null;
  seq: Seq;
  server_time: UtcDatetime;
  starts_at: UtcDatetime | null;
  status: GameStatus;
  type: "state";
  xp: XpGain | null;
}
/**
 * One board. It never says what the correct digits are.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "BoardState".
 */
export interface BoardState {
  grid: Grid;
  notes: Notes;
  puzzle: Grid;
  wrong_cells: CellIndex[];
}
/**
 * All that a player in a race learns about the other's board: counts.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Progress".
 */
export interface Progress {
  filled_cells: FilledCount;
  mistakes: Count;
  player_id: Id;
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerResult".
 */
export interface PlayerResult {
  duration_ms: DurationMs | null;
  filled_cells: FilledCount;
  mistakes: Count | null;
  outcome: Outcome;
  player_id: Id;
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "XpGain".
 */
export interface XpGain {
  amount: Count;
  level_after: PlayerLevel;
  level_before: PlayerLevel;
  parts: XpPart[];
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "XpPart".
 */
export interface XpPart {
  kind: "solved" | "repeat" | "no_mistakes" | "speed" | "won" | "raced" | "forfeit" | "coop" | "same_partner" | "place";
  xp: Count;
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerJoined".
 */
export interface PlayerJoined {
  player: PlayerInfo;
  type: "player_joined";
}
/**
 * The player's connection is gone. The seat stays theirs.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerLeft".
 */
export interface PlayerLeft {
  player_id: Id;
  type: "player_left";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerReconnected".
 */
export interface PlayerReconnected {
  player_id: Id;
  type: "player_reconnected";
}
/**
 * The player left on purpose. Before the start their seat is free again.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerQuit".
 */
export interface PlayerQuit {
  player_id: Id;
  type: "player_quit";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PlayerReady".
 */
export interface PlayerReady {
  player_id: Id;
  ready: boolean;
  type: "player_ready";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Countdown".
 */
export interface Countdown {
  server_time: UtcDatetime;
  starts_at: UtcDatetime;
  type: "countdown";
}
/**
 * The game is waiting again: somebody is no longer ready or no longer there.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "CountdownCancelled".
 */
export interface CountdownCancelled {
  ready_by: UtcDatetime | null;
  type: "countdown_cancelled";
}
/**
 * Race: sent only to the player who moved. Co-op: sent to both.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MoveAccepted".
 */
export interface MoveAccepted {
  changes: CellState[];
  filled_cells: FilledCount;
  locked_until: UtcDatetime | null;
  mistakes: Count;
  move_id: MoveId;
  player_id: Id;
  seq: Seq;
  type: "move_accepted";
}
/**
 * A cell as it is after a move.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "CellState".
 */
export interface CellState {
  cell: CellIndex;
  digit: CellValue;
  notes: NoteMask;
  wrong: boolean;
}
/**
 * Sent only to the player who tried the move. Nothing changed.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MoveRejected".
 */
export interface MoveRejected {
  move_id: MoveId;
  reason: MoveRejectReason;
  type: "move_rejected";
}
/**
 * Race only.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "OpponentProgress".
 */
export interface OpponentProgress {
  filled_cells: FilledCount;
  mistakes: Count;
  player_id: Id;
  type: "opponent_progress";
}
/**
 * Co-op only, never sent in a race.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "PartnerCursor".
 */
export interface PartnerCursor {
  cell: CellIndex | null;
  player_id: Id;
  type: "partner_cursor";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Finished".
 */
export interface Finished {
  /**
   * @maxItems 2
   */
  results: PlayerResult[];
  status: "finished" | "abandoned";
  type: "finished";
  xp: XpGain | null;
}
/**
 * Sent to the other player: this one wants a rematch.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "RematchRequested".
 */
export interface RematchRequested {
  player_id: Id;
  type: "rematch_requested";
}
/**
 * Both want it: connect to this new room.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "RematchReady".
 */
export interface RematchReady {
  game_id: Id;
  join_code: JoinCode;
  type: "rematch_ready";
}
/**
 * From the other player. The sender gets nothing back.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Reaction".
 */
export interface Reaction {
  cell: CellIndex | null;
  player_id: Id;
  reaction: ReactionId;
  type: "reaction";
}
/**
 * Too many reactions: this one was not passed on.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ReactionRefused".
 */
export interface ReactionRefused {
  retry_after_ms: DurationMs;
  type: "reaction_refused";
}
/**
 * A quick match that did not start: somebody was not there or not ready. The room is
 * gone and the connection is closed.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "MatchClosed".
 */
export interface MatchClosed {
  reason: "you_missing" | "partner_missing";
  type: "match_closed";
}
/**
 * A message could not be handled. Moves are refused with move_rejected.
 *
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "ErrorMessage".
 */
export interface ErrorMessage {
  code: ErrorCode;
  message: string;
  type: "error";
}
/**
 * This interface was referenced by `LiveContract`'s JSON-Schema
 * via the `definition` "Pong".
 */
export interface Pong {
  ping_id: PingId;
  server_time: UtcDatetime;
  type: "pong";
}
