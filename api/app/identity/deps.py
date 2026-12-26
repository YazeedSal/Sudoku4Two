"""FastAPI dependencies that say who is calling."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import ApiError
from app.identity.models import User
from app.identity.sessions import find_user, request_token
from app.social import presence

Database = Annotated[AsyncSession, Depends(get_session)]


async def optional_user(request: Request, db: Database) -> User | None:
    user = await find_user(db, request_token(request))
    # Guests have no friends who could see them online.
    if user is not None and not user.is_guest:
        await presence.touch(db, user.id)
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]


async def current_user(user: OptionalUser) -> User:
    """A guest or an account; 401 without a session."""
    if user is None:
        raise ApiError(401, "unauthorized", "You are not signed in.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def account_user(user: CurrentUser) -> User:
    """An account; 403 for a guest."""
    if user.is_guest:
        raise ApiError(403, "forbidden", "This needs an account.")
    return user


AccountUser = Annotated[User, Depends(account_user)]
