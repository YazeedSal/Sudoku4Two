"""Connections and delivery, in the memory of this process.

Limit: one server process. With several, a message for a player connected elsewhere would
be lost, and the sweeper would take the other processes' players for disconnected. Then
Hub.send and Hub.has need a shared channel and presence store (for example Redis pub/sub
with a key per connection that expires), and the order of messages per game must be kept
by it. The database side already locks each game's row.
"""

import asyncio
import contextlib
import uuid

from fastapi import WebSocket

from app.contract.common import ContractModel
from app.contract.live import Joined, PartnerCursor, Reaction

# Messages waiting for one receiver. A receiver that falls this far behind is disconnected.
QUEUE_SIZE = 128
SEND_TIMEOUT = 10.0

TOO_SLOW = 4008


class Connection:
    """One WebSocket. Sending never waits: messages are queued and written by `write`."""

    def __init__(self, websocket: WebSocket, user_id: uuid.UUID, token: str, address: str) -> None:
        self.id = uuid.uuid4()
        self.websocket = websocket
        self.user_id = user_id
        self.token = token
        self.address = address
        self.game_id: uuid.UUID | None = None
        self.seat: int | None = None
        self.mode: str | None = None
        self.close_code: int | None = None
        self.stopped = asyncio.Event()
        """Set once the server is done with the connection: nothing more is read."""
        self._queue: asyncio.Queue[str | None] = asyncio.Queue(QUEUE_SIZE)
        self._aborted = False
        self._welcomed = False

    @property
    def closing(self) -> bool:
        return self.close_code is not None

    def send(self, message: ContractModel) -> None:
        if self.closing:
            return
        # What the partner sends does not wait for the game's lock, but must not come first.
        if isinstance(message, PartnerCursor | Reaction) and not self._welcomed:
            return
        self._welcomed = self._welcomed or isinstance(message, Joined)
        try:
            self._queue.put_nowait(message.model_dump_json())
        except asyncio.QueueFull:
            self.abort(TOO_SLOW)

    def close(self, code: int) -> None:
        """Closes after what is already queued."""
        if self.closing:
            return
        self.close_code = code
        try:
            self._queue.put_nowait(None)
        except asyncio.QueueFull:
            self._aborted = True
            self.stopped.set()

    def abort(self, code: int) -> None:
        """Closes now and drops what is queued."""
        if self._aborted:
            return
        self._aborted = True
        self.close_code = code
        self.stopped.set()

    async def write(self) -> None:
        try:
            while (text := await self._queue.get()) is not None:
                await asyncio.wait_for(self.websocket.send_text(text), SEND_TIMEOUT)
            await asyncio.wait_for(self.websocket.close(self.close_code), SEND_TIMEOUT)
        except TimeoutError:
            self.abort(TOO_SLOW)
        except Exception:
            # The other side is gone. The reader finds that out too.
            pass
        finally:
            self.stopped.set()

    async def finish(self, writer: asyncio.Task[None]) -> None:
        writer.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await writer
        if self._aborted:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.websocket.close(self.close_code), 1)


class Hub:
    """Who is connected to which seat."""

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, Connection] = {}
        self._seats: dict[tuple[uuid.UUID, int], Connection] = {}

    def add(self, connection: Connection) -> None:
        self._connections[connection.id] = connection

    def remove(self, connection: Connection) -> None:
        self._connections.pop(connection.id, None)
        key = (connection.game_id, connection.seat)
        if self._seats.get(key) is connection:
            del self._seats[key]

    def attach(self, connection: Connection, game_id: uuid.UUID, seat: int) -> Connection | None:
        """Gives the connection the seat and returns the one that had it."""
        old = self._seats.get((game_id, seat))
        connection.game_id, connection.seat = game_id, seat
        self._seats[(game_id, seat)] = connection
        return old if old is not connection else None

    def seat(self, game_id: uuid.UUID, seat: int) -> Connection | None:
        return self._seats.get((game_id, seat))

    def has(self, connection_id: uuid.UUID) -> bool:
        return connection_id in self._connections

    def ids(self) -> list[uuid.UUID]:
        return list(self._connections)

    def all(self) -> list[Connection]:
        return list(self._connections.values())

    def count_for_user(self, user_id: uuid.UUID) -> int:
        return sum(c.user_id == user_id and not c.closing for c in self._connections.values())

    def send(self, game_id: uuid.UUID, seat: int, message: ContractModel) -> None:
        connection = self._seats.get((game_id, seat))
        if connection is not None:
            connection.send(message)

    def clear(self) -> None:
        self._connections.clear()
        self._seats.clear()
