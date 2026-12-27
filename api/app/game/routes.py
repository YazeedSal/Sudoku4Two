"""The solo endpoints declared in app/contract/routes.py."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.contract import offline as offline_contract
from app.contract import rest
from app.contract.common import Id
from app.errors import errors
from app.game import offline, service
from app.identity import ratelimit as limits
from app.identity.deps import CurrentUser, Database

router = APIRouter(prefix="/api")

GameId = Annotated[Id, Path()]


@router.get("/levels", operation_id="listLevels", responses=errors())
async def list_levels(
    query: Annotated[rest.LevelQuery, Query()], db: Database, user: CurrentUser
) -> rest.LevelPage:
    return await service.list_levels(db, user, query)


@router.post("/games", operation_id="startSoloGame", status_code=201, responses=errors(404))
async def start_solo_game(
    body: rest.StartSoloGameRequest, db: Database, user: CurrentUser
) -> rest.SoloGame:
    limits.check(limits.GAME_STARTS_PER_USER, str(user.id))
    return await service.start_game(db, user, body)


@router.get("/games/{game_id}", operation_id="getGame", responses=errors(404))
async def get_game(game_id: GameId, db: Database, user: CurrentUser) -> rest.SoloGame:
    return await service.get_game(db, user, game_id)


@router.post("/games/{game_id}/moves", operation_id="submitMove", responses=errors(404, 409, 429))
async def submit_move(
    game_id: GameId, body: rest.SoloMoveRequest, db: Database, user: CurrentUser
) -> rest.SoloMoveResponse:
    limits.check(limits.MOVES_PER_USER, str(user.id))
    return await service.submit_move(db, user, game_id, body)


@router.post("/games/{game_id}/hint", operation_id="getHint", responses=errors(404, 409, 429))
async def get_hint(game_id: GameId, db: Database, user: CurrentUser) -> rest.SoloHint:
    limits.check(limits.HINTS_PER_USER, str(user.id))
    return await service.get_hint(db, user, game_id)


@router.post("/games/{game_id}/pause", operation_id="pauseGame", responses=errors(404, 409))
async def pause_game(game_id: GameId, db: Database, user: CurrentUser) -> rest.SoloGame:
    return await service.set_paused(db, user, game_id, True)


@router.post("/games/{game_id}/resume", operation_id="resumeGame", responses=errors(404, 409))
async def resume_game(game_id: GameId, db: Database, user: CurrentUser) -> rest.SoloGame:
    return await service.set_paused(db, user, game_id, False)


@router.post("/offline/levels", operation_id="downloadLevels", responses=errors(429))
async def download_levels(
    body: offline_contract.OfflineDownloadRequest, db: Database, user: CurrentUser
) -> offline_contract.OfflineLevels:
    limits.check(limits.OFFLINE_DOWNLOADS_PER_USER, str(user.id))
    return await offline.download(db, user, body)


@router.post(
    "/offline/results", operation_id="submitOfflineResult", responses=errors(404, 409, 429)
)
async def submit_offline_result(
    body: offline_contract.OfflineResultRequest, db: Database, user: CurrentUser
) -> offline_contract.OfflineResult:
    limits.check(limits.OFFLINE_RESULTS_PER_USER, str(user.id))
    return await offline.submit(db, user, body)
