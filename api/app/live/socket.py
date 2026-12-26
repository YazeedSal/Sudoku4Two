"""The WebSocket of the contract: what arrives, and the limits on it."""

import asyncio
import contextlib
import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket
from pydantic import ValidationError
from sqlalchemy import select

from app.contract import live as messages
from app.db import SessionLocal
from app.game import clock
from app.identity import ratelimit as limits
from app.identity.models import UserSession
from app.identity.sessions import cookie_name, find_user, token_hash
from app.live import rooms
from app.live.hub import Connection
from app.live.service import live, log_failure

router = APIRouter()

JOIN_TIMEOUT = 10.0
MAX_MESSAGE_CHARS = 1024
MAX_CONNECTIONS_PER_USER = 6
# A token bucket per connection: this many at once, then this many a second.
BURST = 40
PER_SECOND = 20.0
# Messages over the rate, or invalid ones, before the connection is closed.
MAX_OVER_RATE = 100
MAX_INVALID = 10

TOO_BIG = 1009
INTERNAL = 1011
INVALID = 4400
JOIN_TOO_LATE = 4408
TOO_MANY = 4429


class _Session:
    """What one connection has done so far."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection
        self.tokens = float(BURST)
        self.filled_at = time.monotonic()
        self.over_rate = 0
        self.invalid = 0

    def within_rate(self) -> bool:
        now = time.monotonic()
        self.tokens = min(BURST, self.tokens + (now - self.filled_at) * PER_SECOND)
        self.filled_at = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        self.over_rate += 1
        if self.over_rate >= MAX_OVER_RATE:
            self.connection.abort(TOO_MANY)
        return False

    def refuse_invalid(self, code="validation_error", text="The message is not valid.") -> None:
        self.connection.send(rooms.error(code, text))
        self.invalid += 1
        if self.invalid >= MAX_INVALID:
            self.connection.close(INVALID)

    async def handle(self, text: str | None) -> None:
        connection = self.connection
        if text is not None and len(text) > MAX_MESSAGE_CHARS:
            connection.abort(TOO_BIG)
            return
        allowed = self.within_rate()
        try:
            message = None if text is None else messages.client_message.validate_json(text)
        except ValidationError:
            message = None
        if not allowed:
            if isinstance(message, messages.Move):
                connection.send(
                    messages.MoveRejected(move_id=message.move_id, reason="rate_limited")
                )
            else:
                connection.send(rooms.error("rate_limited", "Too many messages."))
        elif message is None:
            self.refuse_invalid()
        elif isinstance(message, messages.Join):
            if connection.seat is None:
                await self.join()
            else:
                self.refuse_invalid(text="This connection has already joined.")
        elif connection.seat is None:
            self.refuse_invalid("not_joined", "Send join first.")
        elif isinstance(message, messages.Ping):
            connection.send(messages.Pong(ping_id=message.ping_id, server_time=clock.now()))
        elif isinstance(message, messages.Cursor):
            self.cursor(message)
        elif isinstance(message, messages.React):
            self.react(message)
        else:
            await self.act(message)

    def cursor(self, message: messages.Cursor) -> None:
        connection = self.connection
        if connection.mode != "coop":
            self.refuse_invalid("forbidden", "A race has no shared cursor.")
            return
        partner = 3 - connection.seat
        live.hub.send(
            connection.game_id,
            partner,
            messages.PartnerCursor(player_id=rooms.player_id(connection.seat), cell=message.cell),
        )

    def react(self, message: messages.React) -> None:
        connection = self.connection
        if message.cell is not None and connection.mode != "coop":
            self.refuse_invalid("forbidden", "A race has no cells to point at.")
            return
        wait = limits.rate_limiter.hit(limits.REACTIONS_PER_USER, str(connection.user_id))
        if wait is not None:
            connection.send(messages.ReactionRefused(retry_after_ms=wait * 1000))
            return
        live.hub.send(
            connection.game_id,
            3 - connection.seat,
            messages.Reaction(
                player_id=rooms.player_id(connection.seat),
                reaction=message.reaction,
                cell=message.cell,
            ),
        )

    async def join(self) -> None:
        connection = self.connection
        keys = (
            (limits.FAILED_JOINS_PER_USER, str(connection.user_id)),
            (limits.FAILED_JOINS_PER_IP, connection.address),
        )
        if any(limits.rate_limiter.exhausted(limit, key) for limit, key in keys):
            connection.send(rooms.error("rate_limited", "Too many attempts. Try again later."))
            connection.close(TOO_MANY)
            return
        refused = rooms.Refused("not_found", "There is no such game.", rooms.NOT_FOUND)
        game_id = _game_id(connection.websocket.path_params["game_id"])
        if game_id is not None:
            async with live.table(game_id) as table:
                if table is not None:
                    refused = await rooms.join(table, connection)
        if refused is not None:
            for limit, key in keys:
                limits.rate_limiter.hit(limit, key)
            connection.send(rooms.error(refused.code, refused.message))
            connection.close(refused.close)

    async def act(self, message) -> None:
        """Anything that changes the game."""
        connection = self.connection
        if isinstance(message, messages.Move) and limits.rate_limiter.hit(
            limits.MOVES_PER_USER, str(connection.user_id)
        ):
            connection.send(messages.MoveRejected(move_id=message.move_id, reason="rate_limited"))
            return
        async with live.table(connection.game_id) as table:
            seat = table.seats.get(connection.seat) if table else None
            # Replaced, or the seat is gone.
            if seat is None or seat.connection_id != connection.id or connection.closing:
                return
            alive = await table.db.scalar(
                select(UserSession.user_id).where(
                    UserSession.token_hash == token_hash(connection.token),
                    UserSession.expires_at > datetime.now(UTC),
                )
            )
            if alive != connection.user_id:
                connection.close(rooms.SESSION_ENDED)
                return
            match message:
                case messages.Ready():
                    await rooms.ready(table, seat, message.ready)
                case messages.Move():
                    await rooms.move(table, seat, message)
                case messages.GiveUp():
                    await rooms.give_up(table, seat)
                case messages.Leave():
                    await rooms.leave(table, seat)
                case messages.Rematch():
                    await rooms.rematch(table, seat)


def _game_id(value: str) -> uuid.UUID | None:
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        return None
    return parsed if str(parsed) == value else None


async def _refuse(websocket: WebSocket, code: str, text: str, close: int) -> None:
    with contextlib.suppress(Exception):
        await websocket.send_text(rooms.error(code, text).model_dump_json())
        await websocket.close(close)


@router.websocket(messages.LIVE_PATH)
async def live_socket(websocket: WebSocket, game_id: str) -> None:
    # The Origin was checked by OriginCheckMiddleware, before this.
    await websocket.accept()
    token = websocket.cookies.get(cookie_name())
    async with SessionLocal() as db:
        user = await find_user(db, token)
    if user is None:
        await _refuse(websocket, "unauthorized", "You are not signed in.", rooms.SESSION_ENDED)
        return
    if (
        live.hub.count_for_user(user.id) >= MAX_CONNECTIONS_PER_USER
        or limits.rate_limiter.hit(limits.LIVE_CONNECTS_PER_USER, str(user.id)) is not None
    ):
        await _refuse(websocket, "rate_limited", "Too many connections.", TOO_MANY)
        return

    connection = Connection(websocket, user.id, token, limits.client_address(websocket))
    live.hub.add(connection)
    writer = asyncio.create_task(connection.write())
    received_code = None
    cancelled = False
    try:
        received_code = await _read(_Session(connection))
    except asyncio.CancelledError:
        cancelled = True
        raise
    except Exception as error:
        log_failure("A live connection failed", error)
        connection.send(rooms.error("internal_error", "Something went wrong."))
        connection.close(INTERNAL)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(connection.stopped.wait(), 1)
    finally:
        if cancelled:
            # The process is stopping: the stored state is put right at the next start.
            writer.cancel()
            live.drop(connection)
        else:
            await connection.finish(writer)
            try:
                await live.disconnected(connection, connection.close_code or received_code)
            except Exception as error:
                log_failure("Could not record a disconnect", error)


async def _read(session: _Session) -> int | None:
    """Handles messages until either side is done. Returns the close code, if known."""
    connection = session.connection
    loop = asyncio.get_running_loop()
    join_by = loop.time() + JOIN_TIMEOUT
    stopped = asyncio.create_task(connection.stopped.wait())
    receiving = None
    try:
        while not connection.stopped.is_set():
            receiving = receiving or asyncio.create_task(connection.websocket.receive())
            timeout = None
            if connection.seat is None and not connection.closing:
                timeout = max(join_by - loop.time(), 0)
            done, _ = await asyncio.wait(
                {receiving, stopped}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
            )
            if not done:
                connection.close(JOIN_TOO_LATE)
                continue
            if receiving not in done:
                break
            event, receiving = receiving.result(), None
            if event["type"] == "websocket.disconnect":
                return event.get("code")
            if not connection.closing:
                await session.handle(event.get("text"))
        return connection.close_code
    finally:
        stopped.cancel()
        if receiving is not None:
            receiving.cancel()
