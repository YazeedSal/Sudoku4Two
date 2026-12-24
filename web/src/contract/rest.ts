/* eslint-disable */
// GENERATED FILE - DO NOT EDIT.
// Source: api/app/contract/ (via contract/openapi.json). Regenerate with `make contract`.

/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Id".
 */
export type Id = string;
/**
 * 81 characters, row by row; 0 is empty, 1-9 are digits.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Grid".
 */
export type Grid = string;
/**
 * Pencil notes of one cell as bits: digit d is bit (d - 1). 0 is no notes.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "NoteMask".
 */
export type NoteMask = number;
/**
 * One NoteMask per cell, by CellIndex.
 *
 * @minItems 81
 * @maxItems 81
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Notes".
 */
export type Notes = NoteMask[];
/**
 * 0-80, row * 9 + column.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CellIndex".
 */
export type CellIndex = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Difficulty".
 */
export type Difficulty = "easy" | "medium" | "hard" | "expert";
/**
 * Milliseconds.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "DurationMs".
 */
export type DurationMs = number;
/**
 * Cells that are not givens and hold a digit, right or wrong.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "FilledCount".
 */
export type FilledCount = number;
/**
 * Null while the game hides mistakes.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ShownMistakes".
 */
export type ShownMistakes = Count | null;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Count".
 */
export type Count = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Outcome".
 */
export type Outcome = "won" | "lost" | "solved" | "failed" | "gave_up" | "abandoned";
/**
 * Number of accepted moves applied to the board the receiver sees.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Seq".
 */
export type Seq = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "UtcDatetime".
 */
export type UtcDatetime = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SoloStatus".
 */
export type SoloStatus = "active" | "finished" | "failed" | "abandoned";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "MoveAction".
 */
export type MoveAction = SetDigit | ClearCell | ToggleNote;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Digit".
 */
export type Digit = number;
/**
 * Chosen by the client, unique per move (a UUID fits). Reused only to resend.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "MoveId".
 */
export type MoveId = string;
/**
 * 0 is empty.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CellValue".
 */
export type CellValue = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RoomMode".
 */
export type RoomMode = "race" | "coop";
/**
 * 6 upper-case letters and digits, without I, L, O, 0 and 1.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "JoinCode".
 */
export type JoinCode = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "GameStatus".
 */
export type GameStatus = "waiting" | "countdown" | "active" | "finished" | "abandoned";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ErrorCode".
 */
export type ErrorCode =
  | ("validation_error" | "unauthorized" | "forbidden" | "not_found" | "room_full" | "not_joined" | "internal_error")
  | MoveRejectReason;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "MoveRejectReason".
 */
export type MoveRejectReason =
  "game_not_active" | "game_paused" | "given_cell" | "cell_filled" | "move_id_reused" | "rate_limited";

/**
 * The REST endpoints by operation id.
 */
export interface Endpoints {
  startSoloGame: {
    method: "POST";
    path: "/api/games";
    params: null;
    query: null;
    body: StartSoloGameRequest;
    response: SoloGame;
  };
  getGame: {
    method: "GET";
    path: "/api/games/{game_id}";
    params: {
      game_id: Id;
    };
    query: null;
    body: null;
    response: SoloGame;
  };
  submitMove: {
    method: "POST";
    path: "/api/games/{game_id}/moves";
    params: {
      game_id: Id;
    };
    query: null;
    body: SoloMoveRequest;
    response: SoloMoveResponse;
  };
  pauseGame: {
    method: "POST";
    path: "/api/games/{game_id}/pause";
    params: {
      game_id: Id;
    };
    query: null;
    body: null;
    response: SoloGame;
  };
  resumeGame: {
    method: "POST";
    path: "/api/games/{game_id}/resume";
    params: {
      game_id: Id;
    };
    query: null;
    body: null;
    response: SoloGame;
  };
  listLevels: {
    method: "GET";
    path: "/api/levels";
    params: null;
    query: {
      difficulty: Difficulty;
      page?: number;
      page_size?: number;
    };
    body: null;
    response: LevelPage;
  };
  createRoom: {
    method: "POST";
    path: "/api/rooms";
    params: null;
    query: null;
    body: CreateRoomRequest;
    response: Room;
  };
  getRoomByCode: {
    method: "GET";
    path: "/api/rooms/{join_code}";
    params: {
      join_code: JoinCode;
    };
    query: null;
    body: null;
    response: Room;
  };
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "StartSoloGameRequest".
 */
export interface StartSoloGameRequest {
  level_id: Id;
  show_mistakes: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SoloGame".
 */
export interface SoloGame {
  board: BoardState;
  difficulty: Difficulty;
  elapsed_ms: DurationMs;
  filled_cells: FilledCount;
  game_id: Id;
  level_id: Id;
  mistake_limit: number | null;
  mistakes: ShownMistakes;
  paused: boolean;
  result: PlayerResult | null;
  seq: Seq;
  show_mistakes: boolean;
  started_at: UtcDatetime;
  status: SoloStatus;
}
/**
 * One board. It never says what the correct digits are.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "BoardState".
 */
export interface BoardState {
  grid: Grid;
  notes: Notes;
  puzzle: Grid;
  wrong_cells: CellIndex[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PlayerResult".
 */
export interface PlayerResult {
  duration_ms: DurationMs | null;
  filled_cells: FilledCount;
  mistakes: Count;
  outcome: Outcome;
  player_id: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SoloMoveRequest".
 */
export interface SoloMoveRequest {
  action: MoveAction;
  move_id: MoveId;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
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
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ClearCell".
 */
export interface ClearCell {
  cell: CellIndex;
  kind: "clear";
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ToggleNote".
 */
export interface ToggleNote {
  cell: CellIndex;
  digit: Digit;
  kind: "toggle_note";
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SoloMoveResponse".
 */
export interface SoloMoveResponse {
  changes: CellState[];
  elapsed_ms: DurationMs;
  filled_cells: FilledCount;
  mistakes: ShownMistakes;
  move_id: MoveId;
  result: PlayerResult | null;
  seq: Seq;
  status: SoloStatus;
}
/**
 * A cell as it is after a move.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CellState".
 */
export interface CellState {
  cell: CellIndex;
  digit: CellValue;
  notes: NoteMask;
  wrong: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "LevelPage".
 */
export interface LevelPage {
  items: LevelSummary[];
  page: number;
  page_size: number;
  total: Count;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "LevelSummary".
 */
export interface LevelSummary {
  difficulty: Difficulty;
  level_id: Id;
  number: number;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CreateRoomRequest".
 */
export interface CreateRoomRequest {
  difficulty: Difficulty;
  mode: RoomMode;
}
/**
 * A room, seen from outside. It carries no puzzle.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Room".
 */
export interface Room {
  difficulty: Difficulty;
  game_id: Id;
  join_code: JoinCode;
  mode: RoomMode;
  player_count: number;
  status: GameStatus;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ErrorInfo".
 */
export interface ErrorInfo {
  code: ErrorCode;
  fields: FieldError[];
  message: string;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "FieldError".
 */
export interface FieldError {
  field: string;
  message: string;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ErrorResponse".
 */
export interface ErrorResponse {
  error: ErrorInfo;
}
