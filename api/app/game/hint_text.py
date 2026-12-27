"""What a hint says, in words for somebody who does not know the Sudoku terms.

Rows, columns and boxes are counted from 1, boxes from left to right and top to bottom.
Every technique of the engine has a text here: tests/game/test_hint_text.py fails otherwise.
"""

from collections.abc import Callable, Sequence

from app.contract import rest
from engine import Step, Technique, Unit, UnitKind
from engine.hints import Chain, Hint, WrongDigit

NAMES: dict[Technique, str] = {
    Technique.NAKED_SINGLE: "Naked single",
    Technique.HIDDEN_SINGLE: "Hidden single",
    Technique.POINTING: "Pointing",
    Technique.CLAIMING: "Claiming",
    Technique.NAKED_PAIR: "Naked pair",
    Technique.HIDDEN_PAIR: "Hidden pair",
    Technique.NAKED_TRIPLE: "Naked triple",
    Technique.HIDDEN_TRIPLE: "Hidden triple",
    Technique.X_WING: "X-Wing",
    Technique.XY_WING: "XY-Wing",
    Technique.NAKED_QUAD: "Naked quad",
    Technique.HIDDEN_QUAD: "Hidden quad",
    Technique.SWORDFISH: "Swordfish",
}

_NUMBERS = {2: "two", 3: "three", 4: "four"}


def _join(words: Sequence[str]) -> str:
    if len(words) == 1:
        return words[0]
    return f"{', '.join(words[:-1])} and {words[-1]}"


def _cell(cell: int) -> str:
    return f"row {cell // 9 + 1} column {cell % 9 + 1}"


def _unit(unit: Unit) -> str:
    return f"{unit.kind} {unit.index + 1}"


def _units(units: Sequence[Unit]) -> str:
    """ "rows 2 and 7" if they are of one kind, else "box 1 and row 2"."""
    if len(units) > 1 and len({unit.kind for unit in units}) == 1:
        return f"{units[0].kind}s {_join([str(unit.index + 1) for unit in units])}"
    return _join([_unit(unit) for unit in units])


def _capital(text: str) -> str:
    return text[0].upper() + text[1:]


def _naked_single(step: Step, later: bool) -> str:
    cell, digit = _cell(step.cells[0]), step.digits[0]
    if later:
        return (
            f"Counting what the steps before ruled out, {digit} is the only digit left for {cell}."
        )
    return (
        f"The other eight digits are already in the row, column or box of {cell}. "
        f"Only {digit} is left for it."
    )


def _hidden_single(step: Step, later: bool) -> str:
    unit, digit = _unit(step.units[0]), step.digits[0]
    before = "Counting what the steps before ruled out, every" if later else "Every"
    return (
        f"{_capital(unit)} still needs a {digit}. "
        f"{before} other empty cell in it is blocked for {digit}, "
        f"so it can only go in {_cell(step.cells[0])}."
    )


def _pointing(step: Step, later: bool) -> str:
    box, line, digit = _unit(step.units[0]), _unit(step.target_units[0]), step.digits[0]
    return (
        f"In {box}, {digit} can only go in {line}. "
        f"So {line} gets its {digit} inside {box}, "
        f"and no other cell of {line} can be {digit}."
    )


def _claiming(step: Step, later: bool) -> str:
    line, box, digit = _unit(step.units[0]), _unit(step.target_units[0]), step.digits[0]
    return (
        f"In {line}, {digit} can only go inside {box}. "
        f"So {box} gets its {digit} from {line}, "
        f"and no other cell of {box} can be {digit}."
    )


def _naked_subset(step: Step, later: bool) -> str:
    unit, digits = _unit(step.units[0]), _join(step.digits)
    count = _NUMBERS[len(step.cells)]
    cells = _join([_cell(cell) for cell in step.cells])
    return (
        f"In {unit}, the {count} cells {cells} have room only for {digits}. "
        f"They will use up those {count} digits, "
        f"so no other cell in {unit} can take any of them."
    )


def _hidden_subset(step: Step, later: bool) -> str:
    unit, digits = _unit(step.units[0]), _join(step.digits)
    count = _NUMBERS[len(step.cells)]
    cells = _join([_cell(cell) for cell in step.cells])
    return (
        f"In {unit}, the digits {digits} can only go in {cells}. "
        f"Those {count} cells are needed for these {count} digits, "
        f"so they cannot hold any other."
    )


def _fish(step: Step, later: bool) -> str:
    bases, covers = _units(step.units), _units(step.target_units)
    digit, count = step.digits[0], _NUMBERS[len(step.units)]
    kind = f"{step.target_units[0].kind}s"
    return (
        f"In {bases}, {digit} can only go in {covers}. "
        f"Each of those {count} {step.units[0].kind}s needs its own {digit}, "
        f"so together they use up the {digit} of all {count} {kind}: "
        f"no other cell in {covers} can be {digit}."
    )


def _xy_wing(step: Step, later: bool) -> str:
    pivot, first, second = (_cell(cell) for cell in step.cells)
    x, y, z = step.digits
    return (
        f"{_capital(pivot)} is {x} or {y}. "
        f"If it is {x}, {first} must be {z}; if it is {y}, {second} must be {z}. "
        f"One of those two is {z} either way, so a cell that shares a row, column or box "
        f"with both cannot be {z}."
    )


_WHY: dict[Technique, Callable[[Step, bool], str]] = {
    Technique.NAKED_SINGLE: _naked_single,
    Technique.HIDDEN_SINGLE: _hidden_single,
    Technique.POINTING: _pointing,
    Technique.CLAIMING: _claiming,
    Technique.NAKED_PAIR: _naked_subset,
    Technique.HIDDEN_PAIR: _hidden_subset,
    Technique.NAKED_TRIPLE: _naked_subset,
    Technique.HIDDEN_TRIPLE: _hidden_subset,
    Technique.X_WING: _fish,
    Technique.XY_WING: _xy_wing,
    Technique.NAKED_QUAD: _naked_subset,
    Technique.HIDDEN_QUAD: _hidden_subset,
    Technique.SWORDFISH: _fish,
}


def _area(step: Step) -> list[int]:
    """Where to look, without saying which cell it is."""
    if step.technique is Technique.NAKED_SINGLE:
        return sorted(step.units[2].cells)  # the box
    return sorted({cell for unit in step.units for cell in unit.cells})


def _where(step: Step) -> str:
    units = step.units[2:] if step.technique is Technique.NAKED_SINGLE else step.units
    return f"Look at {_units(units)}."


def _action(step: Step) -> str:
    if step.placements:
        placed = step.placements[0]
        return f"Put {placed.digit} in {_cell(placed.cell)}."
    by_digit: dict[str, list[str]] = {}
    for removed in step.eliminations:
        by_digit.setdefault(removed.digit, []).append(_cell(removed.cell))
    parts = [f"{digit} in {_join(cells)}" for digit, cells in sorted(by_digit.items())]
    return f"So rule out {'; '.join(parts)}."


def step_view(step: Step, later: bool) -> rest.HintStep:
    """later: earlier steps of the hint ruled candidates out."""
    placed = step.placements[0] if step.placements else None
    return rest.HintStep(
        technique=step.technique.value,
        name=NAMES[step.technique],
        where=_where(step),
        why=_WHY[step.technique](step, later),
        action=_action(step),
        area=_area(step),
        cells=sorted(set(step.cells)),
        remove=[rest.HintDigit(cell=r.cell, digit=int(r.digit)) for r in step.eliminations],
        place=None if placed is None else rest.HintDigit(cell=placed.cell, digit=int(placed.digit)),
    )


def views(hint: Hint) -> tuple[rest.HintKind, list[rest.HintStep]]:
    if isinstance(hint, Chain):
        return "logic", [step_view(step, i > 0) for i, step in enumerate(hint.steps)]
    cell, digit = hint.cell, int(hint.digit)
    box = cell // 27 * 3 + cell % 9 // 3
    where = f"Look at box {box + 1}."
    area = sorted(Unit(UnitKind.BOX, box).cells)
    plain = {"technique": None, "where": where, "area": area, "cells": [cell], "remove": []}
    if isinstance(hint, WrongDigit):
        step = rest.HintStep(
            **plain,
            name="Wrong digit",
            why=f"The {digit} in {_cell(cell)} is wrong, and nothing can be worked out from it.",
            action="Erase it, then ask again.",
            place=None,
        )
        return "wrong_digit", [step]
    step = rest.HintStep(
        **plain,
        name="No simple step",
        why="The methods known here cannot get further from this board.",
        action=f"Put {digit} in {_cell(cell)}.",
        place=rest.HintDigit(cell=cell, digit=digit),
    )
    return "reveal", [step]
