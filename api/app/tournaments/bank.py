"""Choosing the puzzles of a new tournament. Under LOCK, so that two choices see each other."""

import random
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.game import clock
from app.live.models import OPEN_STATUSES, LiveGame
from app.puzzles.models import ROOM_POOL, Puzzle
from app.tournaments import rules
from app.tournaments.models import TournamentPuzzle, TournamentRow

# Any constant: the advisory lock under which tournaments are made.
_LOCK = 0x5344_4B55_0002
_NEVER = datetime.min.replace(tzinfo=UTC)


async def lock(db: AsyncSession) -> None:
    """Held until the transaction ends."""
    await db.execute(select(func.pg_advisory_xact_lock(_LOCK)))


async def choose(
    db: AsyncSession, kind: str, difficulty: str, minutes: int
) -> list[uuid.UUID] | None:
    """The sequence, or None if the bank cannot give a reasonable one.

    - A private one never gets a puzzle of an upcoming or running public one.
    - A quarter of the room puzzles of each difficulty is never reserved, so that races and
      co-op rooms always have some.
    - Private ones together reserve at most three fifths (they share beyond that), so that
      however many are made, a public one still finds puzzles no host has seen.
    - Puzzles not used by a public tournament for longest come first.
    """
    now = clock.now()
    in_tournament = select(
        TournamentPuzzle.puzzle_id,
        TournamentRow.kind,
        TournamentRow.starts_at,
        TournamentRow.ends_at,
    ).join(TournamentRow, TournamentRow.id == TournamentPuzzle.tournament_id)
    reserved: dict[uuid.UUID, set[str]] = {}
    last_public: dict[uuid.UUID, datetime] = {}
    last_any: dict[uuid.UUID, datetime] = {}
    for row in await db.execute(in_tournament.where(TournamentRow.cancelled_at.is_(None))):
        if row.ends_at > now:
            reserved.setdefault(row.puzzle_id, set()).add(row.kind)
        last_any[row.puzzle_id] = max(row.starts_at, last_any.get(row.puzzle_id, _NEVER))
        if row.kind == "public":
            last_public[row.puzzle_id] = max(row.starts_at, last_public.get(row.puzzle_id, _NEVER))
    in_rooms = set(
        await db.scalars(
            select(LiveGame.puzzle_id).where(
                LiveGame.status.in_(OPEN_STATUSES), LiveGame.puzzle_id.is_not(None)
            )
        )
    )

    def preference(puzzle_id: uuid.UUID) -> tuple:
        kinds = reserved.get(puzzle_id, set())
        # Reserved for a private one is worst: its host has seen it, or will.
        taken = 2 if "private" in kinds and kind == "public" else int(bool(kinds))
        return (
            taken,
            puzzle_id in in_rooms,
            last_public.get(puzzle_id, _NEVER),
            last_any.get(puzzle_id, _NEVER),
            random.random(),
        )

    chosen: list[uuid.UUID] = []
    wanted = rules.plan(difficulty, minutes)
    for level, count in wanted.items():
        bank = list(
            await db.scalars(
                select(Puzzle.id).where(Puzzle.pool == ROOM_POOL, Puzzle.difficulty == level)
            )
        )
        # How many more may be taken away from the rooms.
        spare = len(bank) - max(1, len(bank) // 4) - sum(p in reserved for p in bank)
        if kind == "private":
            held = sum("private" in reserved.get(p, ()) for p in bank)
            spare = min(spare, len(bank) * 3 // 5 - held)
        usable = [p for p in bank if kind == "public" or "public" not in reserved.get(p, ())]
        picked = 0
        for puzzle_id in sorted(usable, key=preference):
            if picked == count:
                break
            if puzzle_id not in reserved:
                if spare <= 0:
                    continue
                spare -= 1
            chosen.append(puzzle_id)
            picked += 1
    if len(chosen) < rules.shortest_sequence(sum(wanted.values())):
        return None
    return chosen
