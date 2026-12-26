"""XP rankings, prepared for the leaderboard: no endpoint uses them yet.

Each returns (user_id, xp), most first. Equal XP is ordered by user id, only so that the
order is stable. Guests are included.
"""

from datetime import datetime

from sqlalchemy import Select, func, select

from app.xp.models import PlayerXp, XpAward


def all_time(limit: int) -> Select:
    return (
        select(PlayerXp.user_id, PlayerXp.total.label("xp"))
        .where(PlayerXp.total > 0)
        .order_by(PlayerXp.total.desc(), PlayerXp.user_id.desc())
        .limit(limit)
    )


def since(start: datetime, limit: int) -> Select:
    """For a week: pass its start, for example Monday 00:00 UTC."""
    xp = func.sum(XpAward.amount)
    return (
        select(XpAward.user_id, xp.label("xp"))
        .where(XpAward.earned_at >= start)
        .group_by(XpAward.user_id)
        .having(xp > 0)
        .order_by(xp.desc(), XpAward.user_id.desc())
        .limit(limit)
    )
