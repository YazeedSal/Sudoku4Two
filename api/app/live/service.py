"""Locking, delivery after commit, and everything that happens without a player asking.

Every change to a game goes through LiveService.table: a lock in this process (so that
messages leave in the order of the changes), then a lock on the game's row (the guarantee
that holds in the database). No database connection is held between operations.

Nothing is scheduled per game. The sweeper looks for games with something due, computed
from the stored times, so that a restart forgets no countdown or time limit.
"""

import asyncio
import contextlib
import logging
import traceback
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select

from app.db import SessionLocal
from app.game import clock
from app.identity.models import UserSession
from app.identity.sessions import token_hash
from app.live import rooms
from app.live.hub import Connection, Hub
from app.live.models import OPEN_STATUSES, LiveGame, LiveSeat

SWEEP_SECONDS = 1.0
SESSION_CHECK_SECONDS = 5.0

log = logging.getLogger(__name__)


def log_failure(what: str, error: BaseException) -> None:
    """Without the exception's message, which could quote what a client sent."""
    trace = "".join(traceback.format_tb(error.__traceback__))
    log.error("%s: %s\n%s", what, type(error).__name__, trace)


class LiveService:
    def __init__(self) -> None:
        self.hub = Hub()
        self.recovered_at: datetime | None = None
        self._locks: dict[uuid.UUID, tuple[asyncio.Lock, int]] = {}
        self._wake: asyncio.Event | None = None

    def reset(self) -> None:
        """Forgets everything held in memory, as a restart does."""
        self.__init__()

    @contextlib.asynccontextmanager
    async def _game_lock(self, game_id: uuid.UUID) -> AsyncIterator[None]:
        lock, users = self._locks.get(game_id) or (asyncio.Lock(), 0)
        self._locks[game_id] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            lock, users = self._locks[game_id]
            if users == 1:
                del self._locks[game_id]
            else:
                self._locks[game_id] = (lock, users - 1)

    @contextlib.asynccontextmanager
    async def table(self, game_id: uuid.UUID) -> AsyncIterator[rooms.Table | None]:
        """The game, locked and brought up to date; None if there is none.

        Leaving the block commits and then delivers the messages.
        """
        async with self._game_lock(game_id):
            async with SessionLocal() as db:
                table = await rooms.load(db, self.hub, game_id, self.recovered_at)
                if table is not None:
                    await rooms.advance(table)
                yield None if table is None or table.deleted else table
                await db.commit()
            if table is not None:
                table.flush_outbox()
                if table.countdown_started:
                    self._wake_in(rooms.COUNTDOWN.total_seconds())

    # --- The sweeper -------------------------------------------------------

    def _wake_in(self, seconds: float) -> None:
        if self._wake is not None:
            asyncio.get_running_loop().call_later(seconds, self._wake.set)

    async def due_games(self) -> list[uuid.UUID]:
        now = clock.now()
        seat = LiveSeat.game_id == LiveGame.id
        connected = self.hub.ids()
        lost = LiveSeat.connection_id.is_not(None)
        if connected:
            lost = and_(lost, LiveSeat.connection_id.not_in(connected))
        due = or_(
            and_(LiveGame.status == "countdown", LiveGame.starts_at <= now),
            and_(
                LiveGame.status == "waiting",
                LiveGame.empty_since <= now - rooms.WAITING_EMPTY_LIMIT,
            ),
            and_(
                LiveGame.status == "active",
                LiveGame.mode == "coop",
                LiveGame.empty_since <= now - rooms.COOP_EMPTY_LIMIT,
            ),
            and_(
                LiveGame.status == "active",
                LiveGame.mode == "race",
                select(LiveSeat.seat)
                .where(seat, LiveSeat.disconnected_at <= now - rooms.RACE_AWAY_LIMIT)
                .exists(),
            ),
            and_(LiveGame.status == "waiting", LiveGame.ready_by <= now),
            and_(
                LiveGame.status == "waiting",
                LiveGame.ready_by <= now + rooms.READY_LIMIT - rooms.CONNECT_LIMIT,
                select(LiveSeat.seat).where(seat, LiveSeat.has_connected.is_(False)).exists(),
            ),
            select(LiveSeat.seat)
            .where(seat, or_(and_(LiveSeat.user_id.is_(None), LiveSeat.departed.is_(False)), lost))
            .exists(),
        )
        async with SessionLocal() as db:
            found = await db.scalars(
                select(LiveGame.id).where(LiveGame.status.in_(OPEN_STATUSES), due)
            )
            return list(found)

    async def sweep(self) -> None:
        for game_id in await self.due_games():
            try:
                async with self.table(game_id):
                    pass
            except Exception as error:
                log_failure("Could not bring a live game up to date", error)

    async def check_sessions(self) -> None:
        """Closes the connections whose session has ended since they were opened."""
        connections = self.hub.all()
        if not connections:
            return
        hashes = {token_hash(connection.token) for connection in connections}
        async with SessionLocal() as db:
            alive = set(
                await db.scalars(
                    select(UserSession.token_hash)
                    .where(UserSession.token_hash.in_(hashes))
                    .where(UserSession.expires_at > datetime.now(UTC))
                )
            )
        for connection in connections:
            if token_hash(connection.token) not in alive:
                connection.close(rooms.SESSION_ENDED)

    async def recover(self) -> None:
        """At startup: nobody is connected, and overdue transitions happen."""
        self.recovered_at = clock.now()
        await self.sweep()

    async def run(self) -> None:
        self._wake = asyncio.Event()
        loop = asyncio.get_running_loop()
        checked = loop.time()
        try:
            await self.recover()
        except Exception as error:
            log_failure("Could not recover live games", error)
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), SWEEP_SECONDS)
            self._wake.clear()
            try:
                await self.sweep()
                if loop.time() - checked >= SESSION_CHECK_SECONDS:
                    checked = loop.time()
                    await self.check_sessions()
            except Exception as error:
                log_failure("The sweeper failed", error)

    def drop(self, connection: Connection) -> None:
        self.hub.remove(connection)

    async def disconnected(self, connection: Connection, code: int | None) -> None:
        try:
            if connection.game_id is None:
                return
            async with self.table(connection.game_id) as table:
                if table is None:
                    return
                seat = table.seats.get(connection.seat)
                if seat is not None and seat.connection_id == connection.id:
                    # 1012 is what uvicorn reports when the server is shutting down.
                    await rooms.disconnect(table, seat, server_restarting=code == 1012)
        finally:
            # After the game: until then the sweeper must still see the connection.
            self.drop(connection)


live = LiveService()
