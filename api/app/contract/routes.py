"""Declaration of the REST endpoints, used ONLY to export the OpenAPI schema.

This router is never mounted in app.main: the functions have no implementation.
Real routes must use the same paths, models and status codes.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from app.contract import rest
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


@router.post("/rooms", operation_id="createRoom", status_code=201, responses=_errors())
def create_room(body: rest.CreateRoomRequest) -> rest.Room:
    raise NotImplementedError


@router.get("/rooms/{join_code}", operation_id="getRoomByCode", responses=_errors(404))
def get_room_by_code(join_code: Annotated[JoinCode, Path()]) -> rest.Room:
    raise NotImplementedError
