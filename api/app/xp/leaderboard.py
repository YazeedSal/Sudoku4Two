"""XP rankings of accounts. Guests are not ranked.

`week` is None for all time, or the Monday a week starts on. Both read a table of totals
through its index, so the top of a list costs the same however many players there are.
Equal XP is ordered by user id, only so that the order is stable. `among` narrows a ranking
to these players.
"""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import Select, func, select

from app.identity.models import User
from app.xp.models import PlayerXp, WeeklyXp


def _of(week: date | None) -> tuple[type[PlayerXp] | type[WeeklyXp], list]:
    """The table of a ranking and which of its rows belong to it."""
    if week is None:
        return PlayerXp, []
    return WeeklyXp, [WeeklyXp.week == week]


def _ranked(query: Select, week: date | None, among: Sequence[uuid.UUID] | None) -> Select:
    table, where = _of(week)
    query = query.join(User, User.id == table.user_id).where(
        User.username.is_not(None), table.total > 0, *where
    )
    return query if among is None else query.where(table.user_id.in_(among))


def top(week: date | None, limit: int, among: Sequence[uuid.UUID] | None = None) -> Select:
    """(user_id, xp), most first."""
    table, _ = _of(week)
    query = _ranked(select(table.user_id, table.total.label("xp")), week, among)
    return query.order_by(table.total.desc(), table.user_id.desc()).limit(limit)


def players_above(
    week: date | None, amount: int, among: Sequence[uuid.UUID] | None = None
) -> Select:
    """How many ranked players have more than this. Their rank is one more."""
    table, _ = _of(week)
    query = _ranked(select(func.count()).select_from(table), week, among)
    return query.where(table.total > amount)


def xp_of(week: date | None, user_id: uuid.UUID) -> Select:
    table, where = _of(week)
    return select(table.total).where(table.user_id == user_id, *where)
