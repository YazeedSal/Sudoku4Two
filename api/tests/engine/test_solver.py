import pytest

from engine import count_solutions, solve
from engine.grid import PEERS, UNITS

# Every puzzle here has been checked to have one solution with a separate naive solver.
KNOWN = {
    "classic": (
        "530070000600195000098000060800060003400803001700020006060000280000419005000080079",
        "534678912672195348198342567859761423426853791713924856961537284287419635345286179",
    ),
    "17-clue": (
        "000000010400000000020000000000050407008000300001090000300400200050100000000806000",
        "693784512487512936125963874932651487568247391741398625319475268856129743274836159",
    ),
    "17-clue-2": (
        "000000010400000000020000000000050604008000300001090000300400200050100000000807000",
        "793684512486512937125973846932751684578246391641398725319465278857129463264837159",
    ),
    "17-clue-3": (
        "000000012000035000000600070700000300000400800100000000000120000080000040050000600",
        "673894512912735486845612973798261354526473891134589267469128735287356149351947628",
    ),
    # Built to defeat solvers that try digits in order from the first cell.
    "17-clue-anti-backtracking": (
        "000000000000003085001020000000507000004000100090000000500000073002010000000040009",
        "987654321246173985351928746128537694634892157795461832519286473472319568863745219",
    ),
    "escargot": (
        "100007090030020008009600500005300900010080002600004000300000010040000007007000300",
        "162857493534129678789643521475312986913586742628794135356478219241935867897261354",
    ),
    "inkala": (
        "800000000003600000070090200050007000000045700000100030001000068008500010090000400",
        "812753649943682175675491283154237896369845721287169534521974368438526917796318452",
    ),
}
CLASSIC, CLASSIC_SOLUTION = KNOWN["classic"]
# The classic solution without four cells whose two digits can be swapped.
TWO_SOLUTIONS = "534008912672195348198342567859001423426853791713924856961537284287419635345286179"
EMPTY_GRID = "0" * 81


def assert_valid_solution(puzzle: str, solution: str) -> None:
    assert len(solution) == 81
    for unit in UNITS:
        assert sorted(solution[cell] for cell in unit) == list("123456789")
    assert all(clue in ("0", digit) for clue, digit in zip(puzzle, solution, strict=True))


@pytest.mark.parametrize(("puzzle", "solution"), KNOWN.values(), ids=KNOWN.keys())
def test_known_puzzles(puzzle, solution):
    assert_valid_solution(puzzle, solution)
    assert solve(puzzle) == solution
    assert count_solutions(puzzle) == 1


def test_full_grid():
    assert solve(CLASSIC_SOLUTION) == CLASSIC_SOLUTION
    assert count_solutions(CLASSIC_SOLUTION) == 1


@pytest.mark.parametrize(
    "grid",
    [
        # The last cell of row 1 needs a 9, which its column already has.
        "123456780" + "000000009" + "0" * 63,
        # A digit that clashes with no clue but is not the one in the only solution.
        CLASSIC[:2] + "1" + CLASSIC[3:],
    ],
    ids=["dead-cell", "wrong-guess"],
)
def test_no_solution(grid):
    assert all(grid[i] == "0" or grid[i] != grid[j] for i in range(81) for j in PEERS[i])
    assert solve(grid) is None
    assert count_solutions(grid) == 0


@pytest.mark.parametrize(
    "grid",
    ["11" + "0" * 79, "1" + "0" * 8 + "1" + "0" * 71, "1" + "0" * 9 + "1" + "0" * 70, "5" * 81],
    ids=["row", "column", "box", "full"],
)
def test_conflicting_clues(grid):
    assert solve(grid) is None
    assert count_solutions(grid) == 0


def test_two_solutions():
    assert count_solutions(TWO_SOLUTIONS, limit=10) == 2
    assert_valid_solution(TWO_SOLUTIONS, solve(TWO_SOLUTIONS))


def test_empty_grid():
    assert_valid_solution(EMPTY_GRID, solve(EMPTY_GRID))
    assert count_solutions(EMPTY_GRID) == 2


@pytest.mark.parametrize("limit", [1, 2, 7, 500])
def test_count_stops_at_limit(limit):
    assert count_solutions(EMPTY_GRID, limit=limit) == limit


@pytest.mark.parametrize("limit", [0, -1])
def test_limit_below_one(limit):
    with pytest.raises(ValueError):
        count_solutions(CLASSIC, limit=limit)


@pytest.mark.parametrize(
    "grid",
    [
        "",
        "0" * 80,
        "0" * 82,
        "." * 81,
        "0" * 80 + "a",
        "0" * 80 + " ",
        "0" * 80 + "\u0661",  # ARABIC-INDIC DIGIT ONE: a digit, but not one of 1-9
        "11" + "0" * 78 + "x",  # invalid wins over conflicting
        None,
        b"0" * 81,
    ],
)
def test_invalid_input(grid):
    with pytest.raises(ValueError):
        solve(grid)
    with pytest.raises(ValueError):
        count_solutions(grid)
