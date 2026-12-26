from app.tournaments import rules
from app.xp import rules as xp


def test_places():
    assert rules.places([(1, 5), (2, 9), (1, 5), (0, None), (0, None)]) == [2, 1, 2, 4, 4]


def test_sequences():
    assert rules.plan("easy", 60) == {"easy": 90}
    assert rules.plan("mix", 10) == {"easy": 6, "medium": 6}
    assert rules.plan("mix", 60) == {"easy": 6, "medium": 8, "hard": 8, "expert": 12}
    assert list(rules.plan("mix", 120)) == ["easy", "medium", "hard", "expert"]


def test_too_fast():
    assert rules.too_fast([("easy", 31_000)] * 5) == []
    assert rules.too_fast([("easy", 20_000)] * 2) == []  # too few to judge an average
    assert rules.too_fast([("easy", 20_000)] * 3)[0]["reason"] == "too_fast"
    assert rules.too_fast([("expert", 30_000)])[0]["reason"] == "puzzle_too_fast"
    assert rules.too_fast([("easy", 10_000)]) == []


def test_too_regular():
    assert rules.too_regular([500] * 79) == []
    assert rules.too_regular([500] * 80)
    assert rules.too_regular([500, 3000] * 80) == []


def test_place_xp():
    assert [xp.place_xp(p, 4) for p in (1, 2, 3)] == [0, 0, 0]
    assert [xp.place_xp(p, 5) for p in (1, 2, 3, 4)] == [30, 20, 12, 0]
    assert [xp.place_xp(p, 10) for p in (1, 2, 3, 4)] == [60, 40, 25, 0]
    assert [xp.place_xp(p, 30) for p in (1, 3, 10, 11)] == [90, 37, 10, 0]
    for difficulty, amount in xp.TOURNAMENT_SOLVE.items():
        assert amount < xp.SOLO[difficulty].base
