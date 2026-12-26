"""The fill command. Small counts of quick difficulties."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.puzzles import fill as filling
from app.puzzles.models import LEVEL_POOL, ROOM_POOL, Puzzle
from engine import count_solutions, grade

API_DIR = Path(__file__).parents[2]


async def bank_rows():
    async with SessionLocal() as db:
        return list(await db.scalars(select(Puzzle)))


def numbers(rows, difficulty):
    levels = [p for p in rows if p.pool == LEVEL_POOL and p.difficulty == difficulty]
    return {p.number: p for p in levels}


async def test_fill_and_fill_again(empty_bank):
    wanted = {(LEVEL_POOL, "easy"): 4, (LEVEL_POOL, "medium"): 2, (ROOM_POOL, "easy"): 2}
    assert await filling.fill(wanted, processes=2, seed=1) == wanted
    rows = await bank_rows()
    assert len(rows) == 8
    for p in rows:
        assert count_solutions(p.clues) == 1
        graded = grade(p.clues)
        assert graded.solved_by_logic
        assert (graded.difficulty, graded.score) == (p.difficulty, p.score)
        assert graded.hardest.name.lower() == p.hardest_technique
        assert (p.number is None) == (p.pool == ROOM_POOL)
    easy = numbers(rows, "easy")
    assert sorted(easy) == [1, 2, 3, 4]
    assert [easy[n].score for n in sorted(easy)] == sorted(p.score for p in easy.values())

    assert set((await filling.fill(wanted, processes=2, seed=2)).values()) == {0}
    assert {p.id for p in await bank_rows()} == {p.id for p in rows}


async def test_later_batches_never_renumber(empty_bank):
    await filling.fill({(LEVEL_POOL, "easy"): 3}, processes=1, seed=1)
    first = {p.number: p.id for p in await bank_rows()}
    await filling.fill({(LEVEL_POOL, "easy"): 7}, processes=1, seed=2)
    after = numbers(await bank_rows(), "easy")
    assert sorted(after) == list(range(1, 8))
    assert {n: after[n].id for n in first} == first
    new = [after[n].score for n in range(4, 8)]
    assert new == sorted(new)


async def test_puzzles_already_there_are_not_added_twice(empty_bank):
    await filling.fill({(ROOM_POOL, "easy"): 2}, processes=1, seed=5)
    # The same seed makes the same puzzles first; they are skipped and others are made.
    added = await filling.fill({(LEVEL_POOL, "easy"): 2}, processes=1, seed=5)
    assert added == {(LEVEL_POOL, "easy"): 2}
    async with SessionLocal() as db, db.begin():
        await db.execute(text("UPDATE puzzles SET pool = 'room', number = NULL"))
    added = await filling.fill({(ROOM_POOL, "easy"): 6}, processes=1, seed=5)
    assert added == {(ROOM_POOL, "easy"): 2}
    assert len({p.clues for p in await bank_rows()}) == 6


@pytest.mark.parametrize("seeds", [(1, 2), (3, 3)], ids=["different", "same"])
async def test_two_fills_at_once(empty_bank, seeds):
    wanted = {(LEVEL_POOL, "easy"): 6, (ROOM_POOL, "easy"): 3}
    one, two = await asyncio.gather(
        *(filling.fill(wanted, processes=2, seed=seed) for seed in seeds)
    )
    assert {key: one[key] + two[key] for key in wanted} == wanted
    rows = await bank_rows()
    assert len(rows) == 9
    assert sorted(numbers(rows, "easy")) == list(range(1, 7))


async def test_two_commands_at_once(empty_bank):
    command = [sys.executable, "-m", "app.puzzles.fill", "--levels", "easy=5", "--processes", "2"]
    processes = [
        await asyncio.create_subprocess_exec(
            *command, cwd=API_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        for _ in range(2)
    ]
    outputs = await asyncio.wait_for(asyncio.gather(*(p.communicate() for p in processes)), 60)
    assert [p.returncode for p in processes] == [0, 0], outputs
    rows = await bank_rows()
    assert sorted(numbers(rows, "easy")) == [1, 2, 3, 4, 5]
    printed = b"".join(part for output in outputs for part in output).decode()
    assert not any(p.solution in printed or p.clues in printed for p in rows)


async def test_a_database_error_does_not_quote_the_solution(empty_bank):
    async with SessionLocal() as db, db.begin():
        await db.execute(text("ALTER TABLE puzzles ADD CONSTRAINT broken CHECK (score < 0)"))
    try:
        with pytest.raises(RuntimeError) as failed:
            await filling.fill({(ROOM_POOL, "easy"): 1}, processes=1, seed=1)
    finally:
        async with SessionLocal() as db, db.begin():
            await db.execute(text("ALTER TABLE puzzles DROP CONSTRAINT broken"))
    assert failed.value.__cause__ is None and failed.value.__suppress_context__
    assert "DETAIL" not in str(failed.value)


def test_the_options():
    wanted = filling.parse(["--levels", "3", "--rooms", "easy=2", "expert=1"]).wanted
    assert wanted[(LEVEL_POOL, "expert")] == 3
    assert {k: v for k, v in wanted.items() if k[0] == ROOM_POOL} == {
        (ROOM_POOL, "easy"): 2,
        (ROOM_POOL, "expert"): 1,
    }
    for bad in ([], ["--levels", "many"], ["--rooms", "extreme=1"], ["--levels", "-1"]):
        with pytest.raises(SystemExit):
            filling.parse(bad)
