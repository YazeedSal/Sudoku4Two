"""Declaration of the REST endpoints, used ONLY to export the OpenAPI schema.

This router is never mounted in app.main: the functions have no implementation.
Real routes must use the same paths, models and status codes.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from app.contract import auth, rest, stats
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


@router.get("/games/{game_id}", operation_id="getGame", responses=_errors(404))
def get_game(game_id: GameId) -> rest.SoloGame:
    raise NotImplementedError


@router.post("/games/{game_id}/moves", operation_id="submitMove", responses=_errors(404, 409, 429))
def submit_move(game_id: GameId, body: rest.SoloMoveRequest) -> rest.SoloMoveResponse:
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


@router.get("/me/stats", operation_id="getMyStats", responses=_errors())
def get_my_stats() -> stats.PlayerStats:
    raise NotImplementedError


@router.get("/me/games", operation_id="listMyGames", responses=_errors())
def list_my_games(query: Annotated[stats.GameHistoryQuery, Query()]) -> stats.GameHistoryPage:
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
    responses=_errors(403, 429),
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
