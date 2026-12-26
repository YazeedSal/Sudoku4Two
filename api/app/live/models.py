"""Live games (race and co-op): the database is the truth about them.

A board (grid, notes, seq, mistakes) belongs to a seat in a race and to the game in co-op.
"""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

OPEN_STATUSES = ("waiting", "countdown", "active")
ENDED_STATUSES = ("finished", "abandoned")


class BoardColumns:
    """Null until the game starts, and always null on the side that has no board."""

    grid: Mapped[str | None] = mapped_column(String(81))
    notes: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    seq: Mapped[int] = mapped_column(default=0)
    mistakes: Mapped[int] = mapped_column(default=0)


class LiveGame(BoardColumns, Base):
    __tablename__ = "live_games"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    mode: Mapped[str] = mapped_column(String(4))
    difficulty: Mapped[str] = mapped_column(String(6))
    join_code: Mapped[str] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(String(9), default="waiting")
    # Chosen when the countdown starts. A puzzle that was played cannot be deleted.
    puzzle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("puzzles.id", ondelete="RESTRICT"), index=True
    )
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    empty_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Since when nobody has been connected. Null while somebody is."""
    entered_by: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    """Co-op: the seat that entered each cell's digit, 0 for none."""
    # Removing a rematch room nobody came to must not remove the game before it.
    rematch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("live_games.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ready_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Quick matches only (null otherwise), also after the start: both ready by then."""

    __table_args__ = (
        CheckConstraint("mode IN ('race', 'coop')", name="mode"),
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard', 'expert')", name="difficulty"),
        CheckConstraint(
            "status IN ('waiting', 'countdown', 'active', 'finished', 'abandoned')", name="status"
        ),
        CheckConstraint("(status = 'waiting') = (starts_at IS NULL)", name="starts"),
        CheckConstraint("(status = 'waiting') = (puzzle_id IS NULL)", name="has_puzzle"),
        CheckConstraint(
            "(status IN ('finished', 'abandoned')) = (ended_at IS NOT NULL)", name="ended"
        ),
        CheckConstraint("seq >= 0 AND mistakes >= 0", name="counters"),
    )


# Codes are unique among open rooms, and are looked up only there.
Index(
    "uq_live_games_open_join_code",
    LiveGame.join_code,
    unique=True,
    postgresql_where=text("status IN ('waiting', 'countdown', 'active')"),
)
# The sweeper reads the open games only.
Index(
    "ix_live_games_open",
    LiveGame.status,
    postgresql_where=text("status IN ('waiting', 'countdown', 'active')"),
)


class LiveSeat(BoardColumns, Base):
    """One of the two places of a game."""

    __tablename__ = "live_seats"

    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("live_games.id", ondelete="CASCADE"), primary_key=True
    )
    seat: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    # A deleted user leaves an anonymous seat: the other player keeps the game and result.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    connection_id: Mapped[uuid.UUID | None]
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    has_connected: Mapped[bool] = mapped_column(default=False)
    ready: Mapped[bool] = mapped_column(default=False)
    departed: Mapped[bool] = mapped_column(default=False)
    """Left on purpose (leave, or co-op give_up)."""
    wants_rematch: Mapped[bool] = mapped_column(default=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Race: no moves before this, after a wrong digit."""
    outcome: Mapped[str | None] = mapped_column(String(9))
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """The game's ended_at once more, so that a player's history can be read from an index."""

    __table_args__ = (
        UniqueConstraint("game_id", "user_id", name="uq_live_seats_game_id_user_id"),
        CheckConstraint("seat IN (1, 2)", name="seat"),
        CheckConstraint("seq >= 0 AND mistakes >= 0", name="counters"),
        CheckConstraint(
            "outcome IN ('won', 'lost', 'solved', 'gave_up', 'abandoned')", name="outcome"
        ),
    )


class LiveMove(Base):
    """An accepted move, kept to answer a resend. Only the latest ones of a board are kept."""

    __tablename__ = "live_moves"

    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("live_games.id", ondelete="CASCADE"), primary_key=True
    )
    seat: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    """Who moved."""
    move_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    board: Mapped[int] = mapped_column(SmallInteger)
    """The seat whose board it was, 0 for the shared one."""
    seq: Mapped[int]
    action: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    mistakes: Mapped[int]
    filled_cells: Mapped[int]

    __table_args__ = (UniqueConstraint("game_id", "board", "seq", name="uq_live_moves_board_seq"),)


# A player's ended games, newest first: their history.
Index(
    "ix_live_seats_history",
    LiveSeat.user_id,
    LiveSeat.ended_at,
    LiveSeat.game_id,
    postgresql_where=text("ended_at IS NOT NULL"),
)
