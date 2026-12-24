"""Sudoku solver, puzzle generator and difficulty grader.

Grids are 81-character strings, 0 for empty.
"""

from engine.generator import Puzzle, generate
from engine.grader import Difficulty, Grade, GradedPuzzle, generate_graded, grade
from engine.logic import (
    Candidate,
    LogicResult,
    Step,
    Technique,
    Unit,
    UnitKind,
    solve_logically,
)
from engine.solver import count_solutions, solve

__all__ = [
    "Candidate",
    "Difficulty",
    "Grade",
    "GradedPuzzle",
    "LogicResult",
    "Puzzle",
    "Step",
    "Technique",
    "Unit",
    "UnitKind",
    "count_solutions",
    "generate",
    "generate_graded",
    "grade",
    "solve",
    "solve_logically",
]
