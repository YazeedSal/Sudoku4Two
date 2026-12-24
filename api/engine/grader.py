"""Difficulty by the hardest technique a person needs, not by the number of clues."""

import random
from dataclasses import dataclass
from enum import StrEnum

from engine.generator import generate
from engine.logic import LogicResult, Technique, _run, solve_logically


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXPERT = "expert"


# The level mapping. A puzzle's level is that of the hardest technique it needs.
#
#   easy    singles only: look at one cell or one unit, no pencil marks to maintain
#   medium  locked candidates and naked pairs: the first pencil-mark reasoning, with
#           patterns that can be seen directly in the marks
#   hard    hidden pairs, triples and X-Wing: patterns buried among other candidates,
#           or one digit followed across two lines
#   expert  XY-Wing, quads and Swordfish: a short chain of logic, or very large patterns
#
# A puzzle these techniques cannot finish is also reported as expert, with
# solved_by_logic False. It would need guessing, so it should not be served.
_LEVELS: dict[Technique, tuple[Difficulty, int]] = {
    # technique: (level, weight in the score)
    Technique.NAKED_SINGLE: (Difficulty.EASY, 1),
    Technique.HIDDEN_SINGLE: (Difficulty.EASY, 2),
    Technique.POINTING: (Difficulty.MEDIUM, 10),
    Technique.CLAIMING: (Difficulty.MEDIUM, 12),
    Technique.NAKED_PAIR: (Difficulty.MEDIUM, 15),
    Technique.HIDDEN_PAIR: (Difficulty.HARD, 20),
    Technique.NAKED_TRIPLE: (Difficulty.HARD, 30),
    Technique.HIDDEN_TRIPLE: (Difficulty.HARD, 40),
    Technique.X_WING: (Difficulty.HARD, 50),
    Technique.XY_WING: (Difficulty.EXPERT, 60),
    Technique.NAKED_QUAD: (Difficulty.EXPERT, 65),
    Technique.HIDDEN_QUAD: (Difficulty.EXPERT, 70),
    Technique.SWORDFISH: (Difficulty.EXPERT, 80),
}
_UNSOLVED_SCORE = 10_000  # puts puzzles logic cannot finish after all others

# How many clues generate_graded asks for, chosen from measurements. Easy keeps many
# clues so that singles are plentiful for beginners. Harder levels turn up more often
# with fewer clues. Targets below 24 gain nothing: generate mostly cannot reach them.
_TARGET_CLUES = {
    Difficulty.EASY: 38,
    Difficulty.MEDIUM: 26,
    Difficulty.HARD: 24,
    Difficulty.EXPERT: 24,
}
DEFAULT_MAX_ATTEMPTS = 1000


@dataclass(frozen=True)
class Grade:
    difficulty: Difficulty
    hardest: Technique | None  # None if no step could be or had to be made
    score: int
    counts: tuple[tuple[Technique, int], ...]  # techniques used, easiest first
    solved_by_logic: bool


@dataclass(frozen=True)
class GradedPuzzle:
    clues: str
    solution: str
    grade: Grade
    seed: int  # the seed given to generate_graded
    attempts: int  # puzzles generated, including this one


def _grade_of(result: LogicResult) -> Grade:
    used = [step.technique for step in result.steps]
    counts = tuple((t, used.count(t)) for t in Technique if t in used)
    hardest = counts[-1][0] if counts else None
    score = sum(_LEVELS[technique][1] * count for technique, count in counts)
    if not result.solved:
        difficulty = Difficulty.EXPERT
        score += _UNSOLVED_SCORE
    else:
        difficulty = _LEVELS[hardest][0] if hardest else Difficulty.EASY
    return Grade(difficulty, hardest, score, counts, result.solved)


def grade(clues: str) -> Grade:
    """How hard a puzzle is.

    difficulty, hardest and solved_by_logic do not change if the grid is transposed or
    its digits are relabelled. counts and score can: there is often more than one step
    to take, the solver takes the first it finds, and that changes which others are
    needed afterwards. score orders puzzles inside a level; it is not an exact measure.

    Raises ValueError if the grid is malformed or does not have exactly one solution.
    """
    return _grade_of(solve_logically(clues))


def generate_graded(
    seed: int, difficulty: str, max_attempts: int = DEFAULT_MAX_ATTEMPTS
) -> GradedPuzzle | None:
    """A puzzle of exactly this level that logic solves, or None if attempts run out.

    The same arguments give the same result, for one version of this code and of Python.

    Raises ValueError for an unknown difficulty or max_attempts below 1.
    """
    level = Difficulty(difficulty)
    if max_attempts < 1:
        raise ValueError(f"max_attempts must be at least 1, got {max_attempts}")
    seeds = random.Random(f"graded:{level}:{seed}")
    for attempt in range(1, max_attempts + 1):
        puzzle = generate(seeds.getrandbits(64), _TARGET_CLUES[level])
        result = _run(puzzle.clues)  # generate guarantees a single solution
        found = _grade_of(result)
        if found.solved_by_logic and found.difficulty == level:
            return GradedPuzzle(puzzle.clues, puzzle.solution, found, seed, attempt)
    return None
