"""Every technique of the engine can be put into words."""

import random
from typing import get_args

import pytest

from app.contract.rest import HintTechnique
from app.game import hint_text
from engine import Technique
from engine.hints import Reveal, WrongDigit
from engine.logic import _FINDERS


def a_step(technique: Technique):
    rng = random.Random(technique.value)
    while True:
        keep = rng.uniform(0.2, 0.6)
        cands = [sum(1 << i for i in range(9) if rng.random() < keep) for _ in range(81)]
        step = _FINDERS[technique](cands)
        if step is not None:
            return step


def test_no_technique_is_without_a_text():
    assert set(hint_text.NAMES) == set(Technique)
    assert set(hint_text._WHY) == set(Technique)
    assert set(get_args(HintTechnique.__value__)) == {t.value for t in Technique}


@pytest.mark.parametrize("technique", list(Technique))
def test_the_text_names_the_cells_from_one(technique):
    step = a_step(technique)
    for later in (False, True):
        view = hint_text.step_view(step, later)
        assert view.name == hint_text.NAMES[technique]
        assert view.where.startswith("Look at ") and view.where.endswith(".")
        assert view.why[0].isupper() and view.why.endswith(".")
        assert view.why.count(". ") <= 2, "one to three sentences"
        for text in (view.where, view.why, view.action):
            assert not any(f"{kind} 0" in text for kind in ("row", "column", "box"))
        for found in step.placements or step.eliminations:
            assert f"row {found.cell // 9 + 1} column {found.cell % 9 + 1}" in view.action
        assert set(view.cells) <= set(range(81))


def test_a_wrong_digit_and_a_given_digit_read_well():
    kind, (step,) = hint_text.views(WrongDigit(10, "5"))
    assert kind == "wrong_digit"
    assert step.why.startswith("The 5 in row 2 column 2 is wrong")
    assert step.where == "Look at box 1."
    kind, (step,) = hint_text.views(Reveal(80, "3"))
    assert kind == "reveal"
    assert step.action == "Put 3 in row 9 column 9."
