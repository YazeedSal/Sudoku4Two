/* eslint-disable */
// GENERATED FILE - DO NOT EDIT.
// Source: api/app/contract/ (via contract/openapi.json). Regenerate with `make contract`.

/**
 * An existing password.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "GivenPassword".
 */
export type GivenPassword = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "UtcDatetime".
 */
export type UtcDatetime = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Id".
 */
export type Id = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "DisplayName".
 */
export type DisplayName = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "NewPassword".
 */
export type NewPassword = string;
/**
 * Unique ignoring case.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Email".
 */
export type Email = string;
/**
 * Letters, digits and underscore. Unique ignoring case.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Username".
 */
export type Username = string;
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
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Count".
 */
export type Count = number;
/**
 * Null while the game hides mistakes.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ShownMistakes".
 */
export type ShownMistakes = Count | null;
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
 * via the `definition` "SoloStatus".
 */
export type SoloStatus = "active" | "finished" | "failed" | "abandoned";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PlayerLevel".
 */
export type PlayerLevel = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "HintKind".
 */
export type HintKind = "logic" | "wrong_digit" | "reveal";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Digit".
 */
export type Digit = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "HintTechnique".
 */
export type HintTechnique =
  | "naked_single"
  | "hidden_single"
  | "pointing"
  | "claiming"
  | "naked_pair"
  | "hidden_pair"
  | "naked_triple"
  | "hidden_triple"
  | "x_wing"
  | "xy_wing"
  | "naked_quad"
  | "hidden_quad"
  | "swordfish";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "MoveAction".
 */
export type MoveAction = SetDigit | ClearCell | ToggleNote;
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
 * via the `definition` "LeaderboardPeriod".
 */
export type LeaderboardPeriod = "week" | "all";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "LeaderboardScope".
 */
export type LeaderboardScope = "everyone" | "friends";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RoomMode".
 */
export type RoomMode = "race" | "coop";
/**
 * Chosen by the page, new for every search (a UUID fits).
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SearchId".
 */
export type SearchId = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "GameMode".
 */
export type GameMode = "solo" | "race" | "coop";
/**
 * A UUID the device chooses once per solved game, the same however often it is sent.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ResultId".
 */
export type ResultId = string;
/**
 * The push service's address.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushEndpoint".
 */
export type PushEndpoint = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushSecret".
 */
export type PushSecret = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushKey".
 */
export type PushKey = string;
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
 * via the `definition` "PresenceState".
 */
export type PresenceState = "offline" | "online" | "solo" | "race" | "coop" | "waiting";
/**
 * 10 upper-case letters and digits, without I, L, O, 0 and 1.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "InviteCode".
 */
export type InviteCode = string;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RelationState".
 */
export type RelationState = "requested" | "friends";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentDifficulty".
 */
export type TournamentDifficulty = Difficulty | "mix";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentKind".
 */
export type TournamentKind = "public" | "private";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentStatus".
 */
export type TournamentStatus = "upcoming" | "running" | "ended" | "cancelled";
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentName".
 */
export type TournamentName = string;
/**
 * Position in the tournament's sequence, from 1.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PuzzleNumber".
 */
export type PuzzleNumber = number;
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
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
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "MoveRejectReason".
 */
export type MoveRejectReason =
  "game_not_active" | "game_paused" | "given_cell" | "cell_filled" | "move_id_reused" | "rate_limited" | "penalty";

/**
 * The REST endpoints by operation id.
 */
export interface Endpoints {
  deleteAccount: {
    method: "POST";
    path: "/api/auth/delete";
    params: null;
    query: null;
    body: DeleteAccountRequest;
    response: Done;
  };
  createGuest: {
    method: "POST";
    path: "/api/auth/guest";
    params: null;
    query: null;
    body: null;
    response: Me;
  };
  getMe: {
    method: "GET";
    path: "/api/auth/me";
    params: null;
    query: null;
    body: null;
    response: Me;
  };
  changeDisplayName: {
    method: "PATCH";
    path: "/api/auth/me";
    params: null;
    query: null;
    body: ChangeDisplayNameRequest;
    response: Me;
  };
  changePassword: {
    method: "POST";
    path: "/api/auth/password";
    params: null;
    query: null;
    body: ChangePasswordRequest;
    response: Me;
  };
  requestPasswordReset: {
    method: "POST";
    path: "/api/auth/password-reset";
    params: null;
    query: null;
    body: PasswordResetRequest;
    response: Done;
  };
  resetPassword: {
    method: "POST";
    path: "/api/auth/password-reset/confirm";
    params: null;
    query: null;
    body: ResetPasswordRequest;
    response: Done;
  };
  signIn: {
    method: "POST";
    path: "/api/auth/sign-in";
    params: null;
    query: null;
    body: SignInRequest;
    response: Me;
  };
  signOut: {
    method: "POST";
    path: "/api/auth/sign-out";
    params: null;
    query: null;
    body: null;
    response: Done;
  };
  signOutEverywhere: {
    method: "POST";
    path: "/api/auth/sign-out-all";
    params: null;
    query: null;
    body: null;
    response: Done;
  };
  signUp: {
    method: "POST";
    path: "/api/auth/sign-up";
    params: null;
    query: null;
    body: SignUpRequest;
    response: Me;
  };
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
  getHint: {
    method: "POST";
    path: "/api/games/{game_id}/hint";
    params: {
      game_id: Id;
    };
    query: null;
    body: null;
    response: SoloHint;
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
  getLeaderboard: {
    method: "GET";
    path: "/api/leaderboard";
    params: null;
    query: {
      period?: "week" | "all";
      scope?: "everyone" | "friends";
      limit?: number;
    };
    body: null;
    response: Leaderboard;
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
  pollQuickMatch: {
    method: "POST";
    path: "/api/match";
    params: null;
    query: null;
    body: QuickMatchRequest;
    response: QuickMatchStatus;
  };
  cancelQuickMatch: {
    method: "POST";
    path: "/api/match/cancel";
    params: null;
    query: null;
    body: CancelQuickMatchRequest;
    response: Done;
  };
  listMyGames: {
    method: "GET";
    path: "/api/me/games";
    params: null;
    query: {
      page?: number;
      page_size?: number;
    };
    body: null;
    response: GameHistoryPage;
  };
  getMyStats: {
    method: "GET";
    path: "/api/me/stats";
    params: null;
    query: null;
    body: null;
    response: PlayerStats;
  };
  getNotificationSettings: {
    method: "GET";
    path: "/api/notifications/settings";
    params: null;
    query: null;
    body: null;
    response: NotificationSettings;
  };
  changeNotificationSettings: {
    method: "PATCH";
    path: "/api/notifications/settings";
    params: null;
    query: null;
    body: NotificationSettings;
    response: NotificationSettings;
  };
  downloadLevels: {
    method: "POST";
    path: "/api/offline/levels";
    params: null;
    query: null;
    body: OfflineDownloadRequest;
    response: OfflineLevels;
  };
  submitOfflineResult: {
    method: "POST";
    path: "/api/offline/results";
    params: null;
    query: null;
    body: OfflineResultRequest;
    response: OfflineResult;
  };
  getPushState: {
    method: "GET";
    path: "/api/push";
    params: null;
    query: null;
    body: null;
    response: PushState;
  };
  addPushSubscription: {
    method: "POST";
    path: "/api/push/subscriptions";
    params: null;
    query: null;
    body: AddPushSubscriptionRequest;
    response: PushSubscriptionInfo;
  };
  removePushSubscription: {
    method: "POST";
    path: "/api/push/subscriptions/remove";
    params: null;
    query: null;
    body: RemovePushSubscriptionRequest;
    response: Done;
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
  getSocial: {
    method: "GET";
    path: "/api/social";
    params: null;
    query: null;
    body: null;
    response: SocialOverview;
  };
  listBlocked: {
    method: "GET";
    path: "/api/social/blocks";
    params: null;
    query: null;
    body: null;
    response: BlockList;
  };
  blockPlayer: {
    method: "POST";
    path: "/api/social/blocks/{public_id}";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  unblockPlayer: {
    method: "POST";
    path: "/api/social/blocks/{public_id}/unblock";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  removeFriend: {
    method: "POST";
    path: "/api/social/friends/{public_id}/remove";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  renewInviteCode: {
    method: "POST";
    path: "/api/social/invite-code";
    params: null;
    query: null;
    body: null;
    response: SocialSettings;
  };
  sendRoomInvite: {
    method: "POST";
    path: "/api/social/invites";
    params: null;
    query: null;
    body: SendRoomInviteRequest;
    response: Done;
  };
  acceptRoomInvite: {
    method: "POST";
    path: "/api/social/invites/{invite_id}/accept";
    params: {
      invite_id: Id;
    };
    query: null;
    body: null;
    response: RoomInviteTarget;
  };
  dismissRoomInvite: {
    method: "POST";
    path: "/api/social/invites/{invite_id}/dismiss";
    params: {
      invite_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  sendFriendRequest: {
    method: "POST";
    path: "/api/social/requests";
    params: null;
    query: null;
    body: SendFriendRequest;
    response: FriendRequestResult;
  };
  sendFriendRequestByCode: {
    method: "POST";
    path: "/api/social/requests/by-code";
    params: null;
    query: null;
    body: SendFriendRequestByCode;
    response: FriendRequestResult;
  };
  acceptFriendRequest: {
    method: "POST";
    path: "/api/social/requests/{public_id}/accept";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: FriendRequestResult;
  };
  cancelFriendRequest: {
    method: "POST";
    path: "/api/social/requests/{public_id}/cancel";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  declineFriendRequest: {
    method: "POST";
    path: "/api/social/requests/{public_id}/decline";
    params: {
      public_id: Id;
    };
    query: null;
    body: null;
    response: Done;
  };
  getSocialSettings: {
    method: "GET";
    path: "/api/social/settings";
    params: null;
    query: null;
    body: null;
    response: SocialSettings;
  };
  changeSocialSettings: {
    method: "PATCH";
    path: "/api/social/settings";
    params: null;
    query: null;
    body: ChangeSocialSettingsRequest;
    response: SocialSettings;
  };
  listTournaments: {
    method: "GET";
    path: "/api/tournaments";
    params: null;
    query: null;
    body: null;
    response: TournamentList;
  };
  createTournament: {
    method: "POST";
    path: "/api/tournaments";
    params: null;
    query: null;
    body: CreateTournamentRequest;
    response: Tournament;
  };
  getTournamentByCode: {
    method: "GET";
    path: "/api/tournaments/by-code/{join_code}";
    params: {
      join_code: JoinCode;
    };
    query: null;
    body: null;
    response: Tournament;
  };
  getTournament: {
    method: "GET";
    path: "/api/tournaments/{tournament_id}";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: null;
    response: Tournament;
  };
  cancelTournament: {
    method: "POST";
    path: "/api/tournaments/{tournament_id}/cancel";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: null;
    response: Tournament;
  };
  joinTournament: {
    method: "POST";
    path: "/api/tournaments/{tournament_id}/join";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: JoinTournamentRequest;
    response: Tournament;
  };
  submitTournamentMove: {
    method: "POST";
    path: "/api/tournaments/{tournament_id}/moves";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: TournamentMoveRequest;
    response: TournamentMoveResponse;
  };
  getTournamentPlay: {
    method: "GET";
    path: "/api/tournaments/{tournament_id}/play";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: null;
    response: TournamentPlay;
  };
  skipTournamentPuzzle: {
    method: "POST";
    path: "/api/tournaments/{tournament_id}/skip";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: SkipPuzzleRequest;
    response: TournamentPlay;
  };
  getTournamentStandings: {
    method: "GET";
    path: "/api/tournaments/{tournament_id}/standings";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: null;
    response: Standings;
  };
  startTournament: {
    method: "POST";
    path: "/api/tournaments/{tournament_id}/start";
    params: {
      tournament_id: Id;
    };
    query: null;
    body: null;
    response: Tournament;
  };
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "DeleteAccountRequest".
 */
export interface DeleteAccountRequest {
  password: GivenPassword | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Done".
 */
export interface Done {
  ok: true;
}
/**
 * The signed-in user, as told to that user only.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Me".
 */
export interface Me {
  created_at: UtcDatetime;
  display_name: string;
  email: string | null;
  is_guest: boolean;
  user_id: Id;
  username: string | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ChangeDisplayNameRequest".
 */
export interface ChangeDisplayNameRequest {
  new_display_name: DisplayName;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ChangePasswordRequest".
 */
export interface ChangePasswordRequest {
  current_password: GivenPassword;
  new_password: NewPassword;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PasswordResetRequest".
 */
export interface PasswordResetRequest {
  email: Email;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ResetPasswordRequest".
 */
export interface ResetPasswordRequest {
  new_password: NewPassword;
  token: string;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SignInRequest".
 */
export interface SignInRequest {
  identifier: string;
  password: GivenPassword;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SignUpRequest".
 */
export interface SignUpRequest {
  email: Email;
  password: NewPassword;
  username: Username;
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
  hints_used: Count;
  level_id: Id;
  mistake_limit: number | null;
  mistakes: ShownMistakes;
  paused: boolean;
  result: PlayerResult | null;
  seq: Seq;
  show_mistakes: boolean;
  started_at: UtcDatetime;
  status: SoloStatus;
  xp: XpGain | null;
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
  mistakes: Count | null;
  outcome: Outcome;
  player_id: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "XpGain".
 */
export interface XpGain {
  amount: Count;
  level_after: PlayerLevel;
  level_before: PlayerLevel;
  parts: XpPart[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "XpPart".
 */
export interface XpPart {
  kind: "solved" | "repeat" | "no_mistakes" | "speed" | "won" | "raced" | "forfeit" | "coop" | "same_partner" | "place";
  xp: Count;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SoloHint".
 */
export interface SoloHint {
  grid: Grid;
  hints_used: Count;
  kind: HintKind;
  seq: Seq;
  /**
   * @minItems 1
   */
  steps: HintStep[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "HintStep".
 */
export interface HintStep {
  action: string;
  area: CellIndex[];
  cells: CellIndex[];
  name: string;
  place: HintDigit | null;
  remove: HintDigit[];
  technique: HintTechnique | null;
  where: string;
  why: string;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "HintDigit".
 */
export interface HintDigit {
  cell: CellIndex;
  digit: Digit;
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
  xp: XpGain | null;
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
 * via the `definition` "Leaderboard".
 */
export interface Leaderboard {
  items: LeaderboardEntry[];
  period: LeaderboardPeriod;
  scope: LeaderboardScope;
  week_starts_at: UtcDatetime | null;
  you: OwnRank;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "LeaderboardEntry".
 */
export interface LeaderboardEntry {
  is_you: boolean;
  player: PlayerCard;
  rank: number;
  xp: Count;
}
/**
 * What other players see of an account. Never an email, never the internal user id.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PlayerCard".
 */
export interface PlayerCard {
  display_name: string;
  level: PlayerLevel;
  public_id: Id;
  username: string;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OwnRank".
 */
export interface OwnRank {
  listed: boolean;
  rank: number | null;
  xp: Count;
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
  active_game_id: Id | null;
  best_time_ms: DurationMs | null;
  completed: boolean;
  difficulty: Difficulty;
  level_id: Id;
  number: number;
}
/**
 * The same request starts a search and keeps it going.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "QuickMatchRequest".
 */
export interface QuickMatchRequest {
  difficulty: Difficulty;
  mode: RoomMode;
  search_id: SearchId;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "QuickMatchStatus".
 */
export interface QuickMatchStatus {
  /**
   * @maxItems 3
   */
  elsewhere: Difficulty[];
  game_id: Id | null;
  status: "waiting" | "matched" | "stopped";
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CancelQuickMatchRequest".
 */
export interface CancelQuickMatchRequest {
  search_id: SearchId;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "GameHistoryPage".
 */
export interface GameHistoryPage {
  items: HistoryGame[];
  page: number;
  page_size: number;
  total: Count;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "HistoryGame".
 */
export interface HistoryGame {
  difficulty: Difficulty;
  elapsed_ms: DurationMs;
  ended_at: UtcDatetime;
  game_id: Id;
  kind: GameMode;
  level_id: Id | null;
  number: number | null;
  offline: boolean;
  outcome: Outcome | null;
  status: "finished" | "failed" | "abandoned";
  xp: Count | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PlayerStats".
 */
export interface PlayerStats {
  coop_solved: Count;
  current_streak: Count;
  /**
   * @minItems 4
   * @maxItems 4
   */
  difficulties: DifficultyStats[];
  games_abandoned: Count;
  games_failed: Count;
  games_finished: Count;
  level: PlayerLevel;
  level_xp: Count;
  level_xp_needed: number;
  longest_streak: Count;
  play_time_ms: DurationMs;
  races_lost: Count;
  races_won: Count;
  xp: Count;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "DifficultyStats".
 */
export interface DifficultyStats {
  average_time_ms: DurationMs | null;
  best_time_ms: DurationMs | null;
  difficulty: Difficulty;
  finished: Count;
  levels_completed: Count;
}
/**
 * One choice per kind of notification, for all of the account's devices.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "NotificationSettings".
 */
export interface NotificationSettings {
  invites: boolean;
  tournaments: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OfflineDownloadRequest".
 */
export interface OfflineDownloadRequest {
  count: number;
  difficulty: Difficulty;
  /**
   * @maxItems 200
   */
  exclude: Id[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OfflineLevels".
 */
export interface OfflineLevels {
  levels: OfflineLevel[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OfflineLevel".
 */
export interface OfflineLevel {
  difficulty: Difficulty;
  level_id: Id;
  number: number;
  puzzle: Grid;
  ticket: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OfflineResultRequest".
 */
export interface OfflineResultRequest {
  grid: Grid;
  result_id: ResultId;
  ticket: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "OfflineResult".
 */
export interface OfflineResult {
  game_id: Id;
  result_id: ResultId;
  xp: XpGain;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushState".
 */
export interface PushState {
  available: boolean;
  public_key: string | null;
  subscriptions: PushSubscriptionInfo[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushSubscriptionInfo".
 */
export interface PushSubscriptionInfo {
  created_at: UtcDatetime;
  endpoint: PushEndpoint;
  subscription_id: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "AddPushSubscriptionRequest".
 */
export interface AddPushSubscriptionRequest {
  endpoint: PushEndpoint;
  keys: PushKeys;
  replaces: PushEndpoint | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "PushKeys".
 */
export interface PushKeys {
  auth: PushSecret;
  p256dh: PushKey;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RemovePushSubscriptionRequest".
 */
export interface RemovePushSubscriptionRequest {
  endpoint: PushEndpoint;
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
 * Everything to poll, in one answer.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SocialOverview".
 */
export interface SocialOverview {
  friends: Friend[];
  incoming: FriendRequest[];
  invites: RoomInvite[];
  outgoing: FriendRequest[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Friend".
 */
export interface Friend {
  player: PlayerCard;
  status: Status;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Status".
 */
export interface Status {
  difficulty: Difficulty | null;
  state: PresenceState;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "FriendRequest".
 */
export interface FriendRequest {
  player: PlayerCard;
  sent_at: UtcDatetime;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RoomInvite".
 */
export interface RoomInvite {
  difficulty: Difficulty;
  invite_id: Id;
  mode: RoomMode;
  player: PlayerCard;
  sent_at: UtcDatetime;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "BlockList".
 */
export interface BlockList {
  items: PlayerCard[];
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SocialSettings".
 */
export interface SocialSettings {
  invite_code: InviteCode;
  status_hidden: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SendRoomInviteRequest".
 */
export interface SendRoomInviteRequest {
  game_id: Id;
  public_id: Id;
}
/**
 * Where an accepted invite leads: join it as a room joined by code.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "RoomInviteTarget".
 */
export interface RoomInviteTarget {
  difficulty: Difficulty;
  game_id: Id;
  join_code: JoinCode;
  mode: RoomMode;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SendFriendRequest".
 */
export interface SendFriendRequest {
  username: Username;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "FriendRequestResult".
 */
export interface FriendRequestResult {
  player: PlayerCard;
  state: RelationState;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SendFriendRequestByCode".
 */
export interface SendFriendRequestByCode {
  invite_code: InviteCode;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "ChangeSocialSettingsRequest".
 */
export interface ChangeSocialSettingsRequest {
  status_hidden: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentList".
 */
export interface TournamentList {
  items: Tournament[];
}
/**
 * A tournament seen from outside. It carries no puzzle and not even how many there are.
 *
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Tournament".
 */
export interface Tournament {
  difficulty: TournamentDifficulty;
  ends_at: UtcDatetime;
  is_host: boolean;
  join_closes_at: UtcDatetime;
  join_code: JoinCode | null;
  joined: boolean;
  kind: TournamentKind;
  name: string;
  participant_count: Count;
  results_final: boolean;
  server_time: UtcDatetime;
  starts_at: UtcDatetime;
  status: TournamentStatus;
  tournament_id: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "CreateTournamentRequest".
 */
export interface CreateTournamentRequest {
  difficulty: TournamentDifficulty;
  length_minutes: number;
  name: TournamentName;
  starts_at: UtcDatetime | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "JoinTournamentRequest".
 */
export interface JoinTournamentRequest {
  join_code: JoinCode | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentMoveRequest".
 */
export interface TournamentMoveRequest {
  action: MoveAction;
  move_id: MoveId;
  puzzle_number: PuzzleNumber;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentMoveResponse".
 */
export interface TournamentMoveResponse {
  changes: CellState[];
  move_id: MoveId;
  play: TournamentPlay;
  puzzle_number: PuzzleNumber;
  seq: Seq;
  solved: boolean;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentPlay".
 */
export interface TournamentPlay {
  all_solved: boolean;
  ends_at: UtcDatetime;
  locked_until: UtcDatetime | null;
  puzzle: TournamentPuzzle | null;
  review_notice: string | null;
  server_time: UtcDatetime;
  skip_available_at: UtcDatetime | null;
  solved_count: Count;
  starts_at: UtcDatetime;
  status: TournamentStatus;
  tournament_id: Id;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "TournamentPuzzle".
 */
export interface TournamentPuzzle {
  board: BoardState;
  difficulty: Difficulty;
  mistakes: Count;
  number: PuzzleNumber;
  seq: Seq;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "SkipPuzzleRequest".
 */
export interface SkipPuzzleRequest {
  puzzle_number: PuzzleNumber;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Standings".
 */
export interface Standings {
  final: boolean;
  participant_count: Count;
  review_notice: string | null;
  status: TournamentStatus;
  top: Standing[];
  tournament_id: Id;
  you: Standing | null;
}
/**
 * This interface was referenced by `Endpoints`'s JSON-Schema
 * via the `definition` "Standing".
 */
export interface Standing {
  display_name: string;
  last_solve_ms: DurationMs | null;
  place: number | null;
  solved: Count;
  you: boolean;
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
