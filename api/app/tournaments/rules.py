"""Every number of a tournament, and the arithmetic on them. No database, no web, no clock."""

import statistics
from datetime import timedelta
from math import ceil

from app.contract.common import Difficulty

PENALTY = timedelta(seconds=10)
# A player may give up one puzzle, and then not another for this long. It counts for nothing.
SKIP_EVERY = timedelta(minutes=10)
JOIN_CLOSES_BEFORE_END = timedelta(minutes=5)
# A host's "start now" leaves the others this long to notice.
EARLY_START_DELAY = timedelta(seconds=10)
DEFAULT_START_DELAY = timedelta(minutes=15)
SCHEDULE_AHEAD = timedelta(days=7)
# Private tournaments of one host that are upcoming or running.
HOSTED_OPEN_MAX = 3
PRIVATE_PLAYERS_MAX = 100
# Results are stored this long after the end, so that moves that arrived in time are in.
FINALIZE_DELAY = timedelta(seconds=5)
TOP = 20
STANDINGS_CACHE = timedelta(seconds=2)
LISTED_AFTER_END = timedelta(days=7)
MOVES_KEPT = 256
# More entered digits than this on one puzzle are not timed: nobody needs them.
TIMED_ENTRIES_MAX = 500
PUBLIC_MINUTES = 60
PUBLIC_DIFFICULTY = "mix"

# --- The sequence ------------------------------------------------------------

# Seconds a very fast player takes, only to decide how long a sequence has to be.
PACE_SECONDS: dict[Difficulty, int] = {"easy": 40, "medium": 70, "hard": 110, "expert": 170}
# The mix gets harder: this many of each, then expert to the end.
MIX: tuple[tuple[Difficulty, int | None], ...] = (
    ("easy", 6),
    ("medium", 8),
    ("hard", 8),
    ("expert", None),
)


def plan(difficulty: str, minutes: int) -> dict[Difficulty, int]:
    """How many puzzles of each difficulty, in the order they are played."""
    seconds = minutes * 60
    if difficulty != "mix":
        return {difficulty: ceil(seconds / PACE_SECONDS[difficulty])}
    wanted: dict[Difficulty, int] = {}
    for level, most in MIX:
        if seconds <= 0:
            break
        count = ceil(seconds / PACE_SECONDS[level])
        wanted[level] = count if most is None else min(count, most)
        seconds -= wanted[level] * PACE_SECONDS[level]
    return wanted


def shortest_sequence(wanted: int) -> int:
    """With fewer puzzles than this in the bank, the tournament is not made."""
    return min(wanted, max(3, wanted // 3))


# --- Impossible play ---------------------------------------------------------

# Far below what strong players need (an easy grid takes the best about a minute), so that
# a flag means "look at this", never "this player is good".
FAST_SECONDS: dict[Difficulty, int] = {"easy": 30, "medium": 45, "hard": 75, "expert": 100}
# The average is judged only from this many solved puzzles.
FAST_MIN_SOLVES = 3
# One single puzzle below this share of the limit is flagged by itself: it would take
# several digits a second without stopping to think.
FAST_SINGLE_DIVISOR = 3
# People think unevenly: the gaps between their digits spread about as wide as their mean
# (coefficient of variation near 1). A program on a timer is far below 0.2.
REGULAR_MIN_GAPS = 80
REGULAR_MAX_VARIATION = 0.2


def too_fast(solves: list[tuple[Difficulty, int]]) -> list[dict]:
    """solves: (difficulty, milliseconds) of the solved puzzles, in order."""
    found = []
    for index, (difficulty, ms) in enumerate(solves, start=1):
        limit = FAST_SECONDS[difficulty] * 1000 // FAST_SINGLE_DIVISOR
        if ms < limit:
            found.append({"reason": "puzzle_too_fast", "solve": index, "ms": ms, "limit_ms": limit})
            break
    if len(solves) >= FAST_MIN_SOLVES:
        total = sum(ms for _, ms in solves)
        limit = sum(FAST_SECONDS[difficulty] * 1000 for difficulty, _ in solves)
        if total < limit:
            found.append(
                {"reason": "too_fast", "solved": len(solves), "ms": total, "limit_ms": limit}
            )
    return found


def too_regular(gaps: list[int]) -> list[dict]:
    if len(gaps) < REGULAR_MIN_GAPS:
        return []
    mean = statistics.fmean(gaps)
    variation = statistics.pstdev(gaps) / mean if mean else 0.0
    if variation >= REGULAR_MAX_VARIATION:
        return []
    return [
        {
            "reason": "too_regular",
            "gaps": len(gaps),
            "mean_ms": round(mean),
            "variation": round(variation, 3),
            "limit": REGULAR_MAX_VARIATION,
        }
    ]


# --- Places ------------------------------------------------------------------


def places(results: list[tuple[int, int | None]]) -> list[int]:
    """The place of each (solved, last_solve_ms): most solved, then soonest. Ties share."""
    keys = [(-solved, last if last is not None else 0) for solved, last in results]
    first: dict[tuple[int, int], int] = {}
    for place, key in enumerate(sorted(keys), start=1):
        first.setdefault(key, place)
    return [first[key] for key in keys]
