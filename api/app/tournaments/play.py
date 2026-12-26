"""Playing: the current puzzle, moves and skips. Every change is made with the entry locked."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import tournaments as contract
from app.contract.common import BoardState, CellState, Id, SetDigit
from app.errors import ApiError
from app.game import board as rules_of_moves
from app.game import clock
from app.identity.models import User
from app.puzzles.models import Puzzle
from app.tournaments import rules, service
from app.tournaments.models import (
    TournamentEntry,
    TournamentMove,
    TournamentPuzzle,
    TournamentRow,
    TournamentSolve,
)

REVIEW_NOTICES = {
    "pending": (
        "Your result is being checked, as happens now and then with very quick ones. "
        "It will appear in the ranking once that is done."
    ),
    "rejected": "After a check, your result was not counted in this tournament.",
}


def _ms(duration: timedelta) -> int:
    return max(duration // timedelta(milliseconds=1), 0)


def review_notice(entry: TournamentEntry | None) -> str | None:
    return None if entry is None else REVIEW_NOTICES.get(entry.review)


async def _puzzle_at(db: AsyncSession, tournament: TournamentRow, position: int) -> Puzzle | None:
    return await db.scalar(
        select(Puzzle)
        .join(TournamentPuzzle, TournamentPuzzle.puzzle_id == Puzzle.id)
        .where(
            TournamentPuzzle.tournament_id == tournament.id, TournamentPuzzle.position == position
        )
    )


def _board(puzzle: Puzzle, entry: TournamentEntry) -> rules_of_moves.Board:
    return rules_of_moves.Board(puzzle.clues, entry.grid, tuple(entry.notes))


async def _view(
    db: AsyncSession, tournament: TournamentRow, entry: TournamentEntry, now: datetime
) -> contract.TournamentPlay:
    """What the player sees. Sends the current puzzle, and remembers when it first did."""
    status = service.status_of(tournament, now)
    current = None
    all_solved = False
    if status == "running":
        puzzle = await _puzzle_at(db, tournament, entry.position)
        all_solved = puzzle is None
        if puzzle is not None:
            if entry.puzzle_started_at is None:
                fresh = rules_of_moves.new_board(puzzle.clues)
                entry.puzzle_started_at = now
                entry.grid, entry.notes = fresh.grid, list(fresh.notes)
            board = _board(puzzle, entry)
            current = contract.TournamentPuzzle(
                number=entry.position + 1,
                difficulty=puzzle.difficulty,
                seq=entry.seq,
                mistakes=entry.mistakes,
                board=BoardState(
                    puzzle=board.puzzle,
                    grid=board.grid,
                    notes=list(board.notes),
                    wrong_cells=rules_of_moves.wrong_cells(board, puzzle.solution),
                ),
            )
    locked = entry.locked_until
    skip_at = entry.skip_at
    return contract.TournamentPlay(
        tournament_id=str(tournament.id),
        status=status,
        starts_at=tournament.starts_at,
        ends_at=tournament.ends_at,
        server_time=now,
        solved_count=entry.solved_count,
        puzzle=current,
        all_solved=all_solved,
        locked_until=locked if status == "running" and locked and locked > now else None,
        skip_available_at=skip_at if skip_at and skip_at > now else None,
        review_notice=review_notice(entry),
    )


async def _seated(
    db: AsyncSession, user: User, tournament_id: Id, *, lock: str | None
) -> tuple[TournamentRow, TournamentEntry]:
    tournament = await service.load(db, tournament_id, lock=lock)
    entry = await service.entry_of(db, tournament, user, lock=True)
    if entry is None:
        await service.require_visible(db, tournament, user)
        raise ApiError(403, "forbidden", "Join the tournament first.")
    return tournament, entry


async def get_play(db: AsyncSession, user: User, tournament_id: Id) -> contract.TournamentPlay:
    now = clock.now()
    tournament = await service.load(db, tournament_id)
    entry = await service.entry_of(db, tournament, user, lock=True)
    if entry is None:
        # Somebody who has not joined has nothing to play.
        raise service.not_found()
    result = await _view(db, tournament, entry, now)
    await db.commit()
    return result


def _require_running(tournament: TournamentRow, now: datetime) -> None:
    if tournament.finalized_at is not None or service.status_of(tournament, now) != "running":
        raise ApiError(409, "tournament_not_running", "The tournament is not running.")


def _require_unlocked(entry: TournamentEntry, now: datetime) -> None:
    if entry.locked_until is not None and entry.locked_until > now:
        raise ApiError(409, "penalty", "Wrong digit. Wait a few seconds.")


def _wrong_puzzle() -> ApiError:
    return ApiError(409, "wrong_puzzle", "That is not the puzzle you are at.")


def _advance(
    db: AsyncSession,
    entry: TournamentEntry,
    puzzle_id: uuid.UUID,
    started_at: datetime,
    now: datetime,
    *,
    skipped: bool,
) -> None:
    db.add(
        TournamentSolve(
            entry_id=entry.id,
            position=entry.position,
            puzzle_id=puzzle_id,
            skipped=skipped,
            started_at=started_at,
            ended_at=now,
            duration_ms=_ms(now - started_at),
            mistakes=entry.mistakes,
            gaps_ms=[
                max(b - a, 0) for a, b in zip(entry.entry_ms, entry.entry_ms[1:], strict=False)
            ],
        )
    )
    entry.position += 1
    entry.puzzle_started_at = entry.grid = entry.notes = None
    entry.seq = entry.mistakes = 0
    entry.entry_ms = []


async def _check_fairness(db: AsyncSession, entry: TournamentEntry) -> None:
    """Public tournaments only. An approved player is not flagged again."""
    if entry.review not in (None, "pending"):
        return
    await db.flush()
    rows = (
        await db.execute(
            select(Puzzle.difficulty, TournamentSolve.duration_ms, TournamentSolve.gaps_ms)
            .join(Puzzle, Puzzle.id == TournamentSolve.puzzle_id)
            .where(TournamentSolve.entry_id == entry.id, TournamentSolve.skipped.is_(False))
            .order_by(TournamentSolve.position)
        )
    ).all()
    found = rules.too_fast([(row.difficulty, row.duration_ms) for row in rows])
    found += rules.too_regular([gap for row in rows for gap in row.gaps_ms])
    if found:
        # Once flagged it stays so until a person has looked, with what was seen first kept.
        kept = entry.flags or []
        new = [f for f in found if f["reason"] not in {old["reason"] for old in kept}]
        entry.flags = kept + new
        entry.review = "pending"


async def submit_move(
    db: AsyncSession, user: User, tournament_id: Id, request: contract.TournamentMoveRequest
) -> contract.TournamentMoveResponse:
    # When it arrived: waiting for the lock does not make a move late.
    now = clock.now()
    tournament, entry = await _seated(db, user, tournament_id, lock="share")
    position = request.puzzle_number - 1
    action = request.action.model_dump()

    # A resend is answered first: also during a penalty and after the end.
    earlier = await db.get(TournamentMove, (entry.id, request.move_id))
    if earlier is not None:
        if earlier.action != action or earlier.position != position:
            raise ApiError(409, "move_id_reused", "This move id was used for another move.")
        response = contract.TournamentMoveResponse(
            move_id=earlier.move_id,
            puzzle_number=earlier.position + 1,
            seq=earlier.seq,
            changes=[CellState(**change) for change in earlier.changes],
            solved=earlier.solved,
            play=await _view(db, tournament, entry, now),
        )
        await db.commit()
        return response

    _require_running(tournament, now)
    if position != entry.position or entry.puzzle_started_at is None:
        raise _wrong_puzzle()
    _require_unlocked(entry, now)
    puzzle = await _puzzle_at(db, tournament, position)
    solution = puzzle.solution
    try:
        done = rules_of_moves.apply(_board(puzzle, entry), solution, request.action)
    except rules_of_moves.MoveRefused as refused:
        message = {
            "given_cell": "That cell is part of the puzzle.",
            "cell_filled": "Notes can only be made in an empty cell.",
        }[refused.reason]
        raise ApiError(409, refused.reason, message) from None

    entry.grid = done.board.grid
    entry.notes = list(done.board.notes)
    entry.seq += 1
    entry.moves += 1
    entry.mistakes += done.mistake
    if done.mistake:
        entry.locked_until = now + rules.PENALTY
    if (
        isinstance(request.action, SetDigit)
        and done.changed
        and len(entry.entry_ms) < rules.TIMED_ENTRIES_MAX
    ):
        entry.entry_ms = [*entry.entry_ms, _ms(now - entry.puzzle_started_at)]
    changes = [
        CellState(
            cell=cell,
            digit=int(done.board.grid[cell]),
            notes=done.board.notes[cell],
            wrong=rules_of_moves.is_wrong(done.board, solution, cell),
        )
        for cell in done.changed
    ]
    seq = entry.seq
    solved = done.board.grid == solution
    db.add(
        TournamentMove(
            entry_id=entry.id,
            move_id=request.move_id,
            number=entry.moves,
            position=position,
            seq=seq,
            action=action,
            changes=[change.model_dump() for change in changes],
            solved=solved,
        )
    )
    await db.execute(
        delete(TournamentMove).where(
            TournamentMove.entry_id == entry.id,
            TournamentMove.number <= entry.moves - rules.MOVES_KEPT,
        )
    )
    if solved:
        entry.solved_count += 1
        entry.last_solve_ms = _ms(now - tournament.starts_at)
        _advance(db, entry, puzzle.id, entry.puzzle_started_at, now, skipped=False)
        if tournament.kind == "public":
            await _check_fairness(db, entry)
    play = await _view(db, tournament, entry, now)
    await db.commit()
    return contract.TournamentMoveResponse(
        move_id=request.move_id,
        puzzle_number=request.puzzle_number,
        seq=seq,
        changes=changes,
        solved=solved,
        play=play,
    )


async def skip(
    db: AsyncSession, user: User, tournament_id: Id, number: int
) -> contract.TournamentPlay:
    now = clock.now()
    tournament, entry = await _seated(db, user, tournament_id, lock="share")
    position = number - 1
    if position < entry.position:
        earlier = await db.get(TournamentSolve, (entry.id, position))
        if earlier is None or not earlier.skipped:
            raise _wrong_puzzle()
    else:
        _require_running(tournament, now)
        if position != entry.position or entry.puzzle_started_at is None:
            raise _wrong_puzzle()
        _require_unlocked(entry, now)
        if entry.skip_at is not None and entry.skip_at > now:
            raise ApiError(409, "skip_not_ready", "You cannot skip another puzzle yet.")
        puzzle = await _puzzle_at(db, tournament, position)
        entry.skip_at = now + rules.SKIP_EVERY
        _advance(db, entry, puzzle.id, entry.puzzle_started_at, now, skipped=True)
    play = await _view(db, tournament, entry, now)
    await db.commit()
    return play
