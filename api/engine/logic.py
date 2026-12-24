"""Solving the way a person does: from candidates, one named technique at a time.

Nothing here guesses. Each step uses the easiest technique that makes progress and the
search then starts again from the easiest. Every step is recorded in full, so that it
can later be explained to a player.

Internally a position is a list of 81 candidate masks: bit d - 1 is set while digit d
can still go in the cell, and a filled cell has no bits. Placing a digit removes it from
the candidates of the cell's 20 peers.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations

from engine.grid import BOXES, COLUMNS, DIGITS, EMPTY, PEERS, ROWS, SIZE, check_grid
from engine.solver import count_solutions


class Technique(StrEnum):
    """The techniques, listed from the easiest to the hardest. The solver tries them so."""

    NAKED_SINGLE = "naked_single"
    HIDDEN_SINGLE = "hidden_single"
    POINTING = "pointing"
    CLAIMING = "claiming"
    NAKED_PAIR = "naked_pair"
    HIDDEN_PAIR = "hidden_pair"
    NAKED_TRIPLE = "naked_triple"
    HIDDEN_TRIPLE = "hidden_triple"
    X_WING = "x_wing"
    XY_WING = "xy_wing"
    NAKED_QUAD = "naked_quad"
    HIDDEN_QUAD = "hidden_quad"
    SWORDFISH = "swordfish"


class UnitKind(StrEnum):
    ROW = "row"
    COLUMN = "column"
    BOX = "box"


@dataclass(frozen=True)
class Unit:
    kind: UnitKind
    index: int  # 0-8, in the order of ROWS, COLUMNS and BOXES

    @property
    def cells(self) -> tuple[int, ...]:
        return _CELLS_OF[self.kind][self.index]


@dataclass(frozen=True, order=True)
class Candidate:
    """A digit in a cell."""

    cell: int  # 0-80
    digit: str  # "1"-"9"


@dataclass(frozen=True)
class Step:
    """One use of one technique.

    A step has placements (the singles) or eliminations (everything else), never both.
    A placement also removes the digit from the cell's peers; those removals are
    implied and not listed in eliminations.

    cells, digits, pattern, units and target_units describe why the step is valid.
    pattern holds the candidates, as they were before the step, that make up the shape.

    technique      cells                  digits           units -> target_units
    naked single   the cell               its digit        its row, column, box -> none
    hidden single  the cell               the digit        the unit -> none
    pointing       the digit's cells      the digit        the box -> the line
    claiming       the digit's cells      the digit        the line -> the box
    naked subset   the 2, 3 or 4 cells    their digits     the unit -> the same unit
    hidden subset  the 2, 3 or 4 cells    the hidden ones  the unit -> the same unit
    X-Wing, Swordfish
                   the digit's cells in   the digit        base lines -> cover lines
                   the base lines
    XY-Wing        pivot, pincer A,       x, y, z          the unit shared by pivot and A,
                   pincer B                                then by pivot and B -> none

    In an XY-Wing the pivot holds x and y, pincer A holds x and z, pincer B holds y and z,
    and z is removed from cells that see both pincers.
    """

    technique: Technique
    cells: tuple[int, ...]
    digits: tuple[str, ...]
    pattern: tuple[Candidate, ...]
    units: tuple[Unit, ...]
    target_units: tuple[Unit, ...] = ()
    placements: tuple[Candidate, ...] = ()
    eliminations: tuple[Candidate, ...] = ()


@dataclass(frozen=True)
class LogicResult:
    steps: tuple[Step, ...]
    grid: str  # the position reached, the solution if solved
    solved: bool


_CELLS_OF = {UnitKind.ROW: ROWS, UnitKind.COLUMN: COLUMNS, UnitKind.BOX: BOXES}
_ROW_UNITS = tuple(Unit(UnitKind.ROW, i) for i in range(9))
_COLUMN_UNITS = tuple(Unit(UnitKind.COLUMN, i) for i in range(9))
_BOX_UNITS = tuple(Unit(UnitKind.BOX, i) for i in range(9))
_LINES = _ROW_UNITS + _COLUMN_UNITS
# Boxes first: that is where people look first.
_ALL_UNITS = _BOX_UNITS + _LINES
_BOX_OF = tuple(cell // 27 * 3 + cell % 9 // 3 for cell in range(SIZE))
_PEER_SETS = tuple(frozenset(peers) for peers in PEERS)


def _digits(mask: int) -> tuple[str, ...]:
    return tuple(digit for i, digit in enumerate(DIGITS) if mask >> i & 1)


def _union(masks: Iterable[int]) -> int:
    result = 0
    for mask in masks:
        result |= mask
    return result


def _candidates(cands: list[int], cells: Iterable[int], mask: int) -> tuple[Candidate, ...]:
    """The candidates among the given cells and digits, ordered by cell then digit."""
    return tuple(
        Candidate(cell, digit) for cell in sorted(cells) for digit in _digits(cands[cell] & mask)
    )


def _naked_single(cands: list[int]) -> Step | None:
    for cell, mask in enumerate(cands):
        if mask.bit_count() == 1:
            placement = (Candidate(cell, _digits(mask)[0]),)
            return Step(
                Technique.NAKED_SINGLE,
                cells=(cell,),
                digits=_digits(mask),
                pattern=placement,
                units=(_ROW_UNITS[cell // 9], _COLUMN_UNITS[cell % 9], _BOX_UNITS[_BOX_OF[cell]]),
                placements=placement,
            )
    return None


def _hidden_single(cands: list[int]) -> Step | None:
    for unit in _ALL_UNITS:
        cells = unit.cells
        once = twice = 0
        for cell in cells:
            twice |= once & cands[cell]
            once |= cands[cell]
        singles = once & ~twice
        if singles:
            bit = singles & -singles
            cell = next(cell for cell in cells if cands[cell] & bit)
            placement = (Candidate(cell, _digits(bit)[0]),)
            return Step(
                Technique.HIDDEN_SINGLE,
                cells=(cell,),
                digits=_digits(bit),
                pattern=placement,
                units=(unit,),
                placements=placement,
            )
    return None


def _locked(
    cands: list[int],
    technique: Technique,
    bases: tuple[Unit, ...],
    targets: Callable[[list[int]], Iterable[Unit]],
) -> Step | None:
    """A digit whose places in a base unit all lie in one other unit leaves the rest of it."""
    for base in bases:
        for i in range(9):
            bit = 1 << i
            cells = [cell for cell in base.cells if cands[cell] & bit]
            if len(cells) < 2:
                continue
            for target in targets(cells):
                removed = _candidates(cands, set(target.cells) - set(base.cells), bit)
                if removed:
                    return Step(
                        technique,
                        cells=tuple(cells),
                        digits=(DIGITS[i],),
                        pattern=_candidates(cands, cells, bit),
                        units=(base,),
                        target_units=(target,),
                        eliminations=removed,
                    )
    return None


def _lines_through(cells: list[int]) -> list[Unit]:
    lines = []
    if len({cell // 9 for cell in cells}) == 1:
        lines.append(_ROW_UNITS[cells[0] // 9])
    if len({cell % 9 for cell in cells}) == 1:
        lines.append(_COLUMN_UNITS[cells[0] % 9])
    return lines


def _box_around(cells: list[int]) -> list[Unit]:
    return [_BOX_UNITS[_BOX_OF[cells[0]]]] if len({_BOX_OF[cell] for cell in cells}) == 1 else []


def _pointing(cands: list[int]) -> Step | None:
    return _locked(cands, Technique.POINTING, _BOX_UNITS, _lines_through)


def _claiming(cands: list[int]) -> Step | None:
    return _locked(cands, Technique.CLAIMING, _LINES, _box_around)


def _naked_subset(cands: list[int], technique: Technique, size: int) -> Step | None:
    """size cells of a unit that hold only size digits between them."""
    for unit in _ALL_UNITS:
        cells = unit.cells
        small = [cell for cell in cells if 2 <= cands[cell].bit_count() <= size]
        for group in combinations(small, size):
            mask = _union(cands[cell] for cell in group)
            if mask.bit_count() != size:
                continue
            removed = _candidates(cands, set(cells) - set(group), mask)
            if removed:
                return Step(
                    technique,
                    cells=group,
                    digits=_digits(mask),
                    pattern=_candidates(cands, group, mask),
                    units=(unit,),
                    target_units=(unit,),
                    eliminations=removed,
                )
    return None


def _hidden_subset(cands: list[int], technique: Technique, size: int) -> Step | None:
    """size digits that have only size cells of a unit between them."""
    for unit in _ALL_UNITS:
        cells = unit.cells
        # places[i]: bit p set if digit i + 1 can go in the unit's p-th cell.
        places = [
            sum(1 << p for p, cell in enumerate(cells) if cands[cell] >> i & 1) for i in range(9)
        ]
        rare = [i for i in range(9) if 2 <= places[i].bit_count() <= size]
        for group in combinations(rare, size):
            spots = _union(places[i] for i in group)
            if spots.bit_count() != size:
                continue
            chosen = tuple(cell for p, cell in enumerate(cells) if spots >> p & 1)
            mask = sum(1 << i for i in group)
            removed = _candidates(cands, chosen, ~mask)
            if removed:
                return Step(
                    technique,
                    cells=chosen,
                    digits=_digits(mask),
                    pattern=_candidates(cands, chosen, mask),
                    units=(unit,),
                    target_units=(unit,),
                    eliminations=removed,
                )
    return None


def _fish(cands: list[int], technique: Technique, size: int) -> Step | None:
    """size parallel lines where a digit fits only in the same size crossing lines."""
    for i in range(9):
        bit = 1 << i
        for bases, covers in ((_ROW_UNITS, _COLUMN_UNITS), (_COLUMN_UNITS, _ROW_UNITS)):
            # places[b]: bit p set if the digit can go where base line b meets cover line p.
            places = [
                sum(1 << p for p, cell in enumerate(base.cells) if cands[cell] & bit)
                for base in bases
            ]
            thin = [b for b in range(9) if 2 <= places[b].bit_count() <= size]
            for group in combinations(thin, size):
                spots = _union(places[b] for b in group)
                if spots.bit_count() != size:
                    continue
                crossing = tuple(covers[p] for p in range(9) if spots >> p & 1)
                inside = {cell for b in group for cell in bases[b].cells}
                outside = {cell for cover in crossing for cell in cover.cells} - inside
                removed = _candidates(cands, outside, bit)
                if removed:
                    pattern = _candidates(cands, inside, bit)
                    return Step(
                        technique,
                        cells=tuple(candidate.cell for candidate in pattern),
                        digits=(DIGITS[i],),
                        pattern=pattern,
                        units=tuple(bases[b] for b in group),
                        target_units=crossing,
                        eliminations=removed,
                    )
    return None


def _shared_unit(first: int, second: int) -> Unit:
    """A unit holding both cells, which must be peers."""
    if _BOX_OF[first] == _BOX_OF[second]:
        return _BOX_UNITS[_BOX_OF[first]]
    if first // 9 == second // 9:
        return _ROW_UNITS[first // 9]
    return _COLUMN_UNITS[first % 9]


def _xy_wing(cands: list[int]) -> Step | None:
    bivalue = [cell for cell, mask in enumerate(cands) if mask.bit_count() == 2]
    for pivot in bivalue:
        xy = cands[pivot]
        x = xy & -xy
        y = xy ^ x
        wings = [cell for cell in bivalue if cell in _PEER_SETS[pivot]]
        for first in wings:
            z = cands[first] & ~xy
            if not cands[first] & x or cands[first] & y or not z:
                continue
            for second in wings:
                if cands[second] != y | z:
                    continue
                seen = _PEER_SETS[first] & _PEER_SETS[second]
                removed = _candidates(cands, seen, z)
                if removed:
                    cells = (pivot, first, second)
                    return Step(
                        Technique.XY_WING,
                        cells=cells,
                        digits=_digits(x) + _digits(y) + _digits(z),
                        pattern=_candidates(cands, cells, xy | z),
                        units=(_shared_unit(pivot, first), _shared_unit(pivot, second)),
                        eliminations=removed,
                    )
    return None


_FINDERS: dict[Technique, Callable[[list[int]], Step | None]] = {
    Technique.NAKED_SINGLE: _naked_single,
    Technique.HIDDEN_SINGLE: _hidden_single,
    Technique.POINTING: _pointing,
    Technique.CLAIMING: _claiming,
    Technique.NAKED_PAIR: lambda c: _naked_subset(c, Technique.NAKED_PAIR, 2),
    Technique.HIDDEN_PAIR: lambda c: _hidden_subset(c, Technique.HIDDEN_PAIR, 2),
    Technique.NAKED_TRIPLE: lambda c: _naked_subset(c, Technique.NAKED_TRIPLE, 3),
    Technique.HIDDEN_TRIPLE: lambda c: _hidden_subset(c, Technique.HIDDEN_TRIPLE, 3),
    Technique.X_WING: lambda c: _fish(c, Technique.X_WING, 2),
    Technique.XY_WING: _xy_wing,
    Technique.NAKED_QUAD: lambda c: _naked_subset(c, Technique.NAKED_QUAD, 4),
    Technique.HIDDEN_QUAD: lambda c: _hidden_subset(c, Technique.HIDDEN_QUAD, 4),
    Technique.SWORDFISH: lambda c: _fish(c, Technique.SWORDFISH, 3),
}


def _place(cands: list[int], cell: int, digit: str) -> None:
    keep = ~(1 << DIGITS.index(digit))
    cands[cell] = 0
    for peer in PEERS[cell]:
        cands[peer] &= keep


def _run(clues: str) -> LogicResult:
    """solve_logically for a grid already known to have exactly one solution."""
    cands = [(1 << 9) - 1] * SIZE
    values = list(clues)
    for cell, clue in enumerate(clues):
        if clue != EMPTY:
            _place(cands, cell, clue)
    steps = []
    while EMPTY in values:
        for technique in Technique:
            step = _FINDERS[technique](cands)
            if step is not None:
                break
        else:
            break
        for placed in step.placements:
            values[placed.cell] = placed.digit
            _place(cands, placed.cell, placed.digit)
        for removed in step.eliminations:
            cands[removed.cell] &= ~(1 << DIGITS.index(removed.digit))
        steps.append(step)
    return LogicResult(steps=tuple(steps), grid="".join(values), solved=EMPTY not in values)


def solve_logically(clues: str) -> LogicResult:
    """Solve as far as the techniques go, recording every step.

    clues may be a puzzle or any correct position reached while solving one. Candidates
    are worked out from the filled cells alone.

    Raises ValueError if the grid is malformed or does not have exactly one solution.
    """
    check_grid(clues)
    if count_solutions(clues) != 1:
        raise ValueError("puzzle must have exactly one solution")
    return _run(clues)
