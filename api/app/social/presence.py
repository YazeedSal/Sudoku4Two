"""Who is online and what they are doing. Told to friends only (see friends.py).

"Online" is a request in the last ONLINE_WINDOW, or a live connection. The time of the
latest request is written at most once in TOUCH_EVERY per player, which is remembered in
this process: one server process, as for the live games (app/live/hub.py).
"""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.contract import social as contract
from app.game import clock
from app.game.models import SoloGameRow
from app.live.models import OPEN_STATUSES, LiveGame, LiveSeat
from app.puzzles.models import Puzzle
from app.social.models import SocialPlayer

TOUCH_EVERY = timedelta(seconds=60)
ONLINE_WINDOW = timedelta(seconds=150)
# A solo game counts as being played if it had a request this recently and is not paused.
SOLO_WINDOW = timedelta(minutes=3)
MAX_REMEMBERED = 100_000

# The website polls only while its page is visible (web/src/social/SocialProvider.tsx, POLL_MS),
# so a poll this recent means that the player can see the site.
VISIBLE_WINDOW = timedelta(seconds=35)

_touched: dict[uuid.UUID, datetime] = {}
_polled: dict[uuid.UUID, datetime] = {}

OFFLINE = contract.Status(state="offline", difficulty=None)


async def touch(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Records that the player is here. Commits, so call it before anything else is changed."""
    now = clock.now()
    last = _touched.get(user_id)
    if last is not None and timedelta(0) <= now - last < TOUCH_EVERY:
        return
    if len(_touched) >= MAX_REMEMBERED:
        _touched.clear()
    statement = insert(SocialPlayer).values(user_id=user_id, last_seen_at=now)
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[SocialPlayer.user_id], set_={"last_seen_at": now}
        )
    )
    await db.commit()
    _touched[user_id] = now


def polled(user_id: uuid.UUID) -> None:
    if len(_polled) >= MAX_REMEMBERED:
        _polled.clear()
    _polled[user_id] = clock.now()


def visible(user_id: uuid.UUID) -> bool:
    """Whether the player has the site in front of them, as far as this process knows."""
    last = _polled.get(user_id)
    return last is not None and clock.now() - last < VISIBLE_WINDOW


async def statuses(
    db: AsyncSession, user_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, contract.Status]:
    """The status of each of these players, as their friends see it."""
    # Imported here: the live service imports the rooms, which import this package.
    from app.live.service import live

    found = {user_id: OFFLINE for user_id in user_ids}
    if not found:
        return found
    now = clock.now()
    rows = await db.execute(
        select(SocialPlayer.user_id, SocialPlayer.status_hidden, SocialPlayer.last_seen_at).where(
            SocialPlayer.user_id.in_(user_ids)
        )
    )
    hidden, online = set(), set()
    for user_id, status_hidden, last_seen in rows:
        if status_hidden:
            hidden.add(user_id)
        elif last_seen is not None and last_seen > now - ONLINE_WINDOW:
            online.add(user_id)

    connections = [c for c in live.hub.all() if c.user_id in found and not c.closing]
    online |= {c.user_id for c in connections} - hidden
    for user_id in online:
        found[user_id] = contract.Status(state="online", difficulty=None)
    if not online:
        return found

    solo = await db.execute(
        select(SoloGameRow.user_id, Puzzle.difficulty)
        .join(Puzzle, Puzzle.id == SoloGameRow.puzzle_id)
        .where(
            SoloGameRow.user_id.in_(online),
            SoloGameRow.status == "active",
            SoloGameRow.clock_at > now - SOLO_WINDOW,
        )
        .order_by(SoloGameRow.clock_at)
    )
    for user_id, difficulty in solo:
        found[user_id] = contract.Status(state="solo", difficulty=difficulty)

    # A live game shows only while connected to it, and wins over a solo game left open.
    connected = [c.id for c in connections if c.user_id in online and c.seat is not None]
    if not connected:
        return found
    other = aliased(LiveSeat)
    seats = (
        select(func.count())
        .where(other.game_id == LiveGame.id)
        .correlate(LiveGame)
        .scalar_subquery()
    )
    games = await db.execute(
        select(LiveSeat.user_id, LiveGame.mode, LiveGame.difficulty, LiveGame.status, seats)
        .join(LiveGame, LiveGame.id == LiveSeat.game_id)
        .where(LiveSeat.connection_id.in_(connected), LiveGame.status.in_(OPEN_STATUSES))
        .order_by(LiveGame.created_at)
    )
    for user_id, mode, difficulty, status, players in games:
        state = "waiting" if status == "waiting" and players < 2 else mode
        found[user_id] = contract.Status(state=state, difficulty=difficulty)
    return found
