import dataclasses
import random

import pytest

from engine import (
    Difficulty,
    Technique,
    count_solutions,
    generate,
    generate_graded,
    grade,
    solve,
    solve_logically,
)
from engine.grid import DIGITS, PEERS

# Made by generate; test_known_levels checks that each has exactly one solution.
KNOWN = {
    # name: (clues, difficulty, hardest technique)
    "easy": (
        "908501002000000905230700086180003060000060001623175090500304708370050000802907003",
        "easy",
        "naked_single",
    ),
    "medium-claiming": (
        "068000100000800002200000006370010000021700060000400000050008009000260853090500010",
        "medium",
        "claiming",
    ),
    "medium-pointing": (
        "000708006000000000400930200007600105000000090000020308806002900050104002200000063",
        "medium",
        "pointing",
    ),
    "hard-hidden-pair": (
        "000020000050080000900001007090340005702900060000000300000090003200406051000100040",
        "hard",
        "hidden_pair",
    ),
    "hard-naked-triple": (
        "002000700005001008600008050003000005460050090020004000800425030200070601000080000",
        "hard",
        "naked_triple",
    ),
    "hard-hidden-triple": (
        "605000000000009000300020504007060002400007900020100006000000700000301065000506001",
        "hard",
        "hidden_triple",
    ),
    "hard-x-wing": (
        "060015400090000600001030007017800060000003700029001080000000042400000000000720500",
        "hard",
        "x_wing",
    ),
    "expert-xy-wing": (
        "040070001010000028005300000000100967000040000509200080004000200320900000008007000",
        "expert",
        "xy_wing",
    ),
    "expert-naked-quad": (
        "601000000300000800094000020020058009930470005000060700000006000000000040017305600",
        "expert",
        "naked_quad",
    ),
    "expert-swordfish": (
        "204000100963000000000003029000050200000000000610000005190020500030690070040507030",
        "expert",
        "swordfish",
    ),
}
# A well known puzzle that needs far more than the listed techniques.
BEYOND = "800000000003600000070090200050007000000045700000100030001000068008500010090000400"


def assert_steps_are_true(clues: str, solution: str) -> None:
    """Replay the steps: none may contradict the solution, and each must change something."""
    result = solve_logically(clues)
    candidates = [set(DIGITS) for _ in clues]
    values = list(clues)

    def place(cell: int, digit: str) -> None:
        values[cell] = digit
        candidates[cell] = set()
        for peer in PEERS[cell]:
            candidates[peer].discard(digit)

    for cell, clue in enumerate(clues):
        if clue != "0":
            place(cell, clue)
    for step in result.steps:
        assert bool(step.placements) != bool(step.eliminations), step
        assert step.units and step.digits and step.cells
        assert all(c.digit in candidates[c.cell] for c in step.pattern), step
        for placed in step.placements:
            assert placed.digit == solution[placed.cell], step
            assert placed.digit in candidates[placed.cell], step
            place(placed.cell, placed.digit)
        for removed in step.eliminations:
            assert removed.digit != solution[removed.cell], step
            assert removed.digit in candidates[removed.cell], step
            candidates[removed.cell].discard(removed.digit)
    assert "".join(values) == result.grid
    assert result.solved == (result.grid == solution)


@pytest.mark.parametrize("target", [24, 30])
def test_steps_never_contradict_the_solution(target):
    for seed in range(120):
        puzzle = generate(seed, target)
        assert_steps_are_true(puzzle.clues, puzzle.solution)


@pytest.mark.parametrize("clues", [k[0] for k in KNOWN.values()] + [BEYOND], ids=[*KNOWN, "beyond"])
def test_steps_are_true_for_rare_techniques(clues):
    assert_steps_are_true(clues, solve(clues))


@pytest.mark.parametrize(("clues", "difficulty", "hardest"), KNOWN.values(), ids=KNOWN.keys())
def test_known_levels(clues, difficulty, hardest):
    assert count_solutions(clues) == 1
    result = grade(clues)
    assert (result.difficulty, result.hardest, result.solved_by_logic) == (
        difficulty,
        hardest,
        True,
    )
    counts = dict(result.counts)
    assert list(counts) == [t for t in Technique if t in counts]
    assert list(counts)[-1] == hardest
    assert sum(counts.values()) == len(solve_logically(clues).steps)
    assert grade(clues) == result


def test_score_orders_by_work():
    assert grade(KNOWN["easy"][0]).score < grade(KNOWN["expert-swordfish"][0]).score


def test_beyond_the_techniques():
    assert count_solutions(BEYOND) == 1
    result = grade(BEYOND)
    assert result.difficulty == Difficulty.EXPERT
    assert not result.solved_by_logic
    assert result.score > grade(KNOWN["expert-swordfish"][0]).score
    assert not solve_logically(BEYOND).solved


def test_already_solved():
    solution = generate(5).solution
    result = grade(solution)
    assert (result.difficulty, result.hardest, result.score, result.counts) == ("easy", None, 0, ())
    assert result.solved_by_logic


@pytest.mark.parametrize(
    "clues",
    ["", "0" * 80, "." * 81, None, "0" * 81, "11" + "0" * 79, "123456780000000009" + "0" * 63],
    ids=["empty", "short", "dots", "none", "many-solutions", "conflict", "no-solution"],
)
def test_bad_input(clues):
    with pytest.raises(ValueError):
        grade(clues)
    with pytest.raises(ValueError):
        solve_logically(clues)


def test_records_are_immutable():
    step = solve_logically(KNOWN["easy"][0]).steps[0]
    for record, field in [
        (step, "digits"),
        (step.placements[0], "digit"),
        (step.units[0], "index"),
        (grade(KNOWN["easy"][0]), "score"),
    ]:
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(record, field, None)
    hash(step)
    hash(grade(KNOWN["easy"][0]))


def transpose(grid: str) -> str:
    return "".join(grid[column * 9 + row] for row in range(9) for column in range(9))


def test_level_survives_transposing_and_relabelling():
    rng = random.Random(7)
    clue_sets = [k[0] for k in KNOWN.values()] + [generate(seed, 24).clues for seed in range(40)]
    for clues in clue_sets:
        digits = "".join(rng.sample(DIGITS, 9))
        relabelled = clues.translate(str.maketrans(DIGITS, digits))
        expected = grade(clues)
        for other in (transpose(clues), relabelled, transpose(relabelled)):
            result = grade(other)
            assert (result.difficulty, result.hardest, result.solved_by_logic) == (
                expected.difficulty,
                expected.hardest,
                expected.solved_by_logic,
            ), other


@pytest.mark.parametrize("level", list(Difficulty))
def test_generate_graded(level):
    seed = 14  # needs few attempts at every level, which keeps this quick
    found = generate_graded(seed, level.value)
    assert found.seed == seed
    assert found.attempts >= 1
    assert count_solutions(found.clues) == 1
    assert solve(found.clues) == found.solution
    assert found.grade == grade(found.clues)
    assert found.grade.difficulty == level
    assert found.grade.solved_by_logic
    assert generate_graded(seed, level) == found
    # The attempt that succeeded is the last one needed.
    assert generate_graded(seed, level, max_attempts=found.attempts) == found
    if found.attempts > 1:
        assert generate_graded(seed, level, max_attempts=found.attempts - 1) is None


def test_generate_graded_seeds_differ():
    assert len({generate_graded(seed, "easy").clues for seed in range(10)}) == 10


@pytest.mark.parametrize(("level", "attempts"), [("impossible", 5), ("easy", 0)])
def test_generate_graded_bad_arguments(level, attempts):
    with pytest.raises(ValueError):
        generate_graded(1, level, max_attempts=attempts)
