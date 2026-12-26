"""Friend requests, friendships and blocks.

Every change locks both players (an advisory lock each, in id order) until the transaction
ends, so two things that happen at once are done one after the other.

A blocked player must not be able to tell. Their request is stored like any other, marked
as not to be shown (`declined`), which is also what declining does: to its sender, a request
that is declined, blocked or merely unanswered looks the same. Blocking therefore never
removes the blocked player's request, only the friendship and the blocker's own request.
"""

import uuid

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import social as contract
from app.errors import ApiError
from app.game import clock
from app.identity.models import User
from app.social import invites, players
from app.social.models import Block, Relation

FRIEND_LIMIT = 100
# Requests waiting for an answer, declined ones included: the sender cannot tell them apart.
OUTGOING_LIMIT = 100
BLOCK_LIMIT = 500
LOCK_SPACE = 7_401


async def lock(db: AsyncSession, *user_ids: uuid.UUID) -> None:
    for user_id in sorted(set(user_ids)):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:id, :space))"),
            {"id": str(user_id), "space": LOCK_SPACE},
        )


def _not_found(what: str = "player") -> ApiError:
    return ApiError(404, "not_found", f"There is no such {what}.")


def _own() -> ApiError:
    return ApiError(409, "own_account", "That is your own account.")


def _full(what: str) -> ApiError:
    return ApiError(409, "limit_reached", f"There is no room for more {what}.")


async def account(db: AsyncSession, public_id: str) -> User:
    """The account with this public id; 404 if there is none."""
    try:
        parsed = uuid.UUID(public_id)
    except ValueError:
        raise _not_found() from None
    user = await db.scalar(select(User).where(User.public_id == parsed, User.username.is_not(None)))
    if user is None:
        raise _not_found()
    return user


def _pair(a: uuid.UUID, b: uuid.UUID) -> tuple:
    low, high = sorted((a, b))
    return Relation.user_low == low, Relation.user_high == high


async def relation(db: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> Relation | None:
    return await db.scalar(
        select(Relation).where(*_pair(a, b)).execution_options(populate_existing=True)
    )


async def are_friends(db: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> bool:
    row = await relation(db, a, b)
    return row is not None and row.status == "friends"


def _mine(user_id: uuid.UUID):
    return or_(Relation.user_low == user_id, Relation.user_high == user_id)


def other_side(row: Relation, user_id: uuid.UUID) -> uuid.UUID:
    return row.user_high if row.user_low == user_id else row.user_low


async def friend_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await db.scalars(select(Relation).where(_mine(user_id), Relation.status == "friends"))
    return [other_side(row, user_id) for row in rows]


async def _blocks(db: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID) -> bool:
    return await db.get(Block, (blocker, blocked)) is not None


async def _befriend(db: AsyncSession, row: Relation) -> None:
    for user_id in (row.user_low, row.user_high):
        count = await db.scalar(
            select(func.count())
            .select_from(Relation)
            .where(_mine(user_id), Relation.status == "friends")
        )
        if count >= FRIEND_LIMIT:
            raise _full("friends")
    row.status = "friends"
    row.declined = False
    row.created_at = clock.now()


async def send_request(db: AsyncSession, me: User, target: User) -> contract.FriendRequestResult:
    """The caller commits."""
    if target.id == me.id:
        raise _own()
    await lock(db, me.id, target.id)
    if await _blocks(db, me.id, target.id):
        raise ApiError(409, "blocked_by_you", "You have blocked this player. Unblock them first.")
    row = await relation(db, me.id, target.id)
    state = "requested"
    if row is None:
        waiting = await db.scalar(
            select(func.count())
            .select_from(Relation)
            .where(_mine(me.id), Relation.status == "requested", Relation.requested_by == me.id)
        )
        if waiting >= OUTGOING_LIMIT:
            raise _full("requests")
        low, high = sorted((me.id, target.id))
        db.add(
            Relation(
                user_low=low,
                user_high=high,
                status="requested",
                requested_by=me.id,
                declined=await _blocks(db, target.id, me.id),
                created_at=clock.now(),
            )
        )
    elif row.status == "friends":
        state = "friends"
    elif row.requested_by != me.id:
        # They asked first, also if their request was declined then.
        await _befriend(db, row)
        state = "friends"
    await db.flush()
    cards = await players.cards(db, [target.id])
    return contract.FriendRequestResult(state=state, player=cards[target.id])


async def accept(db: AsyncSession, me: User, sender: User) -> contract.FriendRequestResult:
    await lock(db, me.id, sender.id)
    row = await relation(db, me.id, sender.id)
    incoming = row is not None and row.requested_by == sender.id and not row.declined
    if incoming and row.status == "requested":
        await _befriend(db, row)
        await db.flush()
    elif row is None or row.status != "friends":
        raise _not_found("request")
    cards = await players.cards(db, [sender.id])
    return contract.FriendRequestResult(state="friends", player=cards[sender.id])


async def decline(db: AsyncSession, me: User, sender: User) -> None:
    await lock(db, me.id, sender.id)
    row = await relation(db, me.id, sender.id)
    if row is None or row.status != "requested" or row.requested_by != sender.id or row.declined:
        raise _not_found("request")
    row.declined = True


async def cancel(db: AsyncSession, me: User, target: User) -> None:
    await lock(db, me.id, target.id)
    row = await relation(db, me.id, target.id)
    if row is None or row.status != "requested" or row.requested_by != me.id:
        raise _not_found("request")
    await db.delete(row)


async def remove(db: AsyncSession, me: User, friend: User) -> None:
    await lock(db, me.id, friend.id)
    row = await relation(db, me.id, friend.id)
    if row is None or row.status != "friends":
        raise _not_found("friend")
    await db.delete(row)
    await invites.drop_between(db, me.id, friend.id)


async def block(db: AsyncSession, me: User, target: User) -> None:
    if target.id == me.id:
        raise _own()
    await lock(db, me.id, target.id)
    if not await _blocks(db, me.id, target.id):
        count = await db.scalar(
            select(func.count()).select_from(Block).where(Block.blocker_id == me.id)
        )
        if count >= BLOCK_LIMIT:
            raise _full("blocked players")
    await db.execute(
        insert(Block)
        .values(blocker_id=me.id, blocked_id=target.id, created_at=clock.now())
        .on_conflict_do_nothing()
    )
    row = await relation(db, me.id, target.id)
    if row is not None:
        if row.status == "friends" or row.requested_by == me.id:
            await db.delete(row)
        else:
            row.declined = True
    await invites.drop_between(db, me.id, target.id)


async def unblock(db: AsyncSession, me: User, target: User) -> None:
    await lock(db, me.id, target.id)
    removed = await db.scalar(
        delete(Block)
        .where(Block.blocker_id == me.id, Block.blocked_id == target.id)
        .returning(Block.blocker_id)
    )
    if removed is None:
        raise _not_found("blocked player")


async def blocked(db: AsyncSession, me: User) -> contract.BlockList:
    ids = list(
        await db.scalars(
            select(Block.blocked_id)
            .where(Block.blocker_id == me.id)
            .order_by(Block.created_at.desc(), Block.blocked_id)
        )
    )
    cards = await players.cards(db, ids)
    return contract.BlockList(items=[cards[i] for i in ids if i in cards])
