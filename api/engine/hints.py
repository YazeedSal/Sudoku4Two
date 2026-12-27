"""The next thing a player can work out from the digits on the board.

Candidates come from the filled cells alone: a player's notes may be missing or wrong. The
techniques are those of logic.py, easiest first. If the easiest one that helps only rules
candidates out, the search goes on until a digit can be placed, and the steps that digit does
not need are left out. So a hint always ends with a digit to place, and every step before it
is one the placement depends on.

Only the wrong digits of the grid are read from the solution, and a digit when no technique
helps.
"""

from dataclasses import dataclass

from engine.grid import DIGITS, EMPTY, SIZE, check_grid
from engine.logic import _FINDERS, Step, Technique, _place


@dataclass(frozen=True)
class WrongDigit:
    """A digit on the board that is not the solution's. Nothing can be worked out before it."""

    cell: int
    digit: str


@dataclass(frozen=True)
class Reveal:
    """The techniques are stuck, which cannot happen on a puzzle they solve."""

    cell: int
    digit: str


@dataclass(frozen=True)
class Chain:
    steps: tuple[Step, ...]
    """Eliminations, if any are needed, and then one placement."""


type Hint = Chain | WrongDigit | Reveal


def _start(grid: str) -> list[int]:
    cands = [(1 << 9) - 1] * SIZE
    for cell, digit in enumerate(grid):
        if digit != EMPTY:
            _place(cands, cell, digit)
    return cands


def _bits(digits: tuple[str, ...]) -> int:
    return sum(1 << DIGITS.index(digit) for digit in digits)


def justified(cands: list[int], step: Step) -> bool:
    """Whether the step still follows from these candidates."""
    mask = _bits(step.digits)
    match step.technique:
        case Technique.NAKED_SINGLE:
            return cands[step.cells[0]] == mask
        case Technique.HIDDEN_SINGLE:
            places = [cell for cell in step.units[0].cells if cands[cell] & mask]
            return places == list(step.cells)
        case Technique.POINTING | Technique.CLAIMING | Technique.X_WING | Technique.SWORDFISH:
            return all(
                cell in step.cells
                for unit in step.units
                for cell in unit.cells
                if cands[cell] & mask
            )
        case Technique.HIDDEN_PAIR | Technique.HIDDEN_TRIPLE | Technique.HIDDEN_QUAD:
            return all(cell in step.cells for cell in step.units[0].cells if cands[cell] & mask)
        case Technique.NAKED_PAIR | Technique.NAKED_TRIPLE | Technique.NAKED_QUAD:
            return all(cands[cell] and not cands[cell] & ~mask for cell in step.cells)
        case Technique.XY_WING:
            x, y, z = (_bits((digit,)) for digit in step.digits)
            return all(
                cands[cell] and not cands[cell] & ~allowed
                for cell, allowed in zip(step.cells, (x | y, x | z, y | z), strict=True)
            )


def _holds(grid: str, steps: list[Step]) -> bool:
    cands = _start(grid)
    for step in steps:
        if not justified(cands, step):
            return False
        for removed in step.eliminations:
            cands[removed.cell] &= ~_bits((removed.digit,))
    return True


def _needed(grid: str, steps: list[Step]) -> list[Step]:
    """Without the eliminations that the final placement does not depend on."""
    for i in reversed(range(len(steps) - 1)):
        trial = steps[:i] + steps[i + 1 :]
        if _holds(grid, trial):
            steps = trial
    return steps


def find_hint(grid: str, solution: str) -> Hint:
    """The hint for this position. The grid must have an empty or a wrong cell."""
    check_grid(grid)
    for cell, digit in enumerate(grid):
        if digit not in (EMPTY, solution[cell]):
            return WrongDigit(cell, digit)
    cands = _start(grid)
    steps: list[Step] = []
    while True:
        for technique in Technique:
            step = _FINDERS[technique](cands)
            if step is not None:
                break
        else:
            break
        steps.append(step)
        if step.placements:
            return Chain(tuple(_needed(grid, steps)))
        for removed in step.eliminations:
            cands[removed.cell] &= ~_bits((removed.digit,))
    empty = [cell for cell in range(SIZE) if grid[cell] == EMPTY]
    if not empty:
        raise ValueError("the grid is solved")
    cell = min(empty, key=lambda cell: cands[cell].bit_count())
    return Reveal(cell, solution[cell])
