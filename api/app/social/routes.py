"""The /api/social and /api/leaderboard endpoints declared in app/contract/routes.py."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import auth
from app.contract import social as contract
from app.contract.common import Id
from app.errors import ApiError, errors
from app.identity import ratelimit as limits
from app.identity.deps import AccountUser, CurrentUser, Database
from app.identity.models import User
from app.live.rooms import JOIN_CODE_ALPHABET
from app.notifications import dispatch as notifications
from app.social import friends, invites, leaderboard, players, presence
from app.social.models import Relation, SocialPlayer

router = APIRouter(prefix="/api")

DONE = auth.Done(ok=True)
INVITE_CODE_LENGTH = 10
# Anybody can send a request: the list is kept short whatever arrives.
INCOMING_SHOWN = 100

PublicId = Annotated[Id, Path()]


@router.get("/social", operation_id="getSocial", responses=errors(403))
async def get_social(db: Database, user: AccountUser) -> contract.SocialOverview:
    presence.polled(user.id)
    relations = list(
        await db.scalars(
            select(Relation)
            .where(or_(Relation.user_low == user.id, Relation.user_high == user.id))
            .order_by(Relation.created_at.desc(), Relation.user_low, Relation.user_high)
        )
    )
    cards = await players.cards(db, {friends.other_side(r, user.id) for r in relations})
    friend_ids, incoming, outgoing = [], [], []
    for row in relations:
        other = friends.other_side(row, user.id)
        if other not in cards:
            continue
        if row.status == "friends":
            friend_ids.append(other)
            continue
        entry = contract.FriendRequest(player=cards[other], sent_at=row.created_at)
        if row.requested_by == user.id:
            outgoing.append(entry)
        elif not row.declined:
            incoming.append(entry)
    statuses = await presence.statuses(db, friend_ids)
    return contract.SocialOverview(
        friends=[
            contract.Friend(player=cards[i], status=statuses[i])
            for i in sorted(friend_ids, key=lambda i: cards[i].username.lower())
        ],
        incoming=incoming[:INCOMING_SHOWN],
        outgoing=outgoing,
        invites=await invites.received(db, user.id),
    )


@router.get("/social/blocks", operation_id="listBlocked", responses=errors(403))
async def list_blocked(db: Database, user: AccountUser) -> contract.BlockList:
    return await friends.blocked(db, user)


# --- Settings --------------------------------------------------------------


def _new_code() -> str:
    return "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(INVITE_CODE_LENGTH))


async def _settings(
    db: AsyncSession, user: User, *, hidden: bool | None = None, renew: bool = False
) -> contract.SocialSettings:
    """Makes the row and the code if needed, applies the change, and commits."""
    await db.execute(insert(SocialPlayer).values(user_id=user.id).on_conflict_do_nothing())
    row = await db.scalar(
        select(SocialPlayer).where(SocialPlayer.user_id == user.id).with_for_update()
    )
    if hidden is not None:
        row.status_hidden = hidden
    if renew or row.invite_code is None:
        row.invite_code = _new_code()
    try:
        await db.commit()
    except IntegrityError:
        # Another player has this code. With 31^10 codes this hardly happens.
        raise ApiError(503, "service_unavailable", "Try again.") from None
    return contract.SocialSettings(status_hidden=row.status_hidden, invite_code=row.invite_code)


@router.get("/social/settings", operation_id="getSocialSettings", responses=errors(403))
async def get_settings(db: Database, user: AccountUser) -> contract.SocialSettings:
    return await _settings(db, user)


@router.patch("/social/settings", operation_id="changeSocialSettings", responses=errors(403))
async def change_settings(
    body: contract.ChangeSocialSettingsRequest, db: Database, user: AccountUser
) -> contract.SocialSettings:
    return await _settings(db, user, hidden=body.status_hidden)


@router.post("/social/invite-code", operation_id="renewInviteCode", responses=errors(403, 429))
async def renew_invite_code(db: Database, user: AccountUser) -> contract.SocialSettings:
    limits.check(limits.INVITE_CODE_RENEWALS_PER_USER, str(user.id))
    return await _settings(db, user, renew=True)


# --- Friends ---------------------------------------------------------------


def _limit_requests(request: Request, user: User) -> None:
    """Every try counts, found or not, so that names and codes cannot be searched."""
    limits.check(limits.FRIEND_REQUESTS_PER_IP, limits.client_address(request))
    limits.check(limits.FRIEND_REQUESTS_PER_USER, str(user.id))


@router.post(
    "/social/requests", operation_id="sendFriendRequest", responses=errors(403, 404, 409, 429)
)
async def send_request(
    body: contract.SendFriendRequest, request: Request, db: Database, user: AccountUser
) -> contract.FriendRequestResult:
    _limit_requests(request, user)
    target = await db.scalar(
        select(User).where(func.lower(User.username) == func.lower(body.username))
    )
    if target is None:
        raise ApiError(404, "not_found", "There is no such player.")
    result = await friends.send_request(db, user, target)
    await db.commit()
    return result


@router.post(
    "/social/requests/by-code",
    operation_id="sendFriendRequestByCode",
    responses=errors(403, 404, 409, 429),
)
async def send_request_by_code(
    body: contract.SendFriendRequestByCode, request: Request, db: Database, user: AccountUser
) -> contract.FriendRequestResult:
    _limit_requests(request, user)
    target = await db.scalar(
        select(User)
        .join(SocialPlayer, SocialPlayer.user_id == User.id)
        .where(SocialPlayer.invite_code == body.invite_code)
    )
    if target is None:
        raise ApiError(404, "not_found", "There is no such invite link.")
    result = await friends.send_request(db, user, target)
    await db.commit()
    return result


@router.post(
    "/social/requests/{public_id}/accept",
    operation_id="acceptFriendRequest",
    responses=errors(403, 404, 409),
)
async def accept_request(
    public_id: PublicId, db: Database, user: AccountUser
) -> contract.FriendRequestResult:
    result = await friends.accept(db, user, await friends.account(db, public_id))
    await db.commit()
    return result


@router.post(
    "/social/requests/{public_id}/decline",
    operation_id="declineFriendRequest",
    responses=errors(403, 404),
)
async def decline_request(public_id: PublicId, db: Database, user: AccountUser) -> auth.Done:
    await friends.decline(db, user, await friends.account(db, public_id))
    await db.commit()
    return DONE


@router.post(
    "/social/requests/{public_id}/cancel",
    operation_id="cancelFriendRequest",
    responses=errors(403, 404),
)
async def cancel_request(public_id: PublicId, db: Database, user: AccountUser) -> auth.Done:
    await friends.cancel(db, user, await friends.account(db, public_id))
    await db.commit()
    return DONE


@router.post(
    "/social/friends/{public_id}/remove", operation_id="removeFriend", responses=errors(403, 404)
)
async def remove_friend(public_id: PublicId, db: Database, user: AccountUser) -> auth.Done:
    await friends.remove(db, user, await friends.account(db, public_id))
    await db.commit()
    return DONE


@router.post(
    "/social/blocks/{public_id}", operation_id="blockPlayer", responses=errors(403, 404, 409)
)
async def block_player(public_id: PublicId, db: Database, user: AccountUser) -> auth.Done:
    await friends.block(db, user, await friends.account(db, public_id))
    await db.commit()
    return DONE


@router.post(
    "/social/blocks/{public_id}/unblock",
    operation_id="unblockPlayer",
    responses=errors(403, 404),
)
async def unblock_player(public_id: PublicId, db: Database, user: AccountUser) -> auth.Done:
    await friends.unblock(db, user, await friends.account(db, public_id))
    await db.commit()
    return DONE


# --- Invites into rooms ----------------------------------------------------


@router.post("/social/invites", operation_id="sendRoomInvite", responses=errors(403, 404, 409, 429))
async def send_invite(
    body: contract.SendRoomInviteRequest, db: Database, user: AccountUser
) -> auth.Done:
    limits.check(limits.ROOM_INVITES_PER_USER, str(user.id))
    friend = await friends.account(db, body.public_id)
    await friends.lock(db, user.id, friend.id)
    if not await friends.are_friends(db, user.id, friend.id):
        raise ApiError(404, "not_found", "There is no such friend.")
    invite_id = await invites.send(db, user, friend, body.game_id)
    await db.commit()
    if invite_id is not None:
        notifications.invite_sent(invite_id, user.id, friend.id)
    return DONE


InviteId = Annotated[Id, Path()]


@router.post(
    "/social/invites/{invite_id}/accept",
    operation_id="acceptRoomInvite",
    responses=errors(403, 404),
)
async def accept_invite(
    invite_id: InviteId, db: Database, user: AccountUser
) -> contract.RoomInviteTarget:
    return await invites.accept(db, user, invite_id)


@router.post(
    "/social/invites/{invite_id}/dismiss",
    operation_id="dismissRoomInvite",
    responses=errors(403, 404),
)
async def dismiss_invite(invite_id: InviteId, db: Database, user: AccountUser) -> auth.Done:
    await invites.dismiss(db, user, invite_id)
    await db.commit()
    return DONE


# --- Leaderboard -----------------------------------------------------------


@router.get("/leaderboard", operation_id="getLeaderboard", responses=errors(403, 429))
async def get_leaderboard(
    query: Annotated[contract.LeaderboardQuery, Query()], db: Database, user: CurrentUser
) -> contract.Leaderboard:
    limits.check(limits.LEADERBOARD_PER_USER, str(user.id))
    return await leaderboard.board(db, user, query)
