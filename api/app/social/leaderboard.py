"""The leaderboard as a player sees it: the top of the list and their own place.

Only accounts are listed: a guest is a cookie, made in a moment and as many as one likes,
and has no name others could know them by. A guest is told the place they would have.
The rankings themselves are in app/xp/leaderboard.py.
"""

from datetime import UTC, datetime, time

from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import social as contract
from app.errors import ApiError
from app.game import clock
from app.identity.models import User
from app.social import friends, players
from app.xp import leaderboard as rankings
from app.xp import rules


async def board(
    db: AsyncSession, me: User, query: contract.LeaderboardQuery
) -> contract.Leaderboard:
    among = None
    if query.scope == "friends":
        if me.is_guest:
            raise ApiError(403, "forbidden", "This needs an account.")
        among = [me.id, *await friends.friend_ids(db, me.id)]
    week = rules.week_of(clock.now()) if query.period == "week" else None

    top = (await db.execute(rankings.top(week, query.limit, among))).all()
    mine = await db.scalar(rankings.xp_of(week, me.id)) or 0
    rank = None
    if mine > 0:
        rank = 1 + await db.scalar(rankings.players_above(week, mine, among))

    cards = await players.cards(db, [row.user_id for row in top])
    items = []
    position = previous = 0
    for index, row in enumerate(top, 1):
        if row.xp != previous:
            position, previous = index, row.xp
        # Null only for an account deleted between the two queries.
        if row.user_id in cards:
            items.append(
                contract.LeaderboardEntry(
                    rank=position,
                    player=cards[row.user_id],
                    xp=row.xp,
                    is_you=row.user_id == me.id,
                )
            )
    return contract.Leaderboard(
        period=query.period,
        scope=query.scope,
        week_starts_at=None if week is None else datetime.combine(week, time(), UTC),
        items=items,
        you=contract.OwnRank(rank=rank, xp=mine, listed=mine > 0 and not me.is_guest),
    )
