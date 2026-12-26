import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TournamentRow(Base):
    """Whether it is upcoming, running or ended follows from its times."""

    __tablename__ = "tournaments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(7))
    # Null for a public one, and once the host's account is deleted.
    host_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    join_code: Mapped[str | None] = mapped_column(String(6), unique=True)
    difficulty: Mapped[str] = mapped_column(String(6))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the results were stored."""
    public_date: Mapped[date | None] = mapped_column(Date, unique=True)
    """The day a public one belongs to: there is one a day, however often the server starts."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("kind IN ('public', 'private')", name="kind"),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard', 'expert', 'mix')", name="difficulty"
        ),
        CheckConstraint("ends_at > starts_at", name="times"),
        CheckConstraint("(kind = 'public') = (public_date IS NOT NULL)", name="public_has_date"),
        CheckConstraint("(kind = 'private') = (join_code IS NOT NULL)", name="private_has_code"),
    )


Index("ix_tournaments_ends_at", TournamentRow.ends_at)
# What the background task still has to store.
Index(
    "ix_tournaments_unfinished",
    TournamentRow.ends_at,
    postgresql_where=text("finalized_at IS NULL AND cancelled_at IS NULL"),
)


class TournamentPuzzle(Base):
    """The sequence, the same for everyone."""

    __tablename__ = "tournament_puzzles"

    tournament_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    """From 0."""
    puzzle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("puzzles.id", ondelete="RESTRICT"), index=True
    )

    __table_args__ = (
        UniqueConstraint("tournament_id", "puzzle_id", name="uq_tournament_puzzles_puzzle"),
    )


class TournamentEntry(Base):
    """One player of one tournament, and the puzzle they are at."""

    __tablename__ = "tournament_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tournament_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE")
    )
    # A deleted user leaves an anonymous entry, so that nobody else's place changes.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    position: Mapped[int] = mapped_column(default=0)
    """The puzzle they are at, from 0."""
    # The board of that puzzle. All null until it has been sent to the player.
    puzzle_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grid: Mapped[str | None] = mapped_column(String(81))
    notes: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    seq: Mapped[int] = mapped_column(default=0)
    mistakes: Mapped[int] = mapped_column(default=0)
    entry_ms: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)
    """When each digit was entered, after puzzle_started_at."""
    moves: Mapped[int] = mapped_column(default=0)
    """Accepted moves over all puzzles."""
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    skip_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """No skip before this."""
    solved_count: Mapped[int] = mapped_column(default=0)
    last_solve_ms: Mapped[int | None] = mapped_column(BigInteger)
    """From the start of the tournament."""
    review: Mapped[str | None] = mapped_column(String(8))
    """Null: never flagged. pending and rejected results are not counted."""
    flags: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    """The values that led to the flag."""
    final_place: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("tournament_id", "user_id", name="uq_tournament_entries_user"),
        CheckConstraint("review IN ('pending', 'approved', 'rejected')", name="review"),
        CheckConstraint(
            "position >= 0 AND seq >= 0 AND mistakes >= 0 AND solved_count >= 0", name="counters"
        ),
        CheckConstraint(
            "num_nulls(puzzle_started_at, grid, notes) IN (0, 3)", name="board_complete"
        ),
    )


class TournamentSolve(Base):
    """A puzzle a player is done with, solved or skipped. Kept for XP and for the review."""

    __tablename__ = "tournament_solves"

    entry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tournament_entries.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    puzzle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("puzzles.id", ondelete="RESTRICT"), index=True
    )
    skipped: Mapped[bool]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int] = mapped_column(BigInteger)
    mistakes: Mapped[int]
    gaps_ms: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    """Time between one entered digit and the next."""


class TournamentMove(Base):
    """An accepted move, kept to answer a resend. Only the latest ones of a player are kept."""

    __tablename__ = "tournament_moves"

    entry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tournament_entries.id", ondelete="CASCADE"), primary_key=True
    )
    move_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    number: Mapped[int]
    """The player's count of accepted moves."""
    position: Mapped[int]
    seq: Mapped[int]
    action: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    solved: Mapped[bool]
