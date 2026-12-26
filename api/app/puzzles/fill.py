"""Fills the puzzle bank: python -m app.puzzles.fill --levels 100 --rooms 100

It adds what is missing up to the wanted counts, so it is safe to run again, and two
runs at once do not overfill. New levels of a difficulty are numbered after the existing
ones, easiest first by score; existing numbers never change.

Nothing here prints a puzzle: solutions must not reach a log.
"""

import argparse
import asyncio
import multiprocessing
import os
import random
import secrets
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from app.db import SessionLocal, engine
from app.puzzles import worker
from app.puzzles.models import LEVEL_POOL, ROOM_POOL, Puzzle
from engine import Difficulty, GradedPuzzle

DIFFICULTIES = tuple(level.value for level in Difficulty)
POOLS = (LEVEL_POOL, ROOM_POOL)
# Any constant, the same in every run: the advisory lock under which puzzles are added.
_LOCK = 0x5344_4B55_0001
# Gives up instead of looping for ever if the generator stops producing new puzzles.
_MAX_MISSES = 200

type Wanted = dict[tuple[str, str], int]
"""(pool, difficulty): how many the bank should hold."""


async def _count(pool: str, difficulty: str) -> int:
    async with SessionLocal() as db:
        return await db.scalar(
            select(func.count()).where(Puzzle.pool == pool, Puzzle.difficulty == difficulty)
        )


async def _add(pool: str, difficulty: str, wanted: int, found: list[GradedPuzzle]) -> int:
    """Adds as many of `found` as are still missing, in one transaction."""
    try:
        async with SessionLocal() as db, db.begin():
            # One writer at a time, so that the count and the numbers stay true until commit.
            await db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
            where = (Puzzle.pool == pool, Puzzle.difficulty == difficulty)
            missing = wanted - await db.scalar(select(func.count()).where(*where))
            if missing <= 0:
                return 0
            taken = set(
                await db.scalars(
                    select(Puzzle.clues).where(Puzzle.clues.in_([p.clues for p in found]))
                )
            )
            fresh = {p.clues: p for p in found if p.clues not in taken}
            batch = sorted(list(fresh.values())[:missing], key=lambda p: p.grade.score)
            last = 0
            if pool == LEVEL_POOL:
                last = await db.scalar(select(func.max(Puzzle.number)).where(*where)) or 0
            db.add_all(
                Puzzle(
                    clues=p.clues,
                    solution=p.solution,
                    difficulty=difficulty,
                    score=p.grade.score,
                    hardest_technique=p.grade.hardest.name.lower() if p.grade.hardest else None,
                    pool=pool,
                    number=last + offset if pool == LEVEL_POOL else None,
                )
                for offset, p in enumerate(batch, start=1)
            )
        return len(batch)
    except DBAPIError as error:
        # The database's own message can quote a whole row, solution included.
        kind = type(error.orig).__name__
        raise RuntimeError(f"Could not add puzzles to the bank ({kind}).") from None


async def _generate(
    executor: ProcessPoolExecutor,
    difficulty: str,
    count: int,
    seeds: Callable[[], int],
    window: int,
) -> list[GradedPuzzle]:
    loop = asyncio.get_running_loop()

    def submit():
        return loop.run_in_executor(executor, worker.make, seeds(), difficulty)

    running = deque(submit() for _ in range(min(count, window)))
    found: list[GradedPuzzle] = []
    misses = 0
    while running:
        # In the order submitted: a given seed then always gives the same puzzles.
        puzzle = await running.popleft()
        # logic-solved only; generate_graded promises this, and the bank relies on it.
        if puzzle is not None and puzzle.grade.solved_by_logic:
            found.append(puzzle)
        else:
            misses += 1
            if misses >= _MAX_MISSES:
                raise RuntimeError(f"The generator keeps failing for {difficulty}.")
        if len(found) + len(running) < count:
            running.append(submit())
    return found


async def fill(
    wanted: Wanted,
    *,
    processes: int | None = None,
    seed: int | None = None,
    report: Callable[[str], None] = lambda _: None,
) -> Wanted:
    """Brings the bank up to the wanted counts and returns how many puzzles were added.

    A seed makes the puzzles predictable from the public code: for tests only.
    """
    processes = processes or os.cpu_count() or 1
    added: Wanted = {}
    executor: ProcessPoolExecutor | None = None
    try:
        for (pool, difficulty), count in wanted.items():
            if seed is None:
                seeds = lambda: secrets.randbits(64)  # noqa: E731
            else:
                stream = random.Random(f"fill:{seed}:{pool}:{difficulty}")
                seeds = lambda stream=stream: stream.getrandbits(64)  # noqa: E731
            added[(pool, difficulty)] = rounds = 0
            started = time.monotonic()
            while (missing := count - await _count(pool, difficulty)) > 0:
                if executor is None:
                    # spawn: forking a process that runs an event loop is not safe.
                    context = multiprocessing.get_context("spawn")
                    executor = ProcessPoolExecutor(processes, mp_context=context)
                found = await _generate(executor, difficulty, missing, seeds, 2 * processes)
                new = await _add(pool, difficulty, count, found)
                added[(pool, difficulty)] += new
                rounds = 0 if new else rounds + 1
                if rounds >= 5:
                    raise RuntimeError(f"No new {difficulty} puzzles can be found.")
            if added[(pool, difficulty)]:
                seconds = time.monotonic() - started
                report(f"{pool} {difficulty}: added {added[(pool, difficulty)]} in {seconds:.1f}s")
    finally:
        if executor is not None:
            executor.shutdown(cancel_futures=True)
    return added


def _counts(values: list[str]) -> dict[str, int]:
    """['5'] or ['easy=5', 'expert=1'] as a count per difficulty."""
    counts: dict[str, int] = {}
    for value in values:
        name, equals, number = value.rpartition("=")
        names = (name,) if equals else DIFFICULTIES
        if any(n not in DIFFICULTIES for n in names) or not number.isdecimal():
            raise argparse.ArgumentTypeError(
                f"{value!r}: expected a number or difficulty=number ({', '.join(DIFFICULTIES)})"
            )
        counts.update(dict.fromkeys(names, int(number)))
    return counts


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.puzzles.fill", description=__doc__)
    for option, help_text in (("--levels", "numbered solo levels"), ("--rooms", "room puzzles")):
        parser.add_argument(
            option,
            nargs="+",
            default=[],
            metavar="N",
            help=f"{help_text} to hold: N for every difficulty, or easy=N medium=N ...",
        )
    parser.add_argument("--processes", type=int, help="default: one per CPU")
    parser.add_argument("--seed", type=int, help="tests only: makes the puzzles predictable")
    args = parser.parse_args(argv)
    if args.processes is not None and args.processes < 1:
        parser.error("--processes must be at least 1")
    try:
        args.wanted = {
            (pool, difficulty): count
            for pool, values in ((LEVEL_POOL, args.levels), (ROOM_POOL, args.rooms))
            for difficulty, count in _counts(values).items()
        }
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))
    if not args.wanted:
        parser.error("nothing to do: give --levels and/or --rooms")
    return args


async def _main(args: argparse.Namespace) -> None:
    started = time.monotonic()
    try:
        added = await fill(args.wanted, processes=args.processes, seed=args.seed, report=print)
    finally:
        await engine.dispose()
    print(f"Puzzle bank ready: {sum(added.values())} added in {time.monotonic() - started:.1f}s")


if __name__ == "__main__":
    asyncio.run(_main(parse()))
