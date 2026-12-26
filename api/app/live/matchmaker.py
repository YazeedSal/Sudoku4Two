"""Quick match: who is looking for a game, and who is paired with whom.

The page polls while its player waits (about every 2 seconds). The waiting list is in the
memory of this process, like the hub: one server process. Nothing has to survive a restart,
because the next poll puts the player back. Somebody who stops polling is gone after
GONE_AFTER, so nobody is paired with a closed page or left waiting for ever.

A pair gets an ordinary room with both seated (rooms.new_room, marked quick).

Who is paired: two players of the same mode and difficulty, never a player with themselves,
never two of whom one has blocked the other (and nothing says so to either). Among those,
the closest skill (skill.py). The difference accepted starts at TOLERANCE and grows with the
longer of the two waits; after ANY_AFTER it does not matter. Somebody who has waited that
long comes first. The two of a recent match are paired again only if nobody else is waiting,
and only after RECENT_WAIT.
"""

import asyncio
import math
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import match
from app.errors import ApiError
from app.game import clock
from app.identity import ratelimit as limits
from app.live import rooms, skill
from app.live.service import live
from app.puzzles.models import ROOM_POOL, Puzzle
from app.social.models import Block
from app.tournaments.reserved import not_reserved

GONE_AFTER = timedelta(seconds=8)
TOLERANCE = 0.5
TOLERANCE_PER_SECOND = 0.1
ANY_AFTER = timedelta(seconds=30)
RECENT = timedelta(minutes=2)
RECENT_WAIT = timedelta(seconds=15)
# Ids of searches that are over, per player, so that a late or second-tab poll stays over.
RETIRED_KEPT = 8
MAX_REMEMBERED = 10_000


@dataclass
class Search:
    user_id: uuid.UUID
    search_id: str
    mode: str
    difficulty: str
    skill: float
    since: datetime
    seen: datetime
    game_id: uuid.UUID | None = None
    """Set once paired."""


def tolerance(waited: timedelta) -> float:
    if waited >= ANY_AFTER:
        return math.inf
    return TOLERANCE + TOLERANCE_PER_SECOND * waited.total_seconds()


def choose(
    me: Search, candidates: list[Search], recent: set[uuid.UUID], now: datetime
) -> Search | None:
    """Whom to pair `me` with. The candidates want the same game and may be paired."""
    mine = now - me.since
    fresh = [other for other in candidates if other.user_id not in recent]
    if not fresh:
        fresh = [o for o in candidates if min(mine, now - o.since) >= RECENT_WAIT]
    close = [
        other
        for other in fresh
        if abs(other.skill - me.skill) <= tolerance(max(mine, now - other.since))
    ]
    if not close:
        return None

    def order(other: Search) -> tuple:
        if now - other.since >= ANY_AFTER:
            return (0, 0.0, other.since)
        return (1, abs(other.skill - me.skill), other.since)

    return min(close, key=order)


class Matchmaker:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Forgets everything, as a restart does."""
        self._searches: dict[uuid.UUID, Search] = {}
        self._retired: dict[uuid.UUID, deque[str]] = {}
        self._recent: dict[frozenset[uuid.UUID], datetime] = {}
        self._lock = asyncio.Lock()

    def _retire(self, user_id: uuid.UUID, search_id: str) -> None:
        if user_id not in self._retired and len(self._retired) >= MAX_REMEMBERED:
            del self._retired[next(iter(self._retired))]
        self._retired.setdefault(user_id, deque(maxlen=RETIRED_KEPT)).append(search_id)

    def _prune(self, now: datetime) -> None:
        for user_id, search in list(self._searches.items()):
            if now - search.seen > GONE_AFTER:
                del self._searches[user_id]
        for pair, when in list(self._recent.items()):
            if now - when > RECENT:
                del self._recent[pair]

    async def poll(
        self, db: AsyncSession, user_id: uuid.UUID, address: str, body: match.QuickMatchRequest
    ) -> match.QuickMatchStatus:
        limits.check(limits.MATCH_POLLS_PER_USER, str(user_id))
        stopped = match.QuickMatchStatus(status="stopped", game_id=None, elsewhere=[])
        if body.search_id in self._retired.get(user_id, ()):
            return stopped
        current = self._searches.get(user_id)
        new = None
        if current is None or current.search_id != body.search_id:
            limits.check(limits.MATCH_STARTS_PER_USER, str(user_id))
            limits.check(limits.MATCH_STARTS_PER_IP, address)
            puzzle = await db.scalar(
                select(Puzzle.id)
                .where(
                    Puzzle.pool == ROOM_POOL,
                    Puzzle.difficulty == body.difficulty,
                    not_reserved(),
                )
                .limit(1)
            )
            if puzzle is None:
                raise ApiError(
                    503,
                    "service_unavailable",
                    "There are no puzzles for rooms of this difficulty yet.",
                )
            now = clock.now()
            new = Search(
                user_id,
                body.search_id,
                body.mode,
                body.difficulty,
                await skill.of(db, user_id, body.difficulty),
                since=now,
                seen=now,
            )
        # Nobody waits for the lock while holding a database connection.
        await db.commit()

        async with self._lock:
            now = clock.now()
            self._prune(now)
            # Cancelled or replaced while the database was asked.
            if body.search_id in self._retired.get(user_id, ()):
                return stopped
            search = self._searches.get(user_id)
            if search is None or search.search_id != body.search_id:
                # Pruned or replaced meanwhile: the next poll starts it again.
                if new is None:
                    return match.QuickMatchStatus(status="waiting", game_id=None, elsewhere=[])
                if search is not None:
                    self._retire(user_id, search.search_id)
                search = self._searches[user_id] = new
            search.seen = now
            elsewhere: list[str] = []
            if search.game_id is None:
                blocked = await self._blocked(db, user_id)
                others = [
                    other
                    for other in self._searches.values()
                    if other.user_id != user_id
                    and other.game_id is None
                    and other.mode == search.mode
                    and other.user_id not in blocked
                ]
                await self._pair(db, search, others, now)
                if search.game_id is None:
                    wanted = {o.difficulty for o in others} - {search.difficulty}
                    elsewhere = [d for d in ("easy", "medium", "hard", "expert") if d in wanted]
                await db.commit()
            if search.game_id is None:
                return match.QuickMatchStatus(status="waiting", game_id=None, elsewhere=elsewhere)
            return match.QuickMatchStatus(
                status="matched", game_id=str(search.game_id), elsewhere=[]
            )

    async def _blocked(self, db: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
        """Everybody this player has blocked, and everybody who has blocked them."""
        rows = await db.execute(
            select(Block.blocker_id, Block.blocked_id).where(
                or_(Block.blocker_id == user_id, Block.blocked_id == user_id)
            )
        )
        return {b if a == user_id else a for a, b in rows}

    async def _pair(
        self, db: AsyncSession, me: Search, others: list[Search], now: datetime
    ) -> None:
        recent = {
            other.user_id
            for other in others
            if frozenset((me.user_id, other.user_id)) in self._recent
        }
        wanting = [o for o in others if o.difficulty == me.difficulty]
        partner = choose(me, wanting, recent, now)
        if partner is None:
            return
        # Who waited longer sits first.
        first, second = sorted((me, partner), key=lambda s: s.since)
        try:
            game = await rooms.new_room(
                db,
                me.mode,
                me.difficulty,
                {1: first.user_id, 2: second.user_id},
                now,
                quick=True,
            )
            await db.commit()
        except IntegrityError:
            # The partner's account was deleted meanwhile, or no free join code was found.
            await db.rollback()
            del self._searches[partner.user_id]
            return
        me.game_id = partner.game_id = game.id
        self._recent[frozenset((me.user_id, partner.user_id))] = now

    async def cancel(self, user_id: uuid.UUID, search_id: str) -> None:
        async with self._lock:
            self._retire(user_id, search_id)
            search = self._searches.get(user_id)
            if search is None or search.search_id != search_id:
                return
            del self._searches[user_id]
        if search.game_id is None:
            return
        # Paired just before: the partner is not left waiting for somebody who went.
        async with live.table(search.game_id) as table:
            if table is None or table.game.status not in ("waiting", "countdown"):
                return
            seat = table.seat_of(user_id)
            if seat is not None and not seat.has_connected:
                await rooms.dissolve(table, {seat.seat})


matchmaker = Matchmaker()
