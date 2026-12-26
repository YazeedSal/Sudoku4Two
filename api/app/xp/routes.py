"""The /api/me endpoints declared in app/contract/routes.py."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.contract import stats as contract
from app.errors import errors
from app.identity.deps import CurrentUser, Database
from app.xp import stats

router = APIRouter(prefix="/api/me")


@router.get("/stats", operation_id="getMyStats", responses=errors())
async def get_my_stats(db: Database, user: CurrentUser) -> contract.PlayerStats:
    return await stats.player_stats(db, user)


@router.get("/games", operation_id="listMyGames", responses=errors())
async def list_my_games(
    query: Annotated[contract.GameHistoryQuery, Query()], db: Database, user: CurrentUser
) -> contract.GameHistoryPage:
    return await stats.game_history(db, user, query)
