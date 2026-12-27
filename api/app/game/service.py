"""Solo games in the database. Every change to a game is made with its row locked."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.contract import rest
from app.contract.common import BoardState, CellState, Id, PlayerResult
from app.contract.xp import XpGain
from app.errors import ApiError
from app.game import board as rules
from app.game import clock, hint_text, hooks
from app.game.models import GameMove, SoloGameRow
from app.identity.models import User
from app.puzzles.models import LEVEL_POOL, Puzzle
from app.xp.service import solo_gain
from engine.hints import find_hint

# Resends are of moves that just went unanswered, so a short memory is enough.
MOVES_KEPT = 256
# A solo game has one seat. Account ids are not used as player ids.
SOLO_PLAYER_ID = "p1"
_OUTCOMES = {"finished": "solved", "failed": "failed", "abandoned": "abandoned"}


def _not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"There is no such {what}.")


def _not_active() -> ApiError:
    return ApiError(409, "game_not_active", "This game is over.")


def _uuid(value: str, what: str) -> uuid.UUID:
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        raise _not_found(what) from None
    # Only the form the server itself writes is an id.
    if str(parsed) != value:
        raise _not_found(what)
    return parsed


def _board(game: SoloGameRow) -> rules.Board:
    return rules.Board(game.puzzle.clues, game.grid, tuple(game.notes))


def _result(game: SoloGameRow) -> PlayerResult | None:
    if game.status == "active":
        return None
    return PlayerResult(
        player_id=SOLO_PLAYER_ID,
        outcome=_OUTCOMES[game.status],
        filled_cells=rules.filled_cells(_board(game)),
        mistakes=game.mistakes if game.show_mistakes else None,
        duration_ms=game.elapsed_ms
        if game.status == "finished" and game.client_result_id is None
        else None,
    )


def view(game: SoloGameRow, xp: XpGain | None = None) -> rest.SoloGame:
    board = _board(game)
    shown = game.show_mistakes
    return rest.SoloGame(
        game_id=str(game.id),
        level_id=str(game.puzzle_id),
        difficulty=game.puzzle.difficulty,
        status=game.status,
        paused=game.status == "active" and game.clock_at is None,
        seq=game.seq,
        board=BoardState(
            puzzle=board.puzzle,
            grid=board.grid,
            notes=list(board.notes),
            wrong_cells=rules.wrong_cells(board, game.puzzle.solution) if shown else [],
        ),
        show_mistakes=shown,
        mistake_limit=rest.SOLO_MISTAKE_LIMIT if shown else None,
        mistakes=game.mistakes if shown else None,
        filled_cells=rules.filled_cells(board),
        elapsed_ms=game.elapsed_ms,
        hints_used=game.hints_used,
        started_at=game.started_at,
        result=_result(game),
        xp=xp,
    )


def _count_time(game: SoloGameRow) -> None:
    """Adds the time since the last request, if the clock runs."""
    if game.clock_at is not None:
        now = clock.now()
        game.elapsed_ms += clock.counted_ms(game.clock_at, now)
        game.clock_at = now


def _end(game: SoloGameRow, status: str) -> None:
    game.status = status
    game.clock_at = None
    game.ended_at = clock.now()


async def _locked_game(db: AsyncSession, user: User, game_id: Id) -> SoloGameRow:
    """The caller's game, locked until the transaction ends. Others' games do not exist."""
    game = await db.scalar(
        select(SoloGameRow)
        .options(joinedload(SoloGameRow.puzzle, innerjoin=True))
        .where(SoloGameRow.id == _uuid(game_id, "game"), SoloGameRow.user_id == user.id)
        .with_for_update(of=SoloGameRow)
    )
    if game is None:
        raise _not_found("game")
    return game


async def list_levels(db: AsyncSession, user: User, query: rest.LevelQuery) -> rest.LevelPage:
    where = (Puzzle.pool == LEVEL_POOL, Puzzle.difficulty == query.difficulty)
    total = await db.scalar(select(func.count()).where(*where))
    offset = (query.page - 1) * query.page_size
    levels = []
    # Not asking past the end also keeps an absurd page number out of the database.
    if offset < total:
        levels = (
            await db.execute(
                select(Puzzle.id, Puzzle.number)
                .where(*where)
                .order_by(Puzzle.number)
                .offset(offset)
                .limit(query.page_size)
            )
        ).all()
    mine = (
        SoloGameRow.user_id == user.id,
        SoloGameRow.puzzle_id.in_([level.id for level in levels]),
    )
    best = dict(
        (
            await db.execute(
                select(
                    SoloGameRow.puzzle_id,
                    # A game with hints completes the level, but sets no best time.
                    func.min(SoloGameRow.elapsed_ms).filter(
                        SoloGameRow.hints_used == 0, SoloGameRow.client_result_id.is_(None)
                    ),
                )
                .where(*mine, SoloGameRow.status == "finished")
                .group_by(SoloGameRow.puzzle_id)
            )
        ).all()
    )
    active = dict(
        (
            await db.execute(
                select(SoloGameRow.puzzle_id, SoloGameRow.id).where(
                    *mine, SoloGameRow.status == "active"
                )
            )
        ).all()
    )
    return rest.LevelPage(
        items=[
            rest.LevelSummary(
                level_id=str(level.id),
                difficulty=query.difficulty,
                number=level.number,
                completed=level.id in best,
                best_time_ms=best.get(level.id),
                active_game_id=str(active[level.id]) if level.id in active else None,
            )
            for level in levels
        ],
        page=query.page,
        page_size=query.page_size,
        total=total,
    )


async def start_game(
    db: AsyncSession, user: User, request: rest.StartSoloGameRequest
) -> rest.SoloGame:
    puzzle = await db.scalar(
        select(Puzzle).where(
            Puzzle.id == _uuid(request.level_id, "level"), Puzzle.pool == LEVEL_POOL
        )
    )
    if puzzle is None:
        raise _not_found("level")
    # One start at a time per user, so that two cannot both leave an active game behind.
    locked = await db.scalar(
        select(User.id).where(User.id == user.id).with_for_update(key_share=True)
    )
    if locked is None:
        raise ApiError(401, "unauthorized", "You are not signed in.")
    old = await db.scalar(
        select(SoloGameRow)
        .where(
            SoloGameRow.user_id == user.id,
            SoloGameRow.puzzle_id == puzzle.id,
            SoloGameRow.status == "active",
        )
        .with_for_update()
    )
    if old is not None:
        _count_time(old)
        _end(old, "abandoned")
        await db.execute(delete(GameMove).where(GameMove.game_id == old.id))
        # Before the insert: there is room for one active game only.
        await db.flush()
    now = clock.now()
    board = rules.new_board(puzzle.clues)
    game = SoloGameRow(
        user_id=user.id,
        puzzle=puzzle,
        puzzle_id=puzzle.id,
        status="active",
        show_mistakes=request.show_mistakes,
        grid=board.grid,
        notes=list(board.notes),
        seq=0,
        mistakes=0,
        hints_used=0,
        elapsed_ms=0,
        clock_at=now,
        started_at=now,
    )
    db.add(game)
    await db.commit()
    return view(game)


async def get_game(db: AsyncSession, user: User, game_id: Id) -> rest.SoloGame:
    game = await _locked_game(db, user, game_id)
    _count_time(game)
    xp = await solo_gain(db, game)
    await db.commit()
    return view(game, xp)


async def set_paused(db: AsyncSession, user: User, game_id: Id, paused: bool) -> rest.SoloGame:
    """Repeating either direction changes nothing."""
    game = await _locked_game(db, user, game_id)
    if game.status != "active":
        raise _not_active()
    _count_time(game)
    if paused:
        game.clock_at = None
    elif game.clock_at is None:
        game.clock_at = clock.now()
    await db.commit()
    return view(game)


async def get_hint(db: AsyncSession, user: User, game_id: Id) -> rest.SoloHint:
    """The next step from the digits on the board. Safe to repeat: it is counted once for
    each position, and the same position gets the same hint."""
    game = await _locked_game(db, user, game_id)
    if game.status != "active":
        raise _not_active()
    if not game.show_mistakes:
        raise ApiError(409, "hints_off", "A game that hides mistakes has no hints.")
    if game.clock_at is None:
        raise ApiError(409, "game_paused", "The game is paused.")
    _count_time(game)
    kind, steps = hint_text.views(find_hint(game.grid, game.puzzle.solution))
    # Pointing out a wrong digit tells nothing that the marked board does not.
    if kind != "wrong_digit" and game.hinted_grid != game.grid:
        game.hints_used += 1
        game.hinted_grid = game.grid
    answer = rest.SoloHint(
        kind=kind, seq=game.seq, grid=game.grid, hints_used=game.hints_used, steps=steps
    )
    await db.commit()
    return answer


def _move_response(
    game: SoloGameRow, move_id: str, seq: int, changes: list[CellState], xp: XpGain | None
) -> rest.SoloMoveResponse:
    return rest.SoloMoveResponse(
        move_id=move_id,
        seq=seq,
        changes=changes,
        mistakes=game.mistakes if game.show_mistakes else None,
        filled_cells=rules.filled_cells(_board(game)),
        status=game.status,
        elapsed_ms=game.elapsed_ms,
        result=_result(game),
        xp=xp,
    )


async def submit_move(
    db: AsyncSession, user: User, game_id: Id, request: rest.SoloMoveRequest
) -> rest.SoloMoveResponse:
    game = await _locked_game(db, user, game_id)
    action = request.action.model_dump()

    # A resend is answered first: also when the game has been paused or has ended since.
    earlier = await db.get(GameMove, (game.id, request.move_id))
    if earlier is not None:
        if earlier.action != action:
            raise ApiError(409, "move_id_reused", "This move id was used for another move.")
        _count_time(game)
        xp = await solo_gain(db, game)
        await db.commit()
        changes = [CellState(**change) for change in earlier.changes]
        return _move_response(game, earlier.move_id, earlier.seq, changes, xp)

    if game.status != "active":
        raise _not_active()
    if game.clock_at is None:
        raise ApiError(409, "game_paused", "The game is paused.")
    solution = game.puzzle.solution
    try:
        move = rules.apply(_board(game), solution, request.action)
    except rules.MoveRefused as refused:
        message = {
            "given_cell": "That cell is part of the puzzle.",
            "cell_filled": "Notes can only be made in an empty cell.",
        }[refused.reason]
        raise ApiError(409, refused.reason, message) from None

    _count_time(game)
    game.grid = move.board.grid
    game.notes = list(move.board.notes)
    game.seq += 1
    game.mistakes += move.mistake
    limit = rest.SOLO_MISTAKE_LIMIT if game.show_mistakes else None
    status = rules.status_of(move.board, solution, game.mistakes, limit)
    changes = [
        CellState(
            cell=cell,
            digit=int(move.board.grid[cell]),
            notes=move.board.notes[cell],
            wrong=game.show_mistakes and rules.is_wrong(move.board, solution, cell),
        )
        for cell in move.changed
    ]
    db.add(
        GameMove(
            game_id=game.id,
            move_id=request.move_id,
            seq=game.seq,
            action=action,
            changes=[change.model_dump() for change in changes],
        )
    )
    await db.execute(
        delete(GameMove).where(GameMove.game_id == game.id, GameMove.seq <= game.seq - MOVES_KEPT)
    )
    if status != "active":
        _end(game, status)
        await hooks.game_over(db, game)
    xp = await solo_gain(db, game)
    await db.commit()
    return _move_response(game, request.move_id, game.seq, changes, xp)
