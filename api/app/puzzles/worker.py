"""What the generating processes run. It imports only the engine, so they start quickly."""

from engine import GradedPuzzle, generate_graded


def make(seed: int, difficulty: str) -> GradedPuzzle | None:
    return generate_graded(seed, difficulty)
