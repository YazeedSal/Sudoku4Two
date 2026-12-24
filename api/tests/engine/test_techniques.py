"""One hand-made candidate position per technique.

Each starts with every digit possible in every cell and then narrows just enough to
form the pattern, so the expected result can be checked by eye. Cells are numbered
row * 9 + column, both from 0.
"""

import pytest

from engine import Candidate, Technique, Unit, UnitKind
from engine.logic import _FINDERS

ROW_0 = Unit(UnitKind.ROW, 0)
BOX_0 = Unit(UnitKind.BOX, 0)
ALL = 0b111111111


def mask(digits: str) -> int:
    return sum(1 << int(d) - 1 for d in digits)


def board() -> list[int]:
    return [ALL] * 81


def only(cands: list[int], cell: int, digits: str) -> None:
    cands[cell] = mask(digits)


def remove(cands: list[int], cells, digits: str) -> None:
    for cell in cells:
        cands[cell] &= ~mask(digits)


def cell(row: int, column: int) -> int:
    return row * 9 + column


def row(r: int, columns=range(9)) -> list[int]:
    return [cell(r, c) for c in columns]


def column(c: int, rows=range(9)) -> list[int]:
    return [cell(r, c) for r in rows]


def others(*excluded: int) -> list[int]:
    return [i for i in range(9) if i not in excluded]


def candidates(cells, digits: str) -> set[Candidate]:
    return {Candidate(c, d) for c in cells for d in digits}


def find(technique: Technique, cands: list[int]):
    return _FINDERS[technique](cands)


def check_eliminations(technique, cands, cells, digits, expected, units, targets):
    step = find(technique, cands)
    assert step.technique == technique
    assert set(step.cells) == set(cells)
    assert step.digits == tuple(digits)
    assert step.units == units
    assert step.target_units == targets
    assert set(step.eliminations) == expected
    assert len(step.eliminations) == len(expected)
    assert step.placements == ()
    assert {c.cell for c in step.pattern} == set(cells)
    assert {c.digit for c in step.pattern} <= set(digits)


def test_every_technique_has_a_finder():
    assert list(_FINDERS) == list(Technique)


@pytest.mark.parametrize("technique", list(Technique))
def test_nothing_to_find_on_an_open_board(technique):
    assert find(technique, board()) is None


def test_naked_single():
    cands = board()
    only(cands, 40, "5")
    step = find(Technique.NAKED_SINGLE, cands)
    assert step.placements == (Candidate(40, "5"),)
    assert step.eliminations == ()
    assert step.units == (
        Unit(UnitKind.ROW, 4),
        Unit(UnitKind.COLUMN, 4),
        Unit(UnitKind.BOX, 4),
    )


def test_hidden_single():
    cands = board()
    remove(cands, [30, 31, 32, 39, 41, 48, 49, 50], "7")  # the centre box without cell 40
    step = find(Technique.HIDDEN_SINGLE, cands)
    assert step.placements == (Candidate(40, "7"),)
    assert step.units == (Unit(UnitKind.BOX, 4),)


def test_pointing():
    cands = board()
    remove(cands, [2, 9, 10, 11, 18, 19, 20], "4")  # box 0 has its 4 in cell 0 or 1
    check_eliminations(
        Technique.POINTING,
        cands,
        cells=(0, 1),
        digits="4",
        expected=candidates(row(0, range(3, 9)), "4"),
        units=(BOX_0,),
        targets=(ROW_0,),
    )


def test_claiming():
    cands = board()
    remove(cands, row(0, range(2, 9)), "4")  # row 0 has its 4 in cell 0 or 1
    check_eliminations(
        Technique.CLAIMING,
        cands,
        cells=(0, 1),
        digits="4",
        expected=candidates([9, 10, 11, 18, 19, 20], "4"),
        units=(ROW_0,),
        targets=(BOX_0,),
    )


@pytest.mark.parametrize(
    ("technique", "contents"),
    [
        (Technique.NAKED_PAIR, {0: "12", 4: "12"}),
        (Technique.NAKED_TRIPLE, {0: "12", 4: "23", 8: "13"}),
        (Technique.NAKED_QUAD, {0: "12", 1: "23", 4: "34", 8: "14"}),
    ],
)
def test_naked_subsets(technique, contents):
    cands = board()
    for at, digits in contents.items():
        only(cands, at, digits)
    digits = "".join(sorted(set("".join(contents.values()))))
    check_eliminations(
        technique,
        cands,
        cells=tuple(contents),
        digits=digits,
        expected=candidates(set(row(0)) - set(contents), digits),
        units=(ROW_0,),
        targets=(ROW_0,),
    )


@pytest.mark.parametrize(
    ("technique", "cells", "digits"),
    [
        (Technique.HIDDEN_PAIR, (0, 4), "12"),
        (Technique.HIDDEN_TRIPLE, (0, 4, 8), "123"),
        (Technique.HIDDEN_QUAD, (0, 1, 4, 8), "1234"),
    ],
)
def test_hidden_subsets(technique, cells, digits):
    cands = board()
    remove(cands, set(row(0)) - set(cells), digits)
    check_eliminations(
        technique,
        cands,
        cells=cells,
        digits=digits,
        expected=candidates(cells, "".join(d for d in "123456789" if d not in digits)),
        units=(ROW_0,),
        targets=(ROW_0,),
    )


@pytest.mark.parametrize("flipped", [False, True], ids=["rows", "columns"])
def test_x_wing(flipped):
    def at(r, c):
        return cell(c, r) if flipped else cell(r, c)

    base, cover = UnitKind.ROW, UnitKind.COLUMN
    if flipped:
        base, cover = cover, base
    cands = board()
    for r in (0, 4):
        remove(cands, [at(r, c) for c in others(1, 7)], "5")
    check_eliminations(
        Technique.X_WING,
        cands,
        cells=[at(r, c) for r in (0, 4) for c in (1, 7)],
        digits="5",
        expected=candidates([at(r, c) for r in others(0, 4) for c in (1, 7)], "5"),
        units=(Unit(base, 0), Unit(base, 4)),
        targets=(Unit(cover, 1), Unit(cover, 7)),
    )


@pytest.mark.parametrize("second_row", [(1, 7, 8), (1, 6)], ids=["third-place", "shifted"])
def test_not_an_x_wing(second_row):
    cands = board()
    remove(cands, row(0, others(1, 7)), "5")
    remove(cands, row(4, others(*second_row)), "5")
    assert find(Technique.X_WING, cands) is None


def swordfish_board(columns_by_row: dict[int, tuple[int, ...]]) -> list[int]:
    cands = board()
    for r, columns in columns_by_row.items():
        remove(cands, row(r, others(*columns)), "5")
    return cands


def test_swordfish():
    cands = swordfish_board({0: (1, 4), 4: (4, 7), 8: (1, 7)})
    assert find(Technique.X_WING, cands) is None
    check_eliminations(
        Technique.SWORDFISH,
        cands,
        cells=(cell(0, 1), cell(0, 4), cell(4, 4), cell(4, 7), cell(8, 1), cell(8, 7)),
        digits="5",
        expected=candidates([c for k in (1, 4, 7) for c in column(k, others(0, 4, 8))], "5"),
        units=tuple(Unit(UnitKind.ROW, r) for r in (0, 4, 8)),
        targets=tuple(Unit(UnitKind.COLUMN, c) for c in (1, 4, 7)),
    )


def test_not_a_swordfish():
    # The three rows use four columns between them.
    assert find(Technique.SWORDFISH, swordfish_board({0: (1, 4), 4: (4, 7), 8: (1, 8)})) is None


def xy_wing_board(pivot: str, first: str, second: str, second_cell: int = 36) -> list[int]:
    cands = board()
    only(cands, 0, pivot)
    only(cands, 4, first)
    only(cands, second_cell, second)
    return cands


def test_xy_wing():
    step = find(Technique.XY_WING, xy_wing_board("12", "13", "23"))
    assert step.cells == (0, 4, 36)
    assert step.digits == ("1", "2", "3")
    assert set(step.pattern) == {
        *candidates([0], "12"),
        *candidates([4], "13"),
        *candidates([36], "23"),
    }
    assert step.units == (ROW_0, Unit(UnitKind.COLUMN, 0))
    assert step.target_units == ()
    assert step.eliminations == (Candidate(40, "3"),)  # sees both pincers


@pytest.mark.parametrize(
    "cands",
    [
        xy_wing_board("12", "13", "24"),  # the pincers share no third digit
        xy_wing_board("12", "13", "13"),  # both pincers go with the same pivot digit
        xy_wing_board("12", "13", "23", second_cell=37),  # a pincer out of the pivot's sight
        xy_wing_board("123", "13", "23"),  # the pivot has three candidates
    ],
    ids=["no-shared-z", "same-side", "unseen", "pivot-not-bivalue"],
)
def test_not_an_xy_wing(cands):
    assert find(Technique.XY_WING, cands) is None
