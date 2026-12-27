"""Declaration of the REST endpoints, used ONLY to export the OpenAPI schema.

This router is never mounted in app.main: the functions have no implementation.
Real routes must use the same paths, models and status codes.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from app.contract import auth, match, offline, push, rest, social, stats, tournaments
from app.contract.common import Id, JoinCode

router = APIRouter(prefix="/api")


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    # 422 is always listed: it replaces FastAPI's default validation error shape.
    return {status: {"model": rest.ErrorResponse} for status in (*statuses, 401, 422)}


GameId = Annotated[Id, Path()]


@router.get("/levels", operation_id="listLevels", responses=_errors())
def list_levels(query: Annotated[rest.LevelQuery, Query()]) -> rest.LevelPage:
    raise NotImplementedError


@router.post("/games", operation_id="startSoloGame", status_code=201, responses=_errors(404))
def start_solo_game(body: rest.StartSoloGameRequest) -> rest.SoloGame:
    raise NotImplementedError


@router.post("/offline/levels", operation_id="downloadLevels", responses=_errors(429))
def download_levels(body: offline.OfflineDownloadRequest) -> offline.OfflineLevels:
    raise NotImplementedError


@router.post(
    "/offline/results", operation_id="submitOfflineResult", responses=_errors(404, 409, 429)
)
def submit_offline_result(body: offline.OfflineResultRequest) -> offline.OfflineResult:
    raise NotImplementedError


@router.get("/games/{game_id}", operation_id="getGame", responses=_errors(404))
def get_game(game_id: GameId) -> rest.SoloGame:
    raise NotImplementedError


@router.post("/games/{game_id}/moves", operation_id="submitMove", responses=_errors(404, 409, 429))
def submit_move(game_id: GameId, body: rest.SoloMoveRequest) -> rest.SoloMoveResponse:
    raise NotImplementedError


@router.post("/games/{game_id}/hint", operation_id="getHint", responses=_errors(404, 409, 429))
def get_hint(game_id: GameId) -> rest.SoloHint:
    raise NotImplementedError


@router.post("/games/{game_id}/pause", operation_id="pauseGame", responses=_errors(404, 409))
def pause_game(game_id: GameId) -> rest.SoloGame:
    raise NotImplementedError


@router.post("/games/{game_id}/resume", operation_id="resumeGame", responses=_errors(404, 409))
def resume_game(game_id: GameId) -> rest.SoloGame:
    raise NotImplementedError


@router.post("/rooms", operation_id="createRoom", status_code=201, responses=_errors(403, 429, 503))
def create_room(body: rest.CreateRoomRequest) -> rest.Room:
    raise NotImplementedError


@router.get("/rooms/{join_code}", operation_id="getRoomByCode", responses=_errors(404, 429))
def get_room_by_code(join_code: Annotated[JoinCode, Path()]) -> rest.Room:
    raise NotImplementedError


@router.post("/match", operation_id="pollQuickMatch", responses=_errors(403, 429, 503))
def poll_quick_match(body: match.QuickMatchRequest) -> match.QuickMatchStatus:
    raise NotImplementedError


@router.post("/match/cancel", operation_id="cancelQuickMatch", responses=_errors(403, 429))
def cancel_quick_match(body: match.CancelQuickMatchRequest) -> auth.Done:
    raise NotImplementedError


@router.get("/me/stats", operation_id="getMyStats", responses=_errors())
def get_my_stats() -> stats.PlayerStats:
    raise NotImplementedError


@router.get("/me/games", operation_id="listMyGames", responses=_errors())
def list_my_games(query: Annotated[stats.GameHistoryQuery, Query()]) -> stats.GameHistoryPage:
    raise NotImplementedError


# --- Tournaments -----------------------------------------------------------

TournamentId = Annotated[Id, Path()]


@router.get("/tournaments", operation_id="listTournaments", responses=_errors())
def list_tournaments() -> tournaments.TournamentList:
    raise NotImplementedError


@router.post(
    "/tournaments",
    operation_id="createTournament",
    status_code=201,
    responses=_errors(403, 409, 429, 503),
)
def create_tournament(body: tournaments.CreateTournamentRequest) -> tournaments.Tournament:
    raise NotImplementedError


@router.get(
    "/tournaments/by-code/{join_code}",
    operation_id="getTournamentByCode",
    responses=_errors(404, 429),
)
def get_tournament_by_code(join_code: Annotated[JoinCode, Path()]) -> tournaments.Tournament:
    raise NotImplementedError


@router.get("/tournaments/{tournament_id}", operation_id="getTournament", responses=_errors(404))
def get_tournament(tournament_id: TournamentId) -> tournaments.Tournament:
    raise NotImplementedError


@router.post(
    "/tournaments/{tournament_id}/join",
    operation_id="joinTournament",
    responses=_errors(403, 404, 409, 429),
)
def join_tournament(
    tournament_id: TournamentId, body: tournaments.JoinTournamentRequest
) -> tournaments.Tournament:
    raise NotImplementedError


@router.post(
    "/tournaments/{tournament_id}/start",
    operation_id="startTournament",
    responses=_errors(403, 404, 409),
)
def start_tournament(tournament_id: TournamentId) -> tournaments.Tournament:
    raise NotImplementedError


@router.post(
    "/tournaments/{tournament_id}/cancel",
    operation_id="cancelTournament",
    responses=_errors(403, 404, 409),
)
def cancel_tournament(tournament_id: TournamentId) -> tournaments.Tournament:
    raise NotImplementedError


@router.get(
    "/tournaments/{tournament_id}/play",
    operation_id="getTournamentPlay",
    responses=_errors(404),
)
def get_tournament_play(tournament_id: TournamentId) -> tournaments.TournamentPlay:
    raise NotImplementedError


@router.post(
    "/tournaments/{tournament_id}/moves",
    operation_id="submitTournamentMove",
    responses=_errors(403, 404, 409, 429),
)
def submit_tournament_move(
    tournament_id: TournamentId, body: tournaments.TournamentMoveRequest
) -> tournaments.TournamentMoveResponse:
    raise NotImplementedError


@router.post(
    "/tournaments/{tournament_id}/skip",
    operation_id="skipTournamentPuzzle",
    responses=_errors(403, 404, 409, 429),
)
def skip_tournament_puzzle(
    tournament_id: TournamentId, body: tournaments.SkipPuzzleRequest
) -> tournaments.TournamentPlay:
    raise NotImplementedError


@router.get(
    "/tournaments/{tournament_id}/standings",
    operation_id="getTournamentStandings",
    responses=_errors(404),
)
def get_tournament_standings(tournament_id: TournamentId) -> tournaments.Standings:
    raise NotImplementedError


# --- Notifications ---------------------------------------------------------


@router.get(
    "/notifications/settings", operation_id="getNotificationSettings", responses=_errors(403)
)
def get_notification_settings() -> push.NotificationSettings:
    raise NotImplementedError


@router.patch(
    "/notifications/settings", operation_id="changeNotificationSettings", responses=_errors(403)
)
def change_notification_settings(body: push.NotificationSettings) -> push.NotificationSettings:
    raise NotImplementedError


@router.get("/push", operation_id="getPushState", responses=_errors(403))
def get_push_state() -> push.PushState:
    raise NotImplementedError


@router.post(
    "/push/subscriptions",
    operation_id="addPushSubscription",
    responses=_errors(403, 404, 429, 503),
)
def add_push_subscription(body: push.AddPushSubscriptionRequest) -> push.PushSubscriptionInfo:
    raise NotImplementedError


@router.post(
    "/push/subscriptions/remove", operation_id="removePushSubscription", responses=_errors(403)
)
def remove_push_subscription(body: push.RemovePushSubscriptionRequest) -> auth.Done:
    raise NotImplementedError


# --- Identity --------------------------------------------------------------


@router.post(
    "/auth/guest",
    operation_id="createGuest",
    status_code=201,
    # 200: the caller already has a session, and gets that user back.
    responses={200: {"model": auth.Me}, **_errors(403, 429)},
)
def create_guest() -> auth.Me:
    raise NotImplementedError


@router.get("/auth/me", operation_id="getMe", responses=_errors())
def get_me() -> auth.Me:
    raise NotImplementedError


@router.patch("/auth/me", operation_id="changeDisplayName", responses=_errors(403))
def change_display_name(body: auth.ChangeDisplayNameRequest) -> auth.Me:
    raise NotImplementedError


@router.post(
    "/auth/sign-up", operation_id="signUp", status_code=201, responses=_errors(403, 409, 429)
)
def sign_up(body: auth.SignUpRequest) -> auth.Me:
    raise NotImplementedError


@router.post("/auth/sign-in", operation_id="signIn", responses=_errors(403, 429))
def sign_in(body: auth.SignInRequest) -> auth.Me:
    raise NotImplementedError


@router.post("/auth/sign-out", operation_id="signOut", responses=_errors(403))
def sign_out() -> auth.Done:
    raise NotImplementedError


@router.post("/auth/sign-out-all", operation_id="signOutEverywhere", responses=_errors(403))
def sign_out_everywhere() -> auth.Done:
    raise NotImplementedError


@router.post("/auth/password", operation_id="changePassword", responses=_errors(403, 429))
def change_password(body: auth.ChangePasswordRequest) -> auth.Me:
    raise NotImplementedError


@router.post(
    "/auth/password-reset",
    operation_id="requestPasswordReset",
    status_code=202,
    responses=_errors(403, 429, 503),
)
def request_password_reset(body: auth.PasswordResetRequest) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/auth/password-reset/confirm",
    operation_id="resetPassword",
    responses=_errors(400, 403, 429),
)
def reset_password(body: auth.ResetPasswordRequest) -> auth.Done:
    raise NotImplementedError


@router.post("/auth/delete", operation_id="deleteAccount", responses=_errors(403, 429))
def delete_account(body: auth.DeleteAccountRequest) -> auth.Done:
    raise NotImplementedError


# --- Friends, invites and leaderboard --------------------------------------

PublicId = Annotated[Id, Path()]
InviteId = Annotated[Id, Path()]


@router.get("/social", operation_id="getSocial", responses=_errors(403))
def get_social() -> social.SocialOverview:
    raise NotImplementedError


@router.get("/social/blocks", operation_id="listBlocked", responses=_errors(403))
def list_blocked() -> social.BlockList:
    raise NotImplementedError


@router.get("/social/settings", operation_id="getSocialSettings", responses=_errors(403))
def get_social_settings() -> social.SocialSettings:
    raise NotImplementedError


@router.patch("/social/settings", operation_id="changeSocialSettings", responses=_errors(403))
def change_social_settings(body: social.ChangeSocialSettingsRequest) -> social.SocialSettings:
    raise NotImplementedError


@router.post("/social/invite-code", operation_id="renewInviteCode", responses=_errors(403, 429))
def renew_invite_code() -> social.SocialSettings:
    raise NotImplementedError


@router.post(
    "/social/requests", operation_id="sendFriendRequest", responses=_errors(403, 404, 409, 429)
)
def send_friend_request(body: social.SendFriendRequest) -> social.FriendRequestResult:
    raise NotImplementedError


@router.post(
    "/social/requests/by-code",
    operation_id="sendFriendRequestByCode",
    responses=_errors(403, 404, 409, 429),
)
def send_friend_request_by_code(
    body: social.SendFriendRequestByCode,
) -> social.FriendRequestResult:
    raise NotImplementedError


@router.post(
    "/social/requests/{public_id}/accept",
    operation_id="acceptFriendRequest",
    responses=_errors(403, 404, 409),
)
def accept_friend_request(public_id: PublicId) -> social.FriendRequestResult:
    raise NotImplementedError


@router.post(
    "/social/requests/{public_id}/decline",
    operation_id="declineFriendRequest",
    responses=_errors(403, 404),
)
def decline_friend_request(public_id: PublicId) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/requests/{public_id}/cancel",
    operation_id="cancelFriendRequest",
    responses=_errors(403, 404),
)
def cancel_friend_request(public_id: PublicId) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/friends/{public_id}/remove", operation_id="removeFriend", responses=_errors(403, 404)
)
def remove_friend(public_id: PublicId) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/blocks/{public_id}", operation_id="blockPlayer", responses=_errors(403, 404, 409)
)
def block_player(public_id: PublicId) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/blocks/{public_id}/unblock",
    operation_id="unblockPlayer",
    responses=_errors(403, 404),
)
def unblock_player(public_id: PublicId) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/invites", operation_id="sendRoomInvite", responses=_errors(403, 404, 409, 429)
)
def send_room_invite(body: social.SendRoomInviteRequest) -> auth.Done:
    raise NotImplementedError


@router.post(
    "/social/invites/{invite_id}/accept",
    operation_id="acceptRoomInvite",
    responses=_errors(403, 404),
)
def accept_room_invite(invite_id: InviteId) -> social.RoomInviteTarget:
    raise NotImplementedError


@router.post(
    "/social/invites/{invite_id}/dismiss",
    operation_id="dismissRoomInvite",
    responses=_errors(403, 404),
)
def dismiss_room_invite(invite_id: InviteId) -> auth.Done:
    raise NotImplementedError


@router.get("/leaderboard", operation_id="getLeaderboard", responses=_errors(403, 429))
def get_leaderboard(query: Annotated[social.LeaderboardQuery, Query()]) -> social.Leaderboard:
    raise NotImplementedError
