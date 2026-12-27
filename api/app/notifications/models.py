import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.identity import models as _identity  # noqa: F401  (the users table)
from app.tournaments import models as _tournaments  # noqa: F401  (the tournaments table)


class NotificationPreference(Base):
    """What a player wants to hear about. Without a row: everything."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    invites: Mapped[bool] = mapped_column(default=True, server_default="true")
    tournaments: Mapped[bool] = mapped_column(default=True, server_default="true")


class TournamentReminder(Base):
    """A player was told that a tournament starts, or is about to be. Never twice."""

    __tablename__ = "tournament_reminders"

    tournament_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
