"""Removes, in the background and in small batches, what nobody can use any more.

Accounts are never removed. A guest is abandoned once no session of theirs is left: they
cannot sign in, so nobody can reach their games again. A session lasts GUEST_SESSION_DAYS
and is renewed by visits. What others share with a removed guest stays, as after deleting
an account: seats and tournament entries lose their player (ON DELETE SET NULL) and show
"Deleted player"; places do not change.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, exists, select, tuple_
from sqlalchemy.sql import ColumnElement

from app.db import SessionLocal
from app.game.models import GameMove, SoloGameRow
from app.identity.models import PasswordResetToken, User, UserSession
from app.identity.reset import DAY
from app.live.log import log_failure
from app.live.models import ENDED_STATUSES, LiveGame, LiveMove, LiveSeat
from app.tournaments.models import TournamentEntry, TournamentMove, TournamentRow

INTERVAL = timedelta(hours=1)
BATCH = 200
# Between batches, so that a long backlog does not crowd out requests.
PAUSE_SECONDS = 0.1
# Nothing this new is removed.
GRACE = timedelta(days=1)
# Accepted moves are kept to answer a resend, which comes within moments.
MOVES_KEPT_FOR = timedelta(days=7)


async def _remove(model: type, where: ColumnElement[bool]) -> int:
    """Deletes the matching rows, a batch and a transaction at a time."""
    key = tuple_(*model.__table__.primary_key.columns)
    removed = 0
    while True:
        async with SessionLocal() as db, db.begin():
            # A row somebody else is changing is left for the next round.
            batch = (
                select(*model.__table__.primary_key.columns)
                .where(where)
                .limit(BATCH)
                .with_for_update(skip_locked=True)
            )
            count = (await db.execute(delete(model).where(key.in_(batch)))).rowcount
        removed += count
        if count < BATCH:
            return removed
        await asyncio.sleep(PAUSE_SECONDS)


async def tick() -> None:
    now = datetime.now(UTC)
    await _remove(UserSession, UserSession.expires_at <= now)
    # Those of the last day, used or not, are the count of emails sent (identity/reset.py).
    await _remove(
        PasswordResetToken,
        (PasswordResetToken.expires_at <= now) & (PasswordResetToken.created_at <= now - DAY),
    )
    await _remove(
        User,
        User.username.is_(None)
        & (User.created_at < now - GRACE)
        & ~exists().where(UserSession.user_id == User.id, UserSession.expires_at > now),
    )
    # A game whose players are all gone is in nobody's history.
    await _remove(
        LiveGame,
        LiveGame.status.in_(ENDED_STATUSES)
        & (LiveGame.ended_at < now - GRACE)
        & ~exists().where(LiveSeat.game_id == LiveGame.id, LiveSeat.user_id.is_not(None)),
    )
    old = now - MOVES_KEPT_FOR
    await _remove(
        GameMove,
        GameMove.game_id.in_(select(SoloGameRow.id).where(SoloGameRow.ended_at < old)),
    )
    await _remove(
        LiveMove,
        LiveMove.game_id.in_(select(LiveGame.id).where(LiveGame.ended_at < old)),
    )
    await _remove(
        TournamentMove,
        TournamentMove.entry_id.in_(
            select(TournamentEntry.id)
            .join(TournamentRow, TournamentRow.id == TournamentEntry.tournament_id)
            .where(TournamentRow.ends_at < old)
        ),
    )


async def run() -> None:
    while True:
        try:
            await tick()
        except Exception as error:
            log_failure("The clean-up failed", error)
        await asyncio.sleep(INTERVAL.total_seconds())
