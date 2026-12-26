"""How accounts are looked up and shown to others."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import social as contract
from app.identity.models import User
from app.xp import rules
from app.xp.models import PlayerXp


def card(user: User, total: int | None) -> contract.PlayerCard:
    return contract.PlayerCard(
        public_id=str(user.public_id),
        username=user.username,
        display_name=user.display_name,
        level=rules.level_for(total or 0),
    )


async def cards(
    db: AsyncSession, user_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, contract.PlayerCard]:
    ids = list(user_ids)
    if not ids:
        return {}
    rows = await db.execute(
        select(User, PlayerXp.total)
        .outerjoin(PlayerXp, PlayerXp.user_id == User.id)
        .where(User.id.in_(ids), User.username.is_not(None))
    )
    return {user.id: card(user, total) for user, total in rows}
