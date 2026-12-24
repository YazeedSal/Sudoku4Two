"""Puzzles with exactly one solution, reproducible from a seed."""

import random
from dataclasses import dataclass

from engine.grid import DIGITS, EMPTY, SIZE
from engine.solver import _load, _search, _to_grid

MIN_CLUES = 17  # no puzzle with fewer clues has a single solution
MAX_CLUES = SIZE


@dataclass(frozen=True)
class Puzzle:
    clues: str
    solution: str


def generate(seed: int, target_clues: int = 30) -> Puzzle:
    """A puzzle with exactly one solution.

    target_clues is a goal, not a promise. Clues are removed from a random full grid
    in random order, keeping each removal only if the solution stays unique, until
    target_clues are left or none of the rest can be removed. The result can therefore
    have more clues than asked for (usual for targets below about 24), never fewer.

    The same seed and target give the same puzzle in any process. That holds for one
    version of this code and of Python, so store puzzles that must be kept instead of
    regenerating them. Seeds n and -n give the same puzzle, as in random.Random.

    Raises ValueError if target_clues is outside 17..81.
    """
    if not MIN_CLUES <= target_clues <= MAX_CLUES:
        raise ValueError(f"target_clues must be in {MIN_CLUES}..{MAX_CLUES}, got {target_clues}")
    rng = random.Random(seed)
    solution = _to_grid(next(_search(_load(EMPTY * SIZE), rng.shuffle)))

    clues = list(solution)
    remaining = SIZE
    cells = list(range(SIZE))
    rng.shuffle(cells)
    # One pass is enough: a clue that cannot be removed now cannot be removed later,
    # because removing other clues only adds solutions.
    for cell in cells:
        if remaining == target_clues:
            break
        clues[cell] = EMPTY
        if _has_other_solution("".join(clues), cell, solution[cell]):
            clues[cell] = solution[cell]
        else:
            remaining -= 1
    return Puzzle(clues="".join(clues), solution=solution)


def _has_other_solution(grid: str, cell: int, digit: str) -> bool:
    """Whether grid has a solution with something other than digit in cell.

    Given that grid plus that digit has one solution, this decides whether grid does,
    and is cheaper than counting to two.
    """
    state = _load(grid)
    state.boards[DIGITS.index(digit)] &= ~(1 << cell)
    return next(_search(state), None) is not None
