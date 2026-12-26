import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.identity import models as _identity  # noqa: F401  (the users table, for backfill.py)


class XpAward(Base):
    """One gain of one player. Rows are only ever added: the record the totals come from."""

    __tablename__ = "xp_awards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # What was played. The id points into the table that belongs to the kind, so it has no
    # foreign key: "solo" is games.id; races, co-op and tournaments add their own kinds.
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[uuid.UUID]
    reason: Mapped[str] = mapped_column(String(32))
    amount: Mapped[int]
    parts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    """[{"kind", "xp"}], adding up to amount."""
    total_after: Mapped[int] = mapped_column(BigInteger)
    """The player's total once this was added: the levels before and after come from it."""
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """When the game ended."""

    __table_args__ = (
        # Nothing is awarded twice. Also finds a player's awards.
        UniqueConstraint("user_id", "source_kind", "source_id", name="uq_xp_awards_user_id_source"),
        CheckConstraint("amount >= 0 AND total_after >= amount", name="amounts"),
    )


# Rankings of a period (this week): an index-only scan of the period's awards.
Index("ix_xp_awards_earned_at", XpAward.earned_at, postgresql_include=["user_id", "amount"])


class PlayerXp(Base):
    """A player's total, the sum of their awards. Locked while an award is added."""

    __tablename__ = "player_xp"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    total: Mapped[int] = mapped_column(BigInteger, default=0)

    __table_args__ = (CheckConstraint("total >= 0", name="total"),)


# The all-time ranking, read backwards.
Index("ix_player_xp_total", PlayerXp.total, PlayerXp.user_id)
