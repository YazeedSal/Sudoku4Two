"""The browsers of an account."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.game import clock
from app.identity.models import User, UserSession
from app.identity.sessions import token_hash
from app.push.models import PushSubscription

PER_ACCOUNT = 10


@dataclass(frozen=True)
class Kept:
    """A subscription held on to while its session is replaced."""

    user_id: uuid.UUID
    endpoint: str
    p256dh: str
    auth: str
    created_at: datetime


async def of_user(db: AsyncSession, user_id: uuid.UUID) -> list[PushSubscription]:
    """Those that can be sent to: their session has not run out."""
    return list(
        await db.scalars(
            select(PushSubscription)
            .join(UserSession, UserSession.token_hash == PushSubscription.session_hash)
            .where(PushSubscription.user_id == user_id, UserSession.expires_at > datetime.now(UTC))
            .order_by(PushSubscription.created_at.desc(), PushSubscription.id)
        )
    )


async def add(
    db: AsyncSession,
    user: User,
    token: str,
    endpoint: str,
    p256dh: str,
    auth: str,
    replaces: str | None,
) -> PushSubscription | None:
    """None if `replaces` names no subscription of this account. The caller commits.

    An address belongs to one account and a session to one address: whoever signed in
    last on a device is the only one heard there.
    """
    await db.execute(select(User.id).where(User.id == user.id).with_for_update(key_share=True))
    mine = PushSubscription.user_id == user.id
    if replaces is not None:
        old = await db.scalar(
            delete(PushSubscription)
            .where(mine, PushSubscription.endpoint == replaces)
            .returning(PushSubscription.id)
        )
        if old is None:
            return None
    session = token_hash(token)
    await db.execute(
        delete(PushSubscription).where(
            or_(PushSubscription.session_hash == session, PushSubscription.endpoint == endpoint)
        )
    )
    values = {
        "user_id": user.id,
        "session_hash": session,
        "p256dh": p256dh,
        "auth": auth,
        "created_at": clock.now(),
    }
    row = await db.scalar(
        insert(PushSubscription)
        .values(id=uuid.uuid4(), endpoint=endpoint, **values)
        .on_conflict_do_update(index_elements=[PushSubscription.endpoint], set_=values)
        .returning(PushSubscription)
    )
    # The newest stay.
    surplus = (
        select(PushSubscription.id)
        .where(mine, PushSubscription.id != row.id)
        .order_by(PushSubscription.created_at.desc(), PushSubscription.id)
        .offset(PER_ACCOUNT - 1)
    )
    await db.execute(delete(PushSubscription).where(PushSubscription.id.in_(surplus)))
    return row


async def remove(db: AsyncSession, user_id: uuid.UUID, endpoint: str) -> None:
    await db.execute(
        delete(PushSubscription).where(
            PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint
        )
    )


async def take(db: AsyncSession, token: str | None) -> Kept | None:
    if token is None:
        return None
    row = await db.scalar(
        select(PushSubscription).where(PushSubscription.session_hash == token_hash(token))
    )
    if row is None:
        return None
    return Kept(row.user_id, row.endpoint, row.p256dh, row.auth, row.created_at)


def restore(db: AsyncSession, kept: Kept, token: str) -> None:
    """Gives it to a new session. The old one, and the subscription with it, must be gone."""
    db.add(PushSubscription(session_hash=token_hash(token), **vars(kept)))
