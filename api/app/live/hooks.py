"""Where other features react to race and co-op games, like app/game/hooks.py."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.live.models import LiveGame, LiveSeat
from app.social import invites
from app.xp.live import award_live


async def live_game_over(db: AsyncSession, game: LiveGame, seats: list[LiveSeat]) -> None:
    """Called once, when a game becomes finished or abandoned after it had started.

    Each seat has its outcome (user_id is null for a deleted account). It runs in the
    transaction that ends the game, with the game's row locked. XP and stats belong here.
    """
    await award_live(db, game, seats)


async def room_filled(db: AsyncSession, game: LiveGame) -> None:
    """Called when a waiting room gets its second player."""
    await invites.room_filled(db, game.id)


async def left_room(db: AsyncSession, game: LiveGame, user_id: uuid.UUID) -> None:
    """Called when a player's seat is freed before the start."""
    await invites.left_room(db, game.id, user_id)
