import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.puzzles.models import Puzzle


class SoloGameRow(Base):
    """One player's attempt at one level."""

    __tablename__ = "games"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # A deleted user takes their games with them.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # A puzzle that was played cannot be deleted: history and best times depend on it.
    puzzle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("puzzles.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(9), default="active")
    show_mistakes: Mapped[bool]
    grid: Mapped[str] = mapped_column(String(81))
    notes: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    seq: Mapped[int] = mapped_column(default=0)
    mistakes: Mapped[int] = mapped_column(default=0)
    """Counted in every game, told to the player only if show_mistakes."""
    hints_used: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    hinted_grid: Mapped[str | None] = mapped_column(String(81))
    """The grid of the last hint counted: asking about the same digits again is free."""
    elapsed_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    """Playing time counted up to clock_at."""
    clock_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When time was last counted. Null while the clock stands: paused or over."""
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    client_result_id: Mapped[uuid.UUID | None]
    """Set for a game played offline and sent in afterwards: the device's id for it, so that
    it is counted once. Its times are when it arrived, and its elapsed_ms is 0."""

    puzzle: Mapped[Puzzle] = relationship(lazy="raise")

    __table_args__ = (
        CheckConstraint("status IN ('active', 'finished', 'failed', 'abandoned')", name="status"),
        CheckConstraint("grid ~ '^[0-9]{81}$'", name="grid_format"),
        CheckConstraint("cardinality(notes) = 81", name="notes_length"),
        CheckConstraint("seq >= 0 AND mistakes >= 0 AND elapsed_ms >= 0", name="counters"),
        CheckConstraint("status = 'active' OR clock_at IS NULL", name="clock_stops"),
        CheckConstraint("hints_used >= 0 AND (show_mistakes OR hints_used = 0)", name="hints"),
        CheckConstraint("(status = 'active') = (ended_at IS NULL)", name="ended"),
        CheckConstraint(
            "client_result_id IS NULL OR status = 'finished'", name="offline_is_finished"
        ),
        UniqueConstraint("user_id", "client_result_id", name="uq_games_client_result"),
    )


# At most one active game per player and level.
Index(
    "uq_games_active",
    SoloGameRow.user_id,
    SoloGameRow.puzzle_id,
    unique=True,
    postgresql_where=text("status = 'active'"),
)
# A player's ended games, newest first: their history.
Index(
    "ix_games_history",
    SoloGameRow.user_id,
    SoloGameRow.ended_at,
    SoloGameRow.id,
    postgresql_where=text("status <> 'active'"),
)
# The level list's best times, and finding a deleted user's games.
Index("ix_games_user_id_puzzle_id", SoloGameRow.user_id, SoloGameRow.puzzle_id)


class OfflineLevelRow(Base):
    """A level given to a player to play without a connection."""

    __tablename__ = "offline_levels"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    puzzle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("puzzles.id", ondelete="CASCADE"), primary_key=True
    )
    ticket: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4, unique=True)
    """Given to this player's devices with the level; a result is sent in with it."""
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """The first download. From then on the player may have studied the puzzle."""


class GameMove(Base):
    """An accepted move, kept to answer a resend. Only the latest ones of a game are kept."""

    __tablename__ = "game_moves"

    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), primary_key=True
    )
    move_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    seq: Mapped[int]
    action: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)

    __table_args__ = (UniqueConstraint("game_id", "seq", name="uq_game_moves_game_id_seq"),)
