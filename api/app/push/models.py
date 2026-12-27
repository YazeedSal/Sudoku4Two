import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.identity import models as _identity  # noqa: F401  (the users and sessions tables)


class PushSubscription(Base):
    """A browser that can be reached through its push service.

    It belongs to the session that made it, so that whatever ends the session (signing out,
    signing in as somebody else, a new password, deleting the account) also ends this.
    """

    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    session_hash: Mapped[bytes] = mapped_column(
        LargeBinary(32), ForeignKey("sessions.token_hash", ondelete="CASCADE"), unique=True
    )
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(88))
    auth: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
