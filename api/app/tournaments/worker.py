"""What happens without anybody asking: public tournaments are made, results are stored.

Both are computed from what is stored, so whatever was due while the server was down
happens at the next start.
"""

import asyncio

from app.db import SessionLocal
from app.live.service import log_failure
from app.tournaments import results, service

SECONDS = 5.0


async def tick() -> None:
    try:
        await service.ensure_public(SessionLocal)
    except Exception as error:
        log_failure("Could not create a public tournament", error)
    async with SessionLocal() as db:
        due = await results.due(db)
    for tournament_id in due:
        try:
            async with SessionLocal() as db, db.begin():
                await results.finalize(db, tournament_id)
        except Exception as error:
            log_failure("Could not store a tournament's results", error)


async def run() -> None:
    while True:
        try:
            await tick()
        except Exception as error:
            log_failure("The tournament task failed", error)
        await asyncio.sleep(SECONDS)
