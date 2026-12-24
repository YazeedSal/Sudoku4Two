import dataclasses
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from engine import Puzzle, count_solutions, generate, solve
from engine.grid import UNITS

API_DIR = Path(__file__).parents[2]


def clue_count(puzzle: Puzzle) -> int:
    return 81 - puzzle.clues.count("0")


def assert_good(puzzle: Puzzle) -> None:
    assert len(puzzle.clues) == len(puzzle.solution) == 81
    for unit in UNITS:
        assert sorted(puzzle.solution[cell] for cell in unit) == list("123456789")
    assert all(c in ("0", s) for c, s in zip(puzzle.clues, puzzle.solution, strict=True))
    assert count_solutions(puzzle.clues) == 1
    assert solve(puzzle.clues) == puzzle.solution


@pytest.mark.parametrize(("target", "seeds"), [(30, 300), (24, 200), (17, 50)])
def test_many_seeds(target, seeds):
    for seed in range(seeds):
        puzzle = generate(seed, target)
        assert_good(puzzle)
        assert clue_count(puzzle) >= target, seed
        if target == 30:
            assert clue_count(puzzle) == target, seed


def test_no_clue_can_be_removed_when_target_is_missed():
    for seed in range(5):
        puzzle = generate(seed, 17)
        assert clue_count(puzzle) > 17
        for cell, clue in enumerate(puzzle.clues):
            if clue != "0":
                assert count_solutions(puzzle.clues[:cell] + "0" + puzzle.clues[cell + 1 :]) == 2


def test_default_target():
    assert generate(1) == generate(1, 30)


def test_full_grid_target():
    puzzle = generate(3, 81)
    assert puzzle.clues == puzzle.solution
    assert_good(puzzle)


def test_seeds_differ():
    assert len({generate(seed).solution for seed in range(50)}) == 50


def test_ignores_and_leaves_global_random():
    random.seed(1)
    first = generate(42)
    random.seed(2)
    state = random.getstate()
    assert generate(42) == first
    assert random.getstate() == state


@pytest.mark.parametrize("hash_seed", ["1", "2"])
def test_same_puzzle_in_another_process(hash_seed):
    code = (
        "from engine import generate\n"
        "for target in (30, 24):\n"
        "    p = generate(1234, target)\n"
        "    print(p.clues, p.solution)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=API_DIR,
        env=os.environ | {"PYTHONHASHSEED": hash_seed},
        capture_output=True,
        text=True,
        check=True,
    )
    expected = [f"{p.clues} {p.solution}" for p in (generate(1234, 30), generate(1234, 24))]
    assert result.stdout.splitlines() == expected


@pytest.mark.parametrize("target", [-1, 0, 16, 82])
def test_target_out_of_range(target):
    with pytest.raises(ValueError):
        generate(1, target)


def test_puzzle_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        generate(1).clues = "0" * 81
