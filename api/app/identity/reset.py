"""Password reset tokens."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.identity.mail import Mailer
from app.identity.models import PasswordResetToken, User
from app.identity.ratelimit import RESET_MAILS_PER_DAY, rate_limiter
from app.identity.sessions import new_token, token_hash

logger = logging.getLogger(__name__)

DAY = timedelta(days=1)
MAILS_PER_ACCOUNT_A_DAY = 5


async def send_reset_link(email: str, mailer: Mailer) -> None:
    """Runs after the response, so its time says nothing about whether the account exists."""
    async with SessionLocal() as db:
        # Locked, so that two requests at once still leave only one valid token.
        user = await db.scalar(
            select(User).where(func.lower(User.email) == func.lower(email)).with_for_update()
        )
        if user is None:
            return
        now = datetime.now(UTC)
        mine = PasswordResetToken.user_id == user.id
        # The tokens of the last day are also the count of the emails sent to this account,
        # which a restart of the server must not forget.
        await db.execute(
            delete(PasswordResetToken).where(
                mine,
                PasswordResetToken.created_at <= now - DAY,
                PasswordResetToken.expires_at <= now,
            )
        )
        sent = await db.scalar(
            select(func.count())
            .select_from(PasswordResetToken)
            .where(mine, PasswordResetToken.created_at > now - DAY)
        )
        if sent >= MAILS_PER_ACCOUNT_A_DAY:
            return
        if rate_limiter.hit(RESET_MAILS_PER_DAY, "all") is not None:
            logger.warning("The daily limit of password reset emails is reached.")
            return
        # Only the newest link works.
        await db.execute(
            update(PasswordResetToken)
            .where(mine, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        token = new_token()
        db.add(
            PasswordResetToken(
                token_hash=token_hash(token),
                user_id=user.id,
                expires_at=now + timedelta(minutes=settings.reset_token_minutes),
            )
        )
        await db.commit()
    # The token is after "#", which browsers never send to a server or in Referer.
    link = f"{settings.public_url.rstrip('/')}/reset-password#token={token}"
    await mailer.send_password_reset(user.email, link)


async def use_reset_token(db: AsyncSession, token: str) -> uuid.UUID | None:
    """Marks the token used, in one step, and returns its user. The caller commits."""
    now = datetime.now(UTC)
    owner = await db.scalar(
        select(PasswordResetToken.user_id).where(PasswordResetToken.token_hash == token_hash(token))
    )
    if owner is None:
        return None
    # The user is locked before the token, in the same order as everywhere else, so that
    # two requests cannot wait for each other.
    await db.execute(select(User.id).where(User.id == owner).with_for_update())
    return await db.scalar(
        update(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash(token))
        .where(PasswordResetToken.used_at.is_(None))
        .where(PasswordResetToken.expires_at > now)
        .values(used_at=now)
        .returning(PasswordResetToken.user_id)
    )


async def drop_reset_tokens(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))
