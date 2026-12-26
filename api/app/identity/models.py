import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

USERNAME_INDEX = "uq_users_username_lower"
EMAIL_INDEX = "uq_users_email_lower"


class User(Base):
    """A guest, until username, email and password are set; then an account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(30))
    username: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    password_hash: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    public_id: Mapped[uuid.UUID] = mapped_column(
        default=uuid.uuid4, server_default=text("gen_random_uuid()"), unique=True
    )
    """How other players refer to this one. The id above is told to nobody else."""

    __table_args__ = (
        CheckConstraint(
            "num_nulls(username, email, password_hash) IN (0, 3)", name="guest_or_account"
        ),
        CheckConstraint("username ~ '^[A-Za-z0-9_]{3,20}$'", name="username_format"),
        CheckConstraint("char_length(display_name) >= 1", name="display_name_not_empty"),
    )

    @property
    def is_guest(self) -> bool:
        return self.username is None


Index(USERNAME_INDEX, func.lower(User.username), unique=True)
Index(EMAIL_INDEX, func.lower(User.email), unique=True)


class _Token:
    """A random token, of which only the SHA-256 hash is stored."""

    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), primary_key=True)
    # Deleting a user removes their tokens: they are worth nothing without the user.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserSession(_Token, Base):
    __tablename__ = "sessions"


class PasswordResetToken(_Token, Base):
    __tablename__ = "password_reset_tokens"

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
