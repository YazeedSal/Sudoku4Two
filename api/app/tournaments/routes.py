"""The tournament endpoints declared in app/contract/routes.py."""

from typing import Annotated

from fastapi import APIRouter, Path, Request

from app.contract import tournaments as contract
from app.contract.common import Id, JoinCode
from app.errors import errors
from app.identity import ratelimit as limits
from app.identity.deps import AccountUser, CurrentUser, Database
from app.tournaments import play, service, standings

router = APIRouter(prefix="/api/tournaments")

TournamentId = Annotated[Id, Path()]


@router.get("", operation_id="listTournaments", responses=errors())
async def list_tournaments(db: Database, user: CurrentUser) -> contract.TournamentList:
    return await service.list_tournaments(db, user)


@router.post(
    "", operation_id="createTournament", status_code=201, responses=errors(403, 409, 429, 503)
)
async def create_tournament(
    body: contract.CreateTournamentRequest, db: Database, user: AccountUser
) -> contract.Tournament:
    return await service.create(db, user, body)


@router.get("/by-code/{join_code}", operation_id="getTournamentByCode", responses=errors(404, 429))
async def get_tournament_by_code(
    join_code: Annotated[JoinCode, Path()], request: Request, db: Database, user: CurrentUser
) -> contract.Tournament:
    limits.check(service.LOOKUPS_PER_IP, limits.client_address(request))
    limits.check(service.LOOKUPS_PER_USER, str(user.id))
    return await service.get_by_code(db, user, join_code)


@router.get("/{tournament_id}", operation_id="getTournament", responses=errors(404))
async def get_tournament(
    tournament_id: TournamentId, db: Database, user: CurrentUser
) -> contract.Tournament:
    return await service.get(db, user, tournament_id)


@router.post(
    "/{tournament_id}/join",
    operation_id="joinTournament",
    responses=errors(403, 404, 409, 429),
)
async def join_tournament(
    tournament_id: TournamentId,
    body: contract.JoinTournamentRequest,
    request: Request,
    db: Database,
    user: CurrentUser,
) -> contract.Tournament:
    address = limits.client_address(request)
    return await service.join(db, user, tournament_id, body.join_code, address)


@router.post(
    "/{tournament_id}/start", operation_id="startTournament", responses=errors(403, 404, 409)
)
async def start_tournament(
    tournament_id: TournamentId, db: Database, user: CurrentUser
) -> contract.Tournament:
    return await service.start(db, user, tournament_id)


@router.post(
    "/{tournament_id}/cancel", operation_id="cancelTournament", responses=errors(403, 404, 409)
)
async def cancel_tournament(
    tournament_id: TournamentId, db: Database, user: CurrentUser
) -> contract.Tournament:
    return await service.cancel(db, user, tournament_id)


@router.get("/{tournament_id}/play", operation_id="getTournamentPlay", responses=errors(404))
async def get_tournament_play(
    tournament_id: TournamentId, db: Database, user: CurrentUser
) -> contract.TournamentPlay:
    return await play.get_play(db, user, tournament_id)


@router.post(
    "/{tournament_id}/moves",
    operation_id="submitTournamentMove",
    responses=errors(403, 404, 409, 429),
)
async def submit_tournament_move(
    tournament_id: TournamentId,
    body: contract.TournamentMoveRequest,
    db: Database,
    user: CurrentUser,
) -> contract.TournamentMoveResponse:
    limits.check(limits.MOVES_PER_USER, str(user.id))
    return await play.submit_move(db, user, tournament_id, body)


@router.post(
    "/{tournament_id}/skip",
    operation_id="skipTournamentPuzzle",
    responses=errors(403, 404, 409, 429),
)
async def skip_tournament_puzzle(
    tournament_id: TournamentId, body: contract.SkipPuzzleRequest, db: Database, user: CurrentUser
) -> contract.TournamentPlay:
    limits.check(limits.MOVES_PER_USER, str(user.id))
    return await play.skip(db, user, tournament_id, body.puzzle_number)


@router.get(
    "/{tournament_id}/standings",
    operation_id="getTournamentStandings",
    responses=errors(404),
)
async def get_tournament_standings(
    tournament_id: TournamentId, db: Database, user: CurrentUser
) -> contract.Standings:
    return await standings.standings(db, user, tournament_id)
