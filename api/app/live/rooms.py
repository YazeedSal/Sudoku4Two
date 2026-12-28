"""The rules of a live game. Everything here runs on a Table: one game, its row locked.

Nothing is sent from here directly: messages are collected in the table's outbox and
delivered after the commit, while the caller still holds the game's lock, so that every
client gets them in the order of the changes.
"""

import secrets
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import live as messages
from app.contract.common import (
    BoardState,
    CellState,
    ClearCell,
    ContractModel,
    ErrorCode,
    MoveRejectReason,
    PlayerResult,
    SetDigit,
)
from app.game import board as rules
from app.game import clock
from app.identity.models import User
from app.live import hooks
from app.live.hub import Connection, Hub
from app.live.models import ENDED_STATUSES, OPEN_STATUSES, LiveGame, LiveMove, LiveSeat
from app.puzzles.models import ROOM_POOL, Puzzle
from app.tournaments.reserved import not_reserved
from app.xp.live import live_gain

COUNTDOWN = timedelta(seconds=4)
PENALTY = timedelta(seconds=10)
RACE_AWAY_LIMIT = timedelta(minutes=2)
COOP_EMPTY_LIMIT = timedelta(hours=24)
WAITING_EMPTY_LIMIT = timedelta(hours=1)
# Quick matches: strangers must show up. Each has this long from the pairing to connect, and
# to press ready. A countdown that stops gives a little more, but never past the cap.
CONNECT_LIMIT = timedelta(seconds=15)
READY_LIMIT = timedelta(seconds=30)
READY_EXTENSION = timedelta(seconds=10)
READY_CAP = timedelta(seconds=60)
# After a restart nobody is disconnected for longer than the server was able to listen.
RESTART_GRACE = timedelta(seconds=30)
MOVES_KEPT = 256
# Older moves are deleted once in so many moves.
PRUNE_EVERY = 16
PUZZLES_REMEMBERED = 1000
JOIN_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
DELETED_NAME = "Deleted player"

# WebSocket close codes used from here.
LEFT = 1000
SESSION_ENDED = 4401
ROOM_FULL = 4403
NOT_FOUND = 4404
REPLACED = 4409
MATCH_CLOSED = 4410


def player_id(seat: int) -> str:
    return f"p{seat}"


def error(code: ErrorCode, message: str) -> messages.ErrorMessage:
    return messages.ErrorMessage(code=code, message=message)


@dataclass
class Table:
    db: AsyncSession
    hub: Hub
    game: LiveGame
    seats: dict[int, LiveSeat]
    names: dict[int, str]
    now: datetime
    recovered_at: datetime | None
    """When this process started serving, if it has."""
    outbox: list[tuple[Connection, ContractModel]] = field(default_factory=list)
    closing: list[tuple[Connection, int]] = field(default_factory=list)
    """Connections to close, with their code, after the outbox is delivered."""
    countdown_started: bool = False
    deleted: bool = False

    def send(self, seat: int, message: ContractModel) -> None:
        """To whoever holds the seat now: somebody who joins later does not get it."""
        connection = self.hub.seat(self.game.id, seat)
        if connection is not None:
            self.outbox.append((connection, message))

    def close(self, seat: int, code: int) -> None:
        connection = self.hub.seat(self.game.id, seat)
        if connection is not None:
            self.closing.append((connection, code))

    def broadcast(self, message: ContractModel, but: int | None = None) -> None:
        for seat in sorted(self.seats):
            if seat != but:
                self.send(seat, message)

    def other(self, seat: int) -> LiveSeat | None:
        return next((s for n, s in self.seats.items() if n != seat), None)

    def seat_of(self, user_id: uuid.UUID) -> LiveSeat | None:
        return next((s for s in self.seats.values() if s.user_id == user_id), None)

    def flush_outbox(self) -> None:
        for connection, message in self.outbox:
            connection.send(message)
        for connection, code in self.closing:
            connection.close(code)


async def load(
    db: AsyncSession, hub: Hub, game_id: uuid.UUID, recovered_at: datetime | None
) -> Table | None:
    game = await db.scalar(select(LiveGame).where(LiveGame.id == game_id).with_for_update())
    if game is None:
        return None
    rows = await db.execute(
        select(LiveSeat, User.display_name)
        .outerjoin(User, User.id == LiveSeat.user_id)
        .where(LiveSeat.game_id == game_id)
        .order_by(LiveSeat.seat)
    )
    seats, names = {}, {}
    for seat, name in rows:
        seats[seat.seat] = seat
        names[seat.seat] = name or DELETED_NAME
    return Table(db, hub, game, seats, names, clock.now(), recovered_at)


# --- What a client is told -------------------------------------------------


def player_info(table: Table, seat: LiveSeat) -> messages.PlayerInfo:
    return messages.PlayerInfo(
        player_id=player_id(seat.seat),
        display_name=table.names[seat.seat],
        connected=seat.connection_id is not None,
        ready=seat.ready,
    )


def players(table: Table) -> list[messages.PlayerInfo]:
    return [player_info(table, table.seats[n]) for n in sorted(table.seats)]


def joined(table: Table, seat: LiveSeat) -> messages.Joined:
    game = table.game
    return messages.Joined(
        game_id=str(game.id),
        join_code=game.join_code,
        mode=game.mode,
        difficulty=game.difficulty,
        you=player_id(seat.seat),
        players=players(table),
        quick=game.ready_by is not None,
    )


def _holder(table: Table, seat: LiveSeat) -> LiveGame | LiveSeat:
    """Whose columns hold the board this seat sees."""
    return table.game if table.game.mode == "coop" else seat


def _board(puzzle: "_Grids", holder: LiveGame | LiveSeat) -> rules.Board:
    return rules.Board(puzzle.clues, holder.grid, tuple(holder.notes))


@dataclass(frozen=True, slots=True)
class _Grids:
    clues: str
    solution: str


_puzzles: OrderedDict[uuid.UUID, _Grids] = OrderedDict()
"""The puzzles played lately. A puzzle never changes, and every move needs its game's."""


async def _puzzle(table: Table) -> _Grids:
    puzzle_id = table.game.puzzle_id
    known = _puzzles.get(puzzle_id)
    if known is None:
        stored = await table.db.get_one(Puzzle, puzzle_id)
        known = _puzzles[puzzle_id] = _Grids(stored.clues, stored.solution)
        if len(_puzzles) > PUZZLES_REMEMBERED:
            _puzzles.popitem(last=False)
    else:
        _puzzles.move_to_end(puzzle_id)
    return known


async def _filled(table: Table, seat: LiveSeat) -> int:
    holder = _holder(table, seat)
    if holder.grid is None:
        return 0
    return rules.filled_cells(_board(await _puzzle(table), holder))


async def _progress(table: Table, seat: LiveSeat) -> dict:
    return {
        "player_id": player_id(seat.seat),
        "filled_cells": await _filled(table, seat),
        "mistakes": seat.mistakes,
    }


async def results(table: Table) -> list[PlayerResult]:
    found = []
    for n in sorted(table.seats):
        seat = table.seats[n]
        found.append(
            PlayerResult(
                player_id=player_id(n),
                outcome=seat.outcome,
                filled_cells=await _filled(table, seat),
                mistakes=_holder(table, seat).mistakes,
                duration_ms=seat.duration_ms,
            )
        )
    return found


def _locked_until(table: Table, seat: LiveSeat) -> datetime | None:
    until = seat.locked_until
    if table.game.status != "active" or until is None or until <= table.now:
        return None
    return until


def _milliseconds(duration: timedelta) -> int:
    return max(duration // timedelta(milliseconds=1), 0)


async def state(table: Table, seat: LiveSeat) -> messages.State:
    game = table.game
    holder = _holder(table, seat)
    ended = game.status in ENDED_STATUSES
    board = entered_by = None
    if (game.status == "active" or ended) and holder.grid is not None:
        puzzle = await _puzzle(table)
        current = _board(puzzle, holder)
        board = BoardState(
            puzzle=current.puzzle,
            grid=current.grid,
            notes=list(current.notes),
            wrong_cells=rules.wrong_cells(current, puzzle.solution),
        )
        if game.mode == "coop":
            entered_by = [player_id(n) if n else None for n in game.entered_by]
    other = table.other(seat.seat)
    elapsed = 0
    if game.status == "active":
        elapsed = _milliseconds(table.now - game.starts_at)
    elif ended:
        elapsed = _milliseconds(game.ended_at - game.starts_at)
    return messages.State(
        seq=holder.seq,
        status=game.status,
        players=players(table),
        board=board,
        mistakes=holder.mistakes,
        opponents=[messages.Progress(**await _progress(table, other))]
        if game.mode == "race" and other is not None
        else [],
        starts_at=game.starts_at,
        server_time=table.now,
        elapsed_ms=elapsed,
        results=await results(table) if ended else None,
        xp=await live_gain(table.db, game, seat) if ended else None,
        locked_until=_locked_until(table, seat),
        entered_by=entered_by,
        ready_by=game.ready_by if game.status in ("waiting", "countdown") else None,
    )


# --- Changes of state ------------------------------------------------------


def _update_empty(table: Table) -> None:
    if any(seat.connection_id is not None for seat in table.seats.values()):
        table.game.empty_since = None
    elif table.game.empty_since is None:
        table.game.empty_since = table.now


def mark_disconnected(table: Table, seat: LiveSeat) -> None:
    seat.connection_id = None
    seat.disconnected_at = table.now
    _update_empty(table)
    table.broadcast(messages.PlayerLeft(player_id=player_id(seat.seat)), but=seat.seat)
    # Somebody who is not there is not ready.
    if table.game.status == "waiting" and seat.ready:
        seat.ready = False
        table.broadcast(
            messages.PlayerReady(player_id=player_id(seat.seat), ready=False), but=seat.seat
        )


def cancel_countdown(table: Table, cause: LiveSeat) -> None:
    game = table.game
    game.status = "waiting"
    game.starts_at = None
    game.puzzle_id = None
    cause.ready = False
    table.broadcast(
        messages.PlayerReady(player_id=player_id(cause.seat), ready=False), but=cause.seat
    )
    if game.ready_by is not None:
        extended = max(game.ready_by, table.now + READY_EXTENSION)
        game.ready_by = min(extended, game.created_at + READY_CAP)
    table.broadcast(messages.CountdownCancelled(ready_by=game.ready_by))


async def _activate(table: Table) -> None:
    game = table.game
    puzzle = await _puzzle(table)
    game.status = "active"
    fresh = rules.new_board(puzzle.clues)
    if game.mode == "coop":
        game.grid, game.notes = fresh.grid, list(fresh.notes)
        game.entered_by = [0] * 81
    for seat in table.seats.values():
        if game.mode == "race":
            seat.grid, seat.notes = fresh.grid, list(fresh.notes)
        if seat.connection_id is None:
            # Being away counts from the start at the earliest.
            seat.disconnected_at = max(seat.disconnected_at or game.starts_at, game.starts_at)
    for n, seat in sorted(table.seats.items()):
        table.send(n, await state(table, seat))


async def _end(table: Table, status: str, outcomes: dict[int, str]) -> None:
    game = table.game
    game.status = status
    game.ended_at = table.now
    for n, seat in table.seats.items():
        seat.outcome = outcomes[n]
        seat.locked_until = None
        seat.ended_at = table.now
    await hooks.live_game_over(table.db, game, [table.seats[n] for n in sorted(table.seats)])
    final = await results(table)
    for n, seat in sorted(table.seats.items()):
        xp = await live_gain(table.db, game, seat)
        table.send(n, messages.Finished(status=status, results=final, xp=xp))


async def _abandon(table: Table) -> None:
    await _end(
        table,
        "abandoned",
        {n: "gave_up" if seat.departed else "abandoned" for n, seat in table.seats.items()},
    )


async def _forfeit(table: Table, loser: LiveSeat, outcome: str) -> None:
    """A race lost without completing the grid: the other one wins."""
    await _end(table, "finished", {n: outcome if n == loser.seat else "won" for n in table.seats})


async def _remove_seat(table: Table, seat: LiveSeat) -> None:
    """Before the start only: the seat is free again. A quick match ends instead."""
    if table.game.ready_by is not None:
        await dissolve(table, {seat.seat})
        return
    if table.game.status == "countdown":
        cancel_countdown(table, seat)
    table.broadcast(messages.PlayerQuit(player_id=player_id(seat.seat)), but=seat.seat)
    del table.seats[seat.seat]
    if seat.user_id is not None:
        await hooks.left_room(table.db, table.game, seat.user_id)
    await table.db.delete(seat)
    await table.db.flush()
    if table.seats:
        _update_empty(table)
    else:
        await _delete_game(table)


async def _delete_game(table: Table) -> None:
    for seat in table.seats.values():
        await table.db.delete(seat)
    await table.db.flush()
    await table.db.delete(table.game)
    table.deleted = True


async def dissolve(table: Table, missing: set[int]) -> None:
    """Ends a quick match that has not started. `missing`: the seats that were not there."""
    leaving = [connection for connection, _ in table.closing]
    for n in sorted(table.seats):
        connection = table.hub.seat(table.game.id, n)
        if connection is None or connection in leaving:
            continue
        reason = "you_missing" if n in missing else "partner_missing"
        table.outbox.append((connection, messages.MatchClosed(reason=reason)))
        table.closing.append((connection, MATCH_CLOSED))
    await _delete_game(table)


def _missing(table: Table) -> set[int]:
    """The seats of a waiting quick match whose time to show up is over."""
    ready_by = table.game.ready_by
    if _expired(table, ready_by, timedelta(0)):
        return {n for n, s in table.seats.items() if not s.ready or s.connection_id is None}
    if _expired(table, ready_by - READY_LIMIT, CONNECT_LIMIT):
        return {n for n, s in table.seats.items() if not s.has_connected}
    return set()


def _expired(table: Table, since: datetime | None, limit: timedelta) -> bool:
    if since is None:
        return False
    deadline = since + limit
    if table.recovered_at is not None:
        deadline = max(deadline, table.recovered_at + RESTART_GRACE)
    return table.now >= deadline


async def advance(table: Table) -> None:
    """Applies everything that is due by now. Runs before anything else is done with a game."""
    game = table.game
    # Connections this process does not have any more (it restarted, or a clean-up failed).
    for seat in list(table.seats.values()):
        if seat.connection_id is not None and not table.hub.has(seat.connection_id):
            mark_disconnected(table, seat)
    if game.status not in OPEN_STATUSES:
        return

    # Deleted accounts.
    deleted = [s for s in table.seats.values() if s.user_id is None and not s.departed]
    if deleted and game.status in ("waiting", "countdown"):
        for seat in deleted:
            table.close(seat.seat, SESSION_ENDED)
            await _remove_seat(table, seat)
            if table.deleted:
                return
    elif deleted:
        for seat in deleted:
            seat.departed = True
            seat.connection_id = None
            _update_empty(table)
            table.close(seat.seat, SESSION_ENDED)
            table.broadcast(messages.PlayerQuit(player_id=player_id(seat.seat)), but=seat.seat)
        if all(seat.departed for seat in table.seats.values()):
            await _end(table, "abandoned", {n: "abandoned" for n in table.seats})
        elif game.mode == "race":
            await _forfeit(table, deleted[0], "abandoned")

    if game.status == "countdown" and table.now >= game.starts_at:
        await _activate(table)

    if game.status == "waiting" and game.ready_by is not None:
        missing = _missing(table)
        if missing:
            await dissolve(table, missing)
    elif game.status == "waiting":
        if _expired(table, game.empty_since, WAITING_EMPTY_LIMIT):
            await _delete_game(table)
    elif game.status == "active" and game.mode == "coop":
        if _expired(table, game.empty_since, COOP_EMPTY_LIMIT):
            await _abandon(table)
    elif game.status == "active":
        gone = [
            s
            for s in table.seats.values()
            if s.connection_id is None and _expired(table, s.disconnected_at, RACE_AWAY_LIMIT)
        ]
        if gone:
            winner = table.other(gone[0].seat)
            if len(gone) == 2:
                await _abandon(table)
            elif winner.connection_id is not None:
                await _forfeit(table, gone[0], "abandoned")
            # Else the winner is away for a moment too: they win by coming back in time.


# --- What a player does ----------------------------------------------------


@dataclass(frozen=True)
class Refused:
    code: ErrorCode
    message: str
    close: int


async def join(table: Table, connection: Connection) -> Refused | None:
    game = table.game
    seat = table.seat_of(connection.user_id)
    if seat is None:
        if game.ready_by is not None:
            return Refused("not_found", "There is no such game.", NOT_FOUND)
        if len(table.seats) >= 2:
            return Refused("room_full", "This room already has two players.", ROOM_FULL)
        if game.status != "waiting":
            return Refused("not_found", "There is no such game.", NOT_FOUND)
        number = 1 if 1 not in table.seats else 2
        seat = LiveSeat(
            game_id=game.id,
            seat=number,
            user_id=connection.user_id,
            seq=0,
            mistakes=0,
            has_connected=False,
            ready=False,
            departed=False,
            wants_rematch=False,
        )
        name = await table.db.scalar(select(User.display_name).where(User.id == connection.user_id))
        if name is None:
            return Refused("unauthorized", "You are not signed in.", SESSION_ENDED)
        table.db.add(seat)
        await table.db.flush()
        table.seats[number] = seat
        table.names[number] = name
        if len(table.seats) == 2:
            await hooks.room_filled(table.db, game)

    n = seat.seat
    first = not seat.has_connected
    was_away = seat.connection_id is None
    returned = seat.departed
    seat.connection_id = connection.id
    seat.disconnected_at = None
    seat.has_connected = True
    seat.departed = False
    connection.mode = game.mode
    old = table.hub.attach(connection, game.id, n)
    if old is not None:
        old.close(REPLACED)
    _update_empty(table)

    table.send(n, joined(table, seat))
    table.send(n, await state(table, seat))
    if first:
        table.broadcast(messages.PlayerJoined(player=player_info(table, seat)), but=n)
    elif was_away or returned:
        table.broadcast(messages.PlayerReconnected(player_id=player_id(n)), but=n)
    if game.status in ENDED_STATUSES:
        other = table.other(n)
        if game.rematch_id is not None:
            code = await table.db.scalar(
                select(LiveGame.join_code).where(LiveGame.id == game.rematch_id)
            )
            table.send(n, messages.RematchReady(game_id=str(game.rematch_id), join_code=code))
        elif other is not None and other.wants_rematch:
            table.send(n, messages.RematchRequested(player_id=player_id(other.seat)))
    return None


async def disconnect(table: Table, seat: LiveSeat, server_restarting: bool) -> None:
    mark_disconnected(table, seat)
    # A restart is no player's doing: the countdown goes on.
    if table.game.status == "countdown" and not server_restarting:
        cancel_countdown(table, seat)


async def ready(table: Table, seat: LiveSeat, value: bool) -> None:
    game = table.game
    if game.status not in ("waiting", "countdown"):
        table.send(seat.seat, error("game_not_active", "This game has already started."))
        return
    if seat.ready != value:
        if game.status == "countdown":
            cancel_countdown(table, seat)
            return
        seat.ready = value
        table.broadcast(
            messages.PlayerReady(player_id=player_id(seat.seat), ready=value), but=seat.seat
        )
    if game.status != "waiting" or len(table.seats) < 2:
        return
    if not all(s.ready and s.connection_id is not None for s in table.seats.values()):
        return
    puzzle_id = await choose_puzzle(
        table.db, game.difficulty, [s.user_id for s in table.seats.values()]
    )
    if puzzle_id is None:
        for n, s in table.seats.items():
            s.ready = False
            table.send(n, error("service_unavailable", "There are no puzzles for rooms."))
        return
    game.status = "countdown"
    game.puzzle_id = puzzle_id
    game.starts_at = table.now + COUNTDOWN
    table.countdown_started = True
    table.broadcast(messages.Countdown(starts_at=game.starts_at, server_time=table.now))


async def choose_puzzle(
    db: AsyncSession, difficulty: str, user_ids: list[uuid.UUID]
) -> uuid.UUID | None:
    """One neither player has had, else the one had longest ago. None if the bank is empty."""
    had = (
        select(LiveGame.puzzle_id, func.max(LiveGame.starts_at).label("last"))
        .join(LiveSeat, LiveSeat.game_id == LiveGame.id)
        .where(LiveSeat.user_id.in_(user_ids), LiveGame.puzzle_id.is_not(None))
        .group_by(LiveGame.puzzle_id)
        .subquery()
    )
    return await db.scalar(
        select(Puzzle.id)
        .outerjoin(had, had.c.puzzle_id == Puzzle.id)
        .where(Puzzle.pool == ROOM_POOL, Puzzle.difficulty == difficulty, not_reserved())
        .order_by(had.c.last.asc().nulls_first(), func.random())
        .limit(1)
    )


def _reject(table: Table, seat: LiveSeat, move_id: str, reason: MoveRejectReason) -> None:
    table.send(seat.seat, messages.MoveRejected(move_id=move_id, reason=reason))


async def move(table: Table, seat: LiveSeat, request: messages.Move) -> None:
    game = table.game
    n = seat.seat
    action = request.action.model_dump()
    # A resend is answered first: also during a penalty and after the end.
    earlier = await table.db.get(LiveMove, (game.id, n, request.move_id))
    if earlier is not None:
        if earlier.action != action:
            _reject(table, seat, request.move_id, "move_id_reused")
            return
        table.send(
            n,
            messages.MoveAccepted(
                seq=earlier.seq,
                move_id=earlier.move_id,
                player_id=player_id(n),
                changes=[CellState(**change) for change in earlier.changes],
                mistakes=earlier.mistakes,
                filled_cells=earlier.filled_cells,
                locked_until=_locked_until(table, seat),
            ),
        )
        return
    if game.status != "active" or seat.departed:
        _reject(table, seat, request.move_id, "game_not_active")
        return
    if _locked_until(table, seat) is not None:
        _reject(table, seat, request.move_id, "penalty")
        return

    race = game.mode == "race"
    holder = _holder(table, seat)
    puzzle = await _puzzle(table)
    solution = puzzle.solution
    before = _board(puzzle, holder)
    try:
        done = rules.apply(before, solution, request.action)
    except rules.MoveRefused as refused:
        _reject(table, seat, request.move_id, refused.reason)
        return

    holder.grid = done.board.grid
    holder.notes = list(done.board.notes)
    holder.seq += 1
    holder.mistakes += done.mistake
    if race and done.mistake:
        seat.locked_until = table.now + PENALTY
    if not race and done.changed:
        if isinstance(request.action, SetDigit | ClearCell):
            authors = list(game.entered_by)
            authors[request.action.cell] = n if isinstance(request.action, SetDigit) else 0
            game.entered_by = authors
    changes = [
        CellState(
            cell=cell,
            digit=int(done.board.grid[cell]),
            notes=done.board.notes[cell],
            wrong=rules.is_wrong(done.board, solution, cell),
        )
        for cell in done.changed
    ]
    filled = rules.filled_cells(done.board)
    board_number = n if race else 0
    table.db.add(
        LiveMove(
            game_id=game.id,
            seat=n,
            move_id=request.move_id,
            board=board_number,
            seq=holder.seq,
            action=action,
            changes=[change.model_dump() for change in changes],
            mistakes=holder.mistakes,
            filled_cells=filled,
        )
    )
    if holder.seq % PRUNE_EVERY == 0:
        await table.db.execute(
            delete(LiveMove).where(
                LiveMove.game_id == game.id,
                LiveMove.board == board_number,
                LiveMove.seq <= holder.seq - MOVES_KEPT,
            )
        )
    accepted = messages.MoveAccepted(
        seq=holder.seq,
        move_id=request.move_id,
        player_id=player_id(n),
        changes=changes,
        mistakes=holder.mistakes,
        filled_cells=filled,
        locked_until=_locked_until(table, seat),
    )
    if race:
        table.send(n, accepted)
        # Only when the counts change, so that nothing else can be told from it.
        if done.mistake or filled != rules.filled_cells(before):
            progress = messages.OpponentProgress(**await _progress(table, seat))
            table.broadcast(progress, but=n)
    else:
        table.broadcast(accepted)

    if done.board.grid == solution:
        duration = _milliseconds(table.now - game.starts_at)
        if race:
            seat.duration_ms = duration
            await _end(table, "finished", {k: "won" if k == n else "lost" for k in table.seats})
        else:
            for s in table.seats.values():
                s.duration_ms = None if s.departed else duration
            await _end(
                table,
                "finished",
                {k: "gave_up" if s.departed else "solved" for k, s in table.seats.items()},
            )


async def _quit_active(table: Table, seat: LiveSeat) -> None:
    table.broadcast(messages.PlayerQuit(player_id=player_id(seat.seat)), but=seat.seat)
    seat.departed = True
    if table.game.mode == "race":
        await _forfeit(table, seat, "gave_up")
    elif all(s.departed for s in table.seats.values()):
        await _abandon(table)


async def give_up(table: Table, seat: LiveSeat) -> None:
    """Co-op: the same as leaving. The partner may go on alone."""
    if table.game.status != "active" or seat.departed:
        table.send(seat.seat, error("game_not_active", "There is nothing to give up."))
    elif table.game.mode == "race":
        await _forfeit(table, seat, "gave_up")
    else:
        await leave(table, seat)


async def leave(table: Table, seat: LiveSeat) -> None:
    n = seat.seat
    table.close(n, LEFT)
    if table.game.status in ("waiting", "countdown"):
        await _remove_seat(table, seat)
        return
    seat.connection_id = None
    seat.disconnected_at = table.now
    _update_empty(table)
    if table.game.status == "active":
        await _quit_active(table, seat)
    else:
        seat.departed = True
        seat.wants_rematch = False
        table.broadcast(messages.PlayerQuit(player_id=player_id(n)), but=n)


async def rematch(table: Table, seat: LiveSeat) -> None:
    game = table.game
    n = seat.seat
    if game.status not in ENDED_STATUSES:
        table.send(n, error("game_not_active", "This game is not over yet."))
        return
    if game.rematch_id is not None:
        code = await table.db.scalar(
            select(LiveGame.join_code).where(LiveGame.id == game.rematch_id)
        )
        table.send(n, messages.RematchReady(game_id=str(game.rematch_id), join_code=code))
        return
    other = table.other(n)
    if other is None or other.user_id is None or other.departed:
        table.send(n, error("game_not_active", "The other player has left."))
        return
    asked = seat.wants_rematch
    seat.wants_rematch = True
    if not other.wants_rematch:
        if not asked:
            table.send(other.seat, messages.RematchRequested(player_id=player_id(n)))
        return
    user_ids = {k: s.user_id for k, s in table.seats.items()}
    if await choose_puzzle(table.db, game.difficulty, list(user_ids.values())) is None:
        table.broadcast(error("service_unavailable", "There are no puzzles for rooms."))
        return
    quick = game.ready_by is not None
    new = await new_room(table.db, game.mode, game.difficulty, user_ids, table.now, quick)
    game.rematch_id = new.id
    table.broadcast(messages.RematchReady(game_id=str(new.id), join_code=new.join_code))


def new_join_code() -> str:
    return "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(6))


async def new_room(
    db: AsyncSession,
    mode: str,
    difficulty: str,
    users: dict[int, uuid.UUID],
    now: datetime,
    quick: bool = False,
) -> LiveGame:
    """A waiting room with these users seated. The caller commits."""
    for attempt in range(5):
        game = LiveGame(
            mode=mode,
            difficulty=difficulty,
            join_code=new_join_code(),
            status="waiting",
            empty_since=now,
            seq=0,
            mistakes=0,
            created_at=now,
            ready_by=now + READY_LIMIT if quick else None,
        )
        try:
            async with db.begin_nested():
                db.add(game)
                await db.flush()
            break
        except IntegrityError:
            # The code is in use by another open room.
            if attempt == 4:
                raise
    for number, user_id in users.items():
        db.add(
            LiveSeat(
                game_id=game.id,
                seat=number,
                user_id=user_id,
                disconnected_at=now,
                seq=0,
                mistakes=0,
                has_connected=False,
                ready=False,
                departed=False,
                wants_rematch=False,
            )
        )
    await db.flush()
    return game
