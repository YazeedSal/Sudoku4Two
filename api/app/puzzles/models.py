import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

LEVEL_POOL = "level"
"""Numbered solo levels."""
ROOM_POOL = "room"
"""Kept for races, co-op and tournaments. Never listed or startable as a level."""


class Puzzle(Base):
    """A puzzle of the bank. Its solution never leaves the server."""

    __tablename__ = "puzzles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    clues: Mapped[str] = mapped_column(String(81))
    solution: Mapped[str] = mapped_column(String(81))
    difficulty: Mapped[str] = mapped_column(String(6))
    score: Mapped[int]
    hardest_technique: Mapped[str | None] = mapped_column(String(32))
    pool: Mapped[str] = mapped_column(String(5))
    number: Mapped[int | None]
    """The level number within its difficulty. Never changes. Null outside the level pool."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("clues"),
        # Also the index of the level list. Room puzzles have no number, so never collide.
        UniqueConstraint("difficulty", "number", name="uq_puzzles_difficulty_number"),
        CheckConstraint("clues ~ '^[0-9]{81}$'", name="clues_format"),
        CheckConstraint("solution ~ '^[1-9]{81}$'", name="solution_format"),
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard', 'expert')", name="difficulty"),
        CheckConstraint("pool IN ('level', 'room')", name="pool"),
        CheckConstraint("(pool = 'level') = (number IS NOT NULL)", name="levels_are_numbered"),
        CheckConstraint("number >= 1", name="number_positive"),
    )


Index("ix_puzzles_pool_difficulty", Puzzle.pool, Puzzle.difficulty)
