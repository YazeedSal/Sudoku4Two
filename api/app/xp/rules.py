"""Every XP number, and the arithmetic on them. No database, no web, no clock.

How the numbers fit together. A first clean solve (solved + no mistakes) gives
easy 25, medium 45, hard 75, expert 125. Going from player level n to n + 1 takes
50 + 25 * (n - 1) XP: the first levels come after a game or two, later ones ever more
slowly, and there is no last level. In first clean solves, counted from nothing:

    level   XP     easy  medium  hard  expert
        2     50      2       2     1       1
        5    350     14       8     5       3
       10   1350     54      30    18      11
       20   5225    209     117    70      42

The speed bonus is on top and small, since a time can be prepared: a puzzle can be studied
before it is played again, or while paused. It is only for the first attempt at a level.
Downloading a level for offline play counts as an attempt: no speed bonus on it afterwards.
A game played offline gives the base only (or what a repeat gives).
A game with a hint still gives the base, but neither the bonus for speed nor the one for
no mistakes. A level that was solved before gives a twentieth of the base and no bonus, so that new
levels are always the better way. Failed and abandoned games give nothing.

Races and co-op (live_parts) are counted from the same base:

                              easy  medium  hard  expert
    race, grid completed first  25      43    75     125   solved + won
    race, the other was first    8      14    24      40   raced
    race, the other gave up     10      17    30      50   forfeit
    co-op, grid solved          15      26    45      75   coop

- Except for completing a race, a player must have had a real part: the right digits in a
  quarter of the cells that were empty. So nobody earns by only being there, and a race
  given up at once earns its winner nothing. Who gives up or leaves gets nothing.
- A puzzle the player completed before counts as a repeat, as in solo.
- After FULL_GAMES_PER_DAY games with the same person on one UTC day, further ones give a
  quarter (same_partner). Two accounts cannot farm each other quickly.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import isqrt
from typing import Literal

from app.contract.common import Difficulty

type PartKind = Literal[
    "solved",
    "repeat",
    "no_mistakes",
    "speed",
    "won",
    "raced",
    "forfeit",
    "coop",
    "same_partner",
    "place",
]
type LiveResult = Literal["win", "forfeit_win", "loss", "coop"]


@dataclass(frozen=True)
class Part:
    kind: PartKind
    xp: int


@dataclass(frozen=True)
class DifficultyXp:
    base: int
    no_mistakes: int
    speed: int
    speed_limit_ms: int
    """A first attempt solved in at most this playing time gets the speed bonus."""


MINUTE = 60_000
SOLO: dict[Difficulty, DifficultyXp] = {
    "easy": DifficultyXp(20, 5, 4, 5 * MINUTE),
    "medium": DifficultyXp(35, 10, 7, 8 * MINUTE),
    "hard": DifficultyXp(60, 15, 12, 12 * MINUTE),
    "expert": DifficultyXp(100, 25, 20, 20 * MINUTE),
}
REPEAT_DIVISOR = 20

# Games played offline that are taken in on one UTC day. Further ones are refused until the
# next day; the device keeps them and sends them then. Far below what can be played online.
OFFLINE_GAMES_PER_DAY = 30

# A tournament pays each puzzle solved at half the solo base, and repeat for one the player
# had solved in a tournament before. The places add a bonus that grows with the field:
# real participants are accounts, not guests, that solved something and are not under review.
# Fewer than PLACE_FIELD of them earn no bonus, so two accounts cannot farm one another.
TOURNAMENT_SOLVE: dict[Difficulty, int] = {"easy": 10, "medium": 17, "hard": 30, "expert": 50}
PLACE_FIELD = 5
PLACE_FULL_FIELD = 10
PLACE_BIG_FIELD = 30
PLACE_XP = {1: 60, 2: 40, 3: 25}
BIG_FIELD_TOP = 10
BIG_FIELD_XP = 10


def place_xp(place: int, participants: int) -> int:
    """Half below PLACE_FULL_FIELD; from PLACE_BIG_FIELD half more, and the top 10 get some."""
    if participants < PLACE_FIELD:
        return 0
    base = PLACE_XP.get(place, 0)
    if participants < PLACE_FULL_FIELD:
        return base // 2
    if participants < PLACE_BIG_FIELD:
        return base
    if base:
        return base * 3 // 2
    return BIG_FIELD_XP if place <= BIG_FIELD_TOP else 0


def tournament_parts(
    solves: list[tuple[Difficulty, bool]], *, place: int, participants: int
) -> list[Part]:
    """solves: (difficulty, solved before) of every puzzle solved."""
    new = sum(TOURNAMENT_SOLVE[d] for d, repeat in solves if not repeat)
    again = sum(SOLO[d].base // REPEAT_DIVISOR for d, repeat in solves if repeat)
    found = [
        Part("solved", new),
        Part("repeat", again),
        Part("place", place_xp(place, participants)),
    ]
    return [part for part in found if part.xp]


# Level n to n + 1 takes FIRST_STEP + STEP_GROWTH * (n - 1) XP.
FIRST_STEP = 50
STEP_GROWTH = 25


def solo_parts(
    difficulty: Difficulty,
    *,
    mistakes: int,
    elapsed_ms: int,
    repeat: bool,
    first_attempt: bool,
    hints: int = 0,
    offline: bool = False,
) -> list[Part]:
    """What a solved solo game gives."""
    numbers = SOLO[difficulty]
    if repeat:
        return [Part("repeat", numbers.base // REPEAT_DIVISOR)]
    parts = [Part("solved", numbers.base)]
    # An offline game's time and mistakes are only the device's word.
    if hints or offline:
        return parts
    if mistakes == 0:
        parts.append(Part("no_mistakes", numbers.no_mistakes))
    if first_attempt and elapsed_ms <= numbers.speed_limit_ms:
        parts.append(Part("speed", numbers.speed))
    return parts


# Shares of the solo base, as (multiply, divide).
RACE_WON_BONUS = (1, 4)
RACE_LOST = (2, 5)
RACE_FORFEIT_WIN = (1, 2)
COOP_SOLVED = (3, 4)
# A real part: at least one in this many of the empty cells.
REAL_PART_DIVISOR = 4
FULL_GAMES_PER_DAY = 5
SAME_PARTNER_DIVISOR = 4


def live_parts(
    difficulty: Difficulty,
    result: LiveResult,
    *,
    correct: int,
    empties: int,
    repeat: bool,
    earlier_today: int,
) -> list[Part]:
    """What a finished race or co-op game gives one of its players; nothing is an empty list.

    `correct` counts the empty cells that hold the right digit entered by this player,
    `earlier_today` the games already finished with the same partner today.
    """
    if result != "win" and correct * REAL_PART_DIVISOR < empties:
        return []
    base = SOLO[difficulty].base

    def share(fraction: tuple[int, int]) -> int:
        return base * fraction[0] // fraction[1]

    if repeat:
        parts = [Part("repeat", base // REPEAT_DIVISOR)]
    elif result == "win":
        parts = [Part("solved", base), Part("won", share(RACE_WON_BONUS))]
    elif result == "loss":
        parts = [Part("raced", share(RACE_LOST))]
    elif result == "forfeit_win":
        parts = [Part("forfeit", share(RACE_FORFEIT_WIN))]
    else:
        parts = [Part("coop", share(COOP_SOLVED))]
    if earlier_today >= FULL_GAMES_PER_DAY:
        total = sum(part.xp for part in parts)
        parts = [Part("same_partner", total // SAME_PARTNER_DIVISOR)]
    return parts


def week_of(moment: datetime) -> date:
    """The Monday (UTC) of the week a moment is in: what the weekly ranking goes by."""
    day = moment.astimezone(UTC).date()
    return day - timedelta(days=day.weekday())


def xp_for_level(level: int) -> int:
    """The total XP at which a player level starts. Level 1 starts at 0."""
    steps = level - 1
    return FIRST_STEP * steps + STEP_GROWTH * steps * (steps - 1) // 2


def level_for(total: int) -> int:
    """The inverse of xp_for_level, in integers, so that no boundary is rounded wrong."""
    b = 2 * FIRST_STEP - STEP_GROWTH
    return 1 + (isqrt(b * b + 8 * STEP_GROWTH * total) - b) // (2 * STEP_GROWTH)
