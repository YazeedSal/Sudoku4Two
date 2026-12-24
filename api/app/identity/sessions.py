"""Server-side sessions and the cookie that points at them."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.identity.models import User, UserSession

TOKEN_BYTES = 32  # 256 bits


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_hash(token: str) -> bytes:
    # A plain hash is enough: the token is random, so it cannot be guessed from the hash.
    return hashlib.sha256(token.encode()).digest()


def cookie_name() -> str:
    # The __Host- prefix stops subdomains from planting the cookie. It requires Secure.
    return "__Host-session" if settings.cookie_secure else "session"


def _lifetime(user: User) -> timedelta:
    return timedelta(days=settings.guest_session_days if user.is_guest else settings.session_days)


def set_cookie(response: Response, token: str, user: User) -> None:
    response.set_cookie(
        cookie_name(),
        token,
        max_age=int(_lifetime(user).total_seconds()),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(
        cookie_name(), path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
    )


def request_token(request: Request) -> str | None:
    return request.cookies.get(cookie_name())


async def find_user(db: AsyncSession, token: str | None) -> User | None:
    """The user of a live session. The WebSocket endpoint can use this too."""
    if not token:
        return None
    return await db.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == token_hash(token))
        .where(UserSession.expires_at > datetime.now(UTC))
    )


async def start_session(db: AsyncSession, request: Request, user: User) -> str:
    """Replaces the caller's session, if any, with a new one. The caller commits."""
    await end_session(db, request_token(request))
    await db.execute(
        delete(UserSession)
        .where(UserSession.user_id == user.id)
        .where(UserSession.expires_at <= datetime.now(UTC))
    )
    token = new_token()
    db.add(
        UserSession(
            token_hash=token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + _lifetime(user),
        )
    )
    return token


async def end_session(db: AsyncSession, token: str | None) -> None:
    if token:
        await db.execute(delete(UserSession).where(UserSession.token_hash == token_hash(token)))


async def end_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(delete(UserSession).where(UserSession.user_id == user_id))


async def renew_session(db: AsyncSession, token: str, user: User) -> bool:
    """Extends a session that is past half its life, so that regular players stay signed in."""
    session = await db.get(UserSession, token_hash(token))
    now = datetime.now(UTC)
    if session is None or session.expires_at - now > _lifetime(user) / 2:
        return False
    session.expires_at = now + _lifetime(user)
    return True
