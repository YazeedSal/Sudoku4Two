"""Awards the games that were finished without XP: python -m app.xp.backfill

Run it once after `alembic upgrade head` on a database that already has games. It only adds
what is missing, so running it again, or while the server is running, is safe.
--recompute also sets every total to the sum of the player's awards.
"""

import argparse
import asyncio

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.db import SessionLocal, engine
from app.game.models import SoloGameRow
from app.xp import service
from app.xp.models import PlayerXp, XpAward


async def backfill() -> int:
    """Returns how many awards were added. Oldest games first, one transaction each."""
    awarded = select(XpAward.id).where(
        XpAward.user_id == SoloGameRow.user_id,
        XpAward.source_kind == service.SOLO,
        XpAward.source_id == SoloGameRow.id,
    )
    async with SessionLocal() as db:
        missing = list(
            await db.scalars(
                select(SoloGameRow.id)
                .where(SoloGameRow.status == "finished", ~awarded.exists())
                .order_by(SoloGameRow.ended_at, SoloGameRow.id)
            )
        )
    added = 0
    for game_id in missing:
        async with SessionLocal() as db, db.begin():
            game = await db.scalar(
                select(SoloGameRow)
                .options(joinedload(SoloGameRow.puzzle, innerjoin=True))
                .where(SoloGameRow.id == game_id)
                .with_for_update(of=SoloGameRow)
            )
            # Null if its player has been deleted in the meantime.
            if game is not None:
                added += await service.award_solo(db, game)
    return added


async def recompute() -> None:
    async with SessionLocal() as db:
        users = list(await db.scalars(select(PlayerXp.user_id)))
    for user_id in users:
        async with SessionLocal() as db, db.begin():
            if await db.get(PlayerXp, user_id) is not None:
                await service.recompute_total(db, user_id)


async def _main(args: argparse.Namespace) -> None:
    try:
        print(f"XP backfill: {await backfill()} games awarded")
        if args.recompute:
            await recompute()
            print("Totals recomputed")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.xp.backfill", description=__doc__)
    parser.add_argument("--recompute", action="store_true", help="also rebuild the totals")
    asyncio.run(_main(parser.parse_args()))
