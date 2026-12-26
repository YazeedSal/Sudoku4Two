"""Where other features react to games."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.game.models import SoloGameRow


async def game_over(db: AsyncSession, game: SoloGameRow) -> None:
    """Called once, when a game becomes finished or failed (not when it is abandoned).

    It runs in the transaction of the deciding move, with the game's row locked: what it
    writes is committed with the result or not at all. XP belongs here; nothing yet.
    """
