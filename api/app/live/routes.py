"""The room and quick match endpoints declared in app/contract/routes.py."""

from typing import Annotated

from fastapi import APIRouter, Path, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.contract import auth, match, rest
from app.contract.common import JoinCode
from app.errors import ApiError, errors
from app.game import clock
from app.identity import ratelimit as limits
from app.identity.deps import CurrentUser, Database
from app.live import rooms
from app.live.matchmaker import matchmaker
from app.live.models import OPEN_STATUSES, LiveGame, LiveSeat
from app.puzzles.models import ROOM_POOL, Puzzle
from app.tournaments.reserved import not_reserved

router = APIRouter(prefix="/api")


@router.post("/rooms", operation_id="createRoom", status_code=201, responses=errors(403, 429, 503))
async def create_room(body: rest.CreateRoomRequest, db: Database, user: CurrentUser) -> rest.Room:
    limits.check(limits.ROOM_CREATES_PER_USER, str(user.id))
    puzzle = await db.scalar(
        select(Puzzle.id)
        .where(Puzzle.pool == ROOM_POOL, Puzzle.difficulty == body.difficulty, not_reserved())
        .limit(1)
    )
    if puzzle is None:
        raise ApiError(
            503, "service_unavailable", "There are no puzzles for rooms of this difficulty yet."
        )
    try:
        game = await rooms.new_room(db, body.mode, body.difficulty, {1: user.id}, clock.now())
        await db.commit()
    except IntegrityError:
        # The account was deleted meanwhile (or, hardly ever, no free join code was found).
        raise ApiError(503, "service_unavailable", "Try again.") from None
    return _room(game, 1)


def _room(game: LiveGame, players: int) -> rest.Room:
    return rest.Room(
        game_id=str(game.id),
        join_code=game.join_code,
        mode=game.mode,
        difficulty=game.difficulty,
        status=game.status,
        player_count=players,
    )


@router.get("/rooms/{join_code}", operation_id="getRoomByCode", responses=errors(404, 429))
async def get_room_by_code(
    join_code: Annotated[JoinCode, Path()], request: Request, db: Database, user: CurrentUser
) -> rest.Room:
    limits.check(limits.ROOM_LOOKUPS_PER_IP, limits.client_address(request))
    limits.check(limits.ROOM_LOOKUPS_PER_USER, str(user.id))
    game = await db.scalar(
        select(LiveGame).where(
            LiveGame.join_code == join_code,
            LiveGame.status.in_(OPEN_STATUSES),
            # A quick match is for the two it paired.
            LiveGame.ready_by.is_(None),
        )
    )
    if game is None:
        raise ApiError(404, "not_found", "There is no such room.")
    players = await db.scalar(select(func.count()).where(LiveSeat.game_id == game.id))
    return _room(game, players)


@router.post("/match", operation_id="pollQuickMatch", responses=errors(403, 429, 503))
async def poll_quick_match(
    body: match.QuickMatchRequest, request: Request, db: Database, user: CurrentUser
) -> match.QuickMatchStatus:
    return await matchmaker.poll(db, user.id, limits.client_address(request), body)


@router.post("/match/cancel", operation_id="cancelQuickMatch", responses=errors(403, 429))
async def cancel_quick_match(
    body: match.CancelQuickMatchRequest, db: Database, user: CurrentUser
) -> auth.Done:
    limits.check(limits.MATCH_POLLS_PER_USER, str(user.id))
    user_id = user.id
    await db.commit()
    await matchmaker.cancel(user_id, body.search_id)
    return auth.Done(ok=True)
