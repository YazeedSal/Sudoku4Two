"""The identity endpoints declared in app/contract/routes.py."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.contract import auth
from app.errors import ApiError, errors
from app.identity import ratelimit as limits
from app.identity.deps import AccountUser, CurrentUser, Database, OptionalUser
from app.identity.mail import Mailer, get_mailer
from app.identity.models import EMAIL_INDEX, USERNAME_INDEX, User
from app.identity.names import guest_name, is_guest_name
from app.identity.passwords import hash_password, needs_rehash, verify_password
from app.identity.reset import drop_reset_tokens, send_reset_link, use_reset_token
from app.identity.sessions import (
    clear_cookie,
    end_all_sessions,
    end_session,
    renew_session,
    request_token,
    set_cookie,
    start_session,
)
from app.push import subscriptions

router = APIRouter(prefix="/api/auth")

DONE = auth.Done(ok=True)


def me(user: User) -> auth.Me:
    return auth.Me(
        user_id=str(user.id),
        is_guest=user.is_guest,
        display_name=user.display_name,
        username=user.username,
        email=user.email,
        created_at=user.created_at,
    )


async def signed_in(
    db: AsyncSession,
    request: Request,
    response: Response,
    user: User,
    keep: subscriptions.Kept | None = None,
) -> auth.Me:
    """Commits the current changes together with a new session for the user.

    keep: this device's notifications, taken from the session that the new one replaces."""
    token = await start_session(db, request, user)
    if keep is not None:
        await db.flush()
        subscriptions.restore(db, keep, token)
    await db.commit()
    set_cookie(response, token, user)
    return me(user)


@router.post(
    "/guest",
    operation_id="createGuest",
    status_code=201,
    responses={200: {"model": auth.Me}, **errors(403, 429)},
)
async def create_guest(
    request: Request, response: Response, db: Database, user: OptionalUser
) -> auth.Me:
    if user is not None:
        response.status_code = 200
        return me(user)
    limits.check(limits.GUEST_PER_IP, limits.client_address(request))
    guest = User(display_name=guest_name())
    db.add(guest)
    await db.flush()
    await db.refresh(guest)
    return await signed_in(db, request, response, guest)


@router.get("/me", operation_id="getMe", responses=errors())
async def get_me(request: Request, response: Response, db: Database, user: CurrentUser) -> auth.Me:
    token = request_token(request)
    if token and await renew_session(db, token, user):
        await db.commit()
        set_cookie(response, token, user)
    return me(user)


@router.patch("/me", operation_id="changeDisplayName", responses=errors(403))
async def change_display_name(
    body: auth.ChangeDisplayNameRequest, db: Database, user: CurrentUser
) -> auth.Me:
    user.display_name = body.new_display_name
    await db.commit()
    return me(user)


def _taken(error: IntegrityError) -> ApiError:
    detail = str(error.orig)
    if USERNAME_INDEX in detail:
        return ApiError(409, "username_taken", "That username is taken.")
    if EMAIL_INDEX in detail:
        return ApiError(409, "email_taken", "There is already an account with that email.")
    raise error


@router.post("/sign-up", operation_id="signUp", status_code=201, responses=errors(403, 409, 429))
async def sign_up(
    body: auth.SignUpRequest,
    request: Request,
    response: Response,
    db: Database,
    user: OptionalUser,
) -> auth.Me:
    already = ApiError(409, "already_signed_in", "Sign out before making another account.")
    if user is not None and not user.is_guest:
        raise already
    limits.check(limits.SIGN_UP_PER_IP, limits.client_address(request))
    # Hashing can wait its turn: no database connection is held meanwhile, or a burst of
    # sign-ins would use them all up. The same before the other hashes below.
    await db.commit()
    account = {
        "username": body.username,
        "email": body.email,
        "password_hash": await hash_password(body.password),
    }
    # The unique indexes decide who wins when two people sign up at once.
    try:
        if user is None:
            user = User(display_name=body.username, **account)
            db.add(user)
            await db.flush()
            await db.refresh(user)
        else:
            # The guest's row becomes the account, unless another request got there first.
            # A name the guest chose stays; a made-up one gives way to the username.
            if is_guest_name(user.display_name):
                account["display_name"] = body.username
            user = await db.scalar(
                update(User)
                .where(User.id == user.id, User.username.is_(None))
                .values(**account)
                .returning(User)
                .execution_options(populate_existing=True)
            )
            if user is None:
                raise already
    except IntegrityError as error:
        raise _taken(error) from None
    return await signed_in(db, request, response, user)


def _wrong_password(status: int = 403) -> ApiError:
    return ApiError(status, "invalid_credentials", "The password is not correct.")


@router.post("/sign-in", operation_id="signIn", responses=errors(403, 429))
async def sign_in(
    body: auth.SignInRequest, request: Request, response: Response, db: Database
) -> auth.Me:
    address = limits.client_address(request)
    name = body.identifier.lower()
    limits.check(limits.SIGN_IN_PER_IP, address)
    limits.check(limits.SIGN_IN_PER_IP_AND_NAME, f"{address} {name}")
    limits.check(limits.SIGN_IN_PER_NAME, name)

    wrong = ApiError(401, "invalid_credentials", "Wrong email, username or password.")
    column = User.email if "@" in body.identifier else User.username
    user = await db.scalar(select(User).where(func.lower(column) == func.lower(body.identifier)))
    password_hash = user.password_hash if user else None
    await db.commit()
    if not await verify_password(password_hash, body.password):
        raise wrong

    # Lock the row and look again: the password may have been changed while it was checked.
    user = await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or user.password_hash != password_hash:
        raise wrong
    if needs_rehash(password_hash):
        user.password_hash = await hash_password(body.password)
    return await signed_in(db, request, response, user)


@router.post("/sign-out", operation_id="signOut", responses=errors(403))
async def sign_out(request: Request, response: Response, db: Database) -> auth.Done:
    await end_session(db, request_token(request))
    await db.commit()
    clear_cookie(response)
    return DONE


@router.post("/sign-out-all", operation_id="signOutEverywhere", responses=errors(403))
async def sign_out_everywhere(response: Response, db: Database, user: CurrentUser) -> auth.Done:
    await end_all_sessions(db, user.id)
    await db.commit()
    clear_cookie(response)
    return DONE


@router.post("/password", operation_id="changePassword", responses=errors(403, 429))
async def change_password(
    body: auth.ChangePasswordRequest,
    request: Request,
    response: Response,
    db: Database,
    user: AccountUser,
) -> auth.Me:
    limits.check(limits.PASSWORD_CHECK_PER_USER, str(user.id))
    old_hash = user.password_hash
    await db.commit()
    if not await verify_password(old_hash, body.current_password):
        raise _wrong_password()
    new_hash = await hash_password(body.new_password)
    changed = await db.scalar(
        update(User)
        .where(User.id == user.id, User.password_hash == old_hash)
        .values(password_hash=new_hash)
        .returning(User.id)
    )
    if changed is None:
        raise _wrong_password()
    # The other devices are signed out and hear nothing more; this one stays as it was.
    keep = await subscriptions.take(db, request_token(request))
    await end_all_sessions(db, user.id)
    await drop_reset_tokens(db, user.id)
    return await signed_in(db, request, response, user, keep)


@router.post(
    "/password-reset",
    operation_id="requestPasswordReset",
    status_code=202,
    responses=errors(403, 429, 503),
)
async def request_password_reset(
    body: auth.PasswordResetRequest,
    request: Request,
    tasks: BackgroundTasks,
    mailer: Annotated[Mailer | None, Depends(get_mailer)],
) -> auth.Done:
    # Both limits apply whether or not there is such an account.
    limits.check(limits.RESET_REQUEST_PER_IP, limits.client_address(request))
    limits.check(limits.RESET_REQUEST_PER_EMAIL, body.email.lower())
    if mailer is None:
        # The same for every address.
        raise ApiError(503, "email_unavailable", "This site cannot send email at the moment.")
    tasks.add_task(send_reset_link, body.email, mailer)
    return DONE


@router.post(
    "/password-reset/confirm", operation_id="resetPassword", responses=errors(400, 403, 429)
)
async def reset_password(
    body: auth.ResetPasswordRequest, request: Request, response: Response, db: Database
) -> auth.Done:
    limits.check(limits.RESET_PER_IP, limits.client_address(request))
    # Before the token is looked up, which locks the user's row.
    password_hash = await hash_password(body.new_password)
    user_id = await use_reset_token(db, body.token)
    if user_id is None:
        raise ApiError(400, "invalid_token", "This reset link is not valid any more.")
    await db.execute(update(User).where(User.id == user_id).values(password_hash=password_hash))
    await end_all_sessions(db, user_id)
    await drop_reset_tokens(db, user_id)
    await db.commit()
    clear_cookie(response)
    return DONE


@router.post("/delete", operation_id="deleteAccount", responses=errors(403, 429))
async def delete_account(
    body: auth.DeleteAccountRequest, response: Response, db: Database, user: CurrentUser
) -> auth.Done:
    if not user.is_guest:
        limits.check(limits.PASSWORD_CHECK_PER_USER, str(user.id))
        await db.commit()
        if body.password is None or not await verify_password(user.password_hash, body.password):
            raise _wrong_password()
    # Sessions and reset tokens go with the row (ON DELETE CASCADE). The conditions make
    # sure that the row is still what was checked above.
    deleted = await db.scalar(
        delete(User)
        .where(User.id == user.id)
        .where(User.password_hash.is_not_distinct_from(user.password_hash))
        .returning(User.id)
    )
    if deleted is None:
        raise _wrong_password()
    await db.commit()
    clear_cookie(response)
    return DONE
