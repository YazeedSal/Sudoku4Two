"""What players are to each other. Everything goes with a deleted account (ON DELETE CASCADE)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.identity import models as _identity  # noqa: F401  (the users table)


def _user(**kwargs) -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **kwargs)


class Relation(Base):
    """A friend request or a friendship: at most one row for a pair of players.

    The primary key with the lower id first is what rules out duplicates, requests in both
    directions and requests to oneself, whatever happens at the same moment.
    """

    __tablename__ = "friend_relations"

    user_low: Mapped[uuid.UUID] = _user(primary_key=True)
    user_high: Mapped[uuid.UUID] = _user(primary_key=True, index=True)
    status: Mapped[str] = mapped_column(String(9))
    requested_by: Mapped[uuid.UUID]
    declined: Mapped[bool]
    """A request its receiver is not shown: declined, or from somebody they blocked. Its
    sender still sees it as waiting."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("user_low < user_high", name="pair"),
        CheckConstraint("status IN ('requested', 'friends')", name="status"),
        CheckConstraint("requested_by IN (user_low, user_high)", name="requester"),
        CheckConstraint("status = 'requested' OR NOT declined", name="declined"),
    )


class Block(Base):
    __tablename__ = "blocks"

    blocker_id: Mapped[uuid.UUID] = _user(primary_key=True)
    blocked_id: Mapped[uuid.UUID] = _user(primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("blocker_id <> blocked_id", name="not_self"),)


class SocialPlayer(Base):
    """What a player has only for friends. The row is made when first needed."""

    __tablename__ = "social_players"

    user_id: Mapped[uuid.UUID] = _user(primary_key=True)
    invite_code: Mapped[str | None] = mapped_column(String(10))
    status_hidden: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """The latest request, written at most once a minute (see presence.py)."""

    __table_args__ = (UniqueConstraint("invite_code", name="uq_social_players_invite_code"),)


class RoomInvite(Base):
    """A friend asked into a waiting room. Removed when the room fills or the sender leaves;
    a room that disappears takes it with it."""

    __tablename__ = "room_invites"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("live_games.id", ondelete="CASCADE"))
    from_user: Mapped[uuid.UUID] = _user(index=True)
    to_user: Mapped[uuid.UUID] = _user(index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("game_id", "from_user", "to_user", name="uq_room_invites_game_id"),
        CheckConstraint("from_user <> to_user", name="not_self"),
    )
