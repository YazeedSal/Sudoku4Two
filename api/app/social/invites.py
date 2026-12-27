"""A friend asked into a waiting room.

An invite holds while the room waits for its second player and the sender sits in it. It
is deleted when that stops being so (live/rooms.py calls room_filled and left_room; a
removed room takes it along), and every read checks it again.
"""

import uuid

from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import social as contract
from app.errors import ApiError
from app.game import clock
from app.identity.models import User
from app.live.models import LiveGame, LiveSeat
from app.social import players
from app.social.models import RoomInvite


async def room_filled(db: AsyncSession, game_id: uuid.UUID) -> None:
    await db.execute(delete(RoomInvite).where(RoomInvite.game_id == game_id))


async def left_room(db: AsyncSession, game_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await db.execute(
        delete(RoomInvite).where(RoomInvite.game_id == game_id, RoomInvite.from_user == user_id)
    )


async def drop_between(db: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> None:
    await db.execute(
        delete(RoomInvite).where(
            or_(
                (RoomInvite.from_user == a) & (RoomInvite.to_user == b),
                (RoomInvite.from_user == b) & (RoomInvite.to_user == a),
            )
        )
    )


def _open(to_user: uuid.UUID) -> Select:
    """The invites to this player that still hold, with their rooms."""
    seats = (
        select(func.count())
        .where(LiveSeat.game_id == LiveGame.id)
        .correlate(LiveGame)
        .scalar_subquery()
    )
    sender = (
        select(LiveSeat.seat)
        .where(LiveSeat.game_id == LiveGame.id, LiveSeat.user_id == RoomInvite.from_user)
        .correlate(LiveGame, RoomInvite)
        .exists()
    )
    return (
        select(RoomInvite, LiveGame)
        .join(LiveGame, LiveGame.id == RoomInvite.game_id)
        .where(RoomInvite.to_user == to_user, LiveGame.status == "waiting", seats < 2, sender)
    )


async def received(db: AsyncSession, user_id: uuid.UUID) -> list[contract.RoomInvite]:
    rows = (
        await db.execute(_open(user_id).order_by(RoomInvite.created_at.desc(), RoomInvite.id))
    ).all()
    cards = await players.cards(db, {invite.from_user for invite, _ in rows})
    return [
        contract.RoomInvite(
            invite_id=str(invite.id),
            player=cards[invite.from_user],
            mode=game.mode,
            difficulty=game.difficulty,
            sent_at=invite.created_at,
        )
        for invite, game in rows
    ]


async def send(db: AsyncSession, me: User, friend: User, game_id: str) -> uuid.UUID | None:
    """The caller has checked the friendship and holds the players' locks. The caller commits.

    Returns the new invite's id, or None if this friend was asked into this room already."""
    game = None
    try:
        parsed = uuid.UUID(game_id)
    except ValueError:
        parsed = None
    if parsed is not None:
        # The lock that joining takes: the room cannot fill while the invite is written.
        game = await db.scalar(select(LiveGame).where(LiveGame.id == parsed).with_for_update())
    seats = []
    if game is not None:
        seats = list(await db.scalars(select(LiveSeat.user_id).where(LiveSeat.game_id == game.id)))
    if me.id not in seats:
        raise ApiError(404, "not_found", "There is no such room.")
    if len(seats) >= 2:
        raise ApiError(409, "room_full", "This room already has two players.")
    if game.status != "waiting":
        raise ApiError(409, "game_not_active", "This game is over.")
    return await db.scalar(
        insert(RoomInvite)
        .values(
            id=uuid.uuid4(),
            game_id=game.id,
            from_user=me.id,
            to_user=friend.id,
            created_at=clock.now(),
        )
        .on_conflict_do_nothing()
        .returning(RoomInvite.id)
    )


async def still_open(
    db: AsyncSession, invite_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[RoomInvite, LiveGame] | None:
    """The invite and its room, while this player can still accept it."""
    return (await db.execute(_open(user_id).where(RoomInvite.id == invite_id))).first()


async def _find(db: AsyncSession, user_id: uuid.UUID, invite_id: str) -> tuple | None:
    try:
        parsed = uuid.UUID(invite_id)
    except ValueError:
        return None
    return (await db.execute(_open(user_id).where(RoomInvite.id == parsed))).first()


def _over() -> ApiError:
    return ApiError(404, "not_found", "This invite is over.")


async def accept(db: AsyncSession, me: User, invite_id: str) -> contract.RoomInviteTarget:
    """The invite stays until the room is full, in case joining does not work at once."""
    found = await _find(db, me.id, invite_id)
    if found is None:
        raise _over()
    game = found[1]
    return contract.RoomInviteTarget(
        game_id=str(game.id),
        join_code=game.join_code,
        mode=game.mode,
        difficulty=game.difficulty,
    )


async def dismiss(db: AsyncSession, me: User, invite_id: str) -> None:
    found = await _find(db, me.id, invite_id)
    if found is None:
        raise _over()
    await db.delete(found[0])
