"""Where other features react to race and co-op games, like app/game/hooks.py."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.live.models import LiveGame, LiveSeat


async def live_game_over(db: AsyncSession, game: LiveGame, seats: list[LiveSeat]) -> None:
    """Called once, when a game becomes finished or abandoned after it had started.

    Each seat has its outcome (user_id is null for a deleted account). It runs in the
    transaction that ends the game, with the game's row locked. XP and stats belong here.
    """
