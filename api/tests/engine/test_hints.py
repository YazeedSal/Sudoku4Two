"""Hints followed like a player follows them: nothing may contradict the solution, and
they must reach the end."""

import random

import pytest

from engine import Difficulty, Technique, generate_graded, solve
from engine.grid import DIGITS, EMPTY, SIZE
from engine.hints import Chain, Reveal, WrongDigit, _holds, find_hint, justified
from engine.logic import _FINDERS

PUZZLES = 25


@pytest.fixture(scope="module", params=list(Difficulty))
def puzzles(request):
    return [generate_graded(seed, request.param) for seed in range(PUZZLES)]


def put(grid: str, cell: int, digit: str) -> str:
    return grid[:cell] + digit + grid[cell + 1 :]


def follow(grid: str, solution: str) -> set[Technique]:
    """Takes hint after hint to the end. Returns the techniques met."""
    met = set()
    while EMPTY in grid:
        hint = find_hint(grid, solution)
        assert isinstance(hint, Chain)
        *before, last = hint.steps
        for step in hint.steps:
            met.add(step.technique)
            for removed in step.eliminations:
                assert solution[removed.cell] != removed.digit
        assert all(step.eliminations and not step.placements for step in before)
        assert _holds(grid, list(hint.steps))
        # None of the eliminations can be left out.
        for i in range(len(before)):
            assert not _holds(grid, list(hint.steps[:i] + hint.steps[i + 1 :]))
        (placed,) = last.placements
        assert grid[placed.cell] == EMPTY
        assert solution[placed.cell] == placed.digit
        grid = put(grid, placed.cell, placed.digit)
    assert grid == solution
    return met


def half_filled(clues: str, solution: str, seed: int) -> str:
    """As a player leaves it: some digits entered, in no particular order."""
    rng = random.Random(seed)
    empty = [cell for cell in range(SIZE) if clues[cell] == EMPTY]
    for cell in rng.sample(empty, len(empty) // 2):
        clues = put(clues, cell, solution[cell])
    return clues


def test_following_hints_solves_the_puzzle(puzzles):
    for puzzle in puzzles:
        follow(puzzle.clues, puzzle.solution)


def test_hints_from_half_filled_boards_solve_them(puzzles):
    for seed, puzzle in enumerate(puzzles):
        follow(half_filled(puzzle.clues, puzzle.solution, seed), puzzle.solution)


def test_a_wrong_digit_comes_first(puzzles):
    for seed, puzzle in enumerate(puzzles):
        grid = half_filled(puzzle.clues, puzzle.solution, seed)
        empty = [cell for cell in range(SIZE) if grid[cell] == EMPTY]
        cell, other = sorted(random.Random(seed).sample(empty, 2))
        for each in (other, cell):
            grid = put(grid, each, str(int(puzzle.solution[each]) % 9 + 1))
        hint = find_hint(grid, puzzle.solution)
        assert hint == WrongDigit(cell, grid[cell])


def test_every_technique_found_is_justified():
    """Rare ones too: candidates picked at random show every shape."""
    rng = random.Random(1)
    seen = set()
    for _ in range(4000):
        keep = rng.uniform(0.2, 0.6)
        cands = [
            sum(1 << i for i in range(len(DIGITS)) if rng.random() < keep) for _ in range(SIZE)
        ]
        for technique, finder in _FINDERS.items():
            step = finder(cands)
            if step is not None:
                assert justified(cands, step), step
                seen.add(technique)
    assert seen == set(Technique)


# A well-known puzzle that needs guessing.
TOO_HARD = "800000000003600000070090200050007000000045700000100030001000068008500010090000400"


def test_when_no_technique_helps_one_digit_is_given():
    solution = solve(TOO_HARD)
    grid, revealed = TOO_HARD, 0
    while EMPTY in grid:
        hint = find_hint(grid, solution)
        if isinstance(hint, Reveal):
            cell, digit = hint.cell, hint.digit
            revealed += 1
        else:
            (placed,) = hint.steps[-1].placements
            cell, digit = placed.cell, placed.digit
        assert grid[cell] == EMPTY and solution[cell] == digit
        grid = put(grid, cell, digit)
    assert revealed


def test_a_solved_grid_has_no_hint():
    solution = solve(TOO_HARD)
    with pytest.raises(ValueError):
        find_hint(solution, solution)
