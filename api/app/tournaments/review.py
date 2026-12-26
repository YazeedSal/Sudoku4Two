"""Flagged tournament results:

python -m app.tournaments.review list
python -m app.tournaments.review approve ENTRY_ID
python -m app.tournaments.review reject ENTRY_ID
"""

import argparse
import asyncio
import json
import uuid

from sqlalchemy import select

from app.db import SessionLocal, engine
from app.identity.models import User
from app.tournaments import results
from app.tournaments.models import TournamentEntry, TournamentRow


async def pending() -> list[str]:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(TournamentEntry, TournamentRow.name, User.username)
                .join(TournamentRow, TournamentRow.id == TournamentEntry.tournament_id)
                .outerjoin(User, User.id == TournamentEntry.user_id)
                .where(TournamentEntry.review == "pending")
                .order_by(TournamentRow.starts_at, TournamentEntry.id)
            )
        ).all()
    return [
        f"{entry.id}  {name}  {username or 'deleted player'}  solved {entry.solved_count}\n"
        f"    {json.dumps(entry.flags)}"
        for entry, name, username in rows
    ]


async def decide(entry_id: uuid.UUID, approve: bool) -> str:
    async with SessionLocal() as db, db.begin():
        return await results.review(db, entry_id, approve)


async def _main(args: argparse.Namespace) -> None:
    try:
        if args.command == "list":
            print("\n".join(await pending()) or "Nothing is waiting for review.")
        else:
            try:
                print(await decide(args.entry_id, args.command == "approve"))
            except ValueError as error:
                raise SystemExit(f"Not done: {error}") from None
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.tournaments.review")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="results waiting for review")
    for command in ("approve", "reject"):
        commands.add_parser(command).add_argument("entry_id", type=uuid.UUID)
    asyncio.run(_main(parser.parse_args()))
