"""Who is told what, and when. Nothing here knows how it is delivered."""

import math
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.game import clock
from app.identity.models import User
from app.notifications.messages import Notification
from app.notifications.models import NotificationPreference, TournamentReminder
from app.social import friends, invites, presence
from app.social.models import RoomInvite
from app.social.words import invite_text
from app.tournaments.models import TournamentEntry, TournamentRow

REMIND_BEFORE = timedelta(minutes=10)
INVITE_LIFETIME = timedelta(minutes=10)


async def invite(db: AsyncSession, invite_id: uuid.UUID) -> Notification | None:
    """For the receiver of a new invite; None if they are not to be told."""
    to_user = await db.scalar(select(RoomInvite.to_user).where(RoomInvite.id == invite_id))
    if to_user is None:
        return None
    found = await invites.still_open(db, invite_id, to_user)
    if found is None:
        return None
    row, game = found
    # Blocking and removing end the friendship.
    if not await friends.are_friends(db, row.from_user, to_user):
        return None
    preference = await db.get(NotificationPreference, to_user)
    if preference is not None and not preference.invites:
        return None
    # The notice on the page is enough for somebody who is looking at it.
    if presence.visible(to_user):
        return None
    sender = await db.scalar(select(User.display_name).where(User.id == row.from_user))
    return Notification(
        user_id=to_user,
        title="Game invite",
        body=invite_text(sender, game.mode, game.difficulty),
        path=f"/friends?invite={row.id}",
        replaces=f"invite:{row.from_user}:{to_user}",
        lifetime=INVITE_LIFETIME,
    )


def _reminder(tournament: TournamentRow, user_id: uuid.UUID, now: datetime) -> Notification:
    left = tournament.starts_at - now
    if left <= timedelta(minutes=1):
        when = "is starting now"
    else:
        when = f"starts in {math.ceil(left / timedelta(minutes=1))} minutes"
    return Notification(
        user_id=user_id,
        title="Tournament",
        body=f"{tournament.name} {when}.",
        path=f"/tournaments/{tournament.id}",
        replaces=f"tournament:{tournament.id}",
        lifetime=max(left, timedelta(0)) + timedelta(minutes=1),
    )


async def _claim(
    db: AsyncSession, tournament: TournamentRow, user_ids: list[uuid.UUID], now: datetime
) -> list[Notification]:
    """Records the reminders that are still owed and returns them. The caller commits."""
    if not user_ids:
        return []
    silenced = set(
        await db.scalars(
            select(NotificationPreference.user_id).where(
                NotificationPreference.user_id.in_(user_ids),
                NotificationPreference.tournaments.is_(False),
            )
        )
    )
    wanted = [user_id for user_id in user_ids if user_id not in silenced]
    if not wanted:
        return []
    claimed = await db.scalars(
        insert(TournamentReminder)
        .values(
            [
                {"tournament_id": tournament.id, "user_id": user_id, "created_at": now}
                for user_id in wanted
            ]
        )
        .on_conflict_do_nothing()
        .returning(TournamentReminder.user_id)
    )
    return [_reminder(tournament, user_id, now) for user_id in claimed]


def _not_reminded():
    return ~(
        select(TournamentReminder.user_id)
        .where(
            TournamentReminder.tournament_id == TournamentEntry.tournament_id,
            TournamentReminder.user_id == TournamentEntry.user_id,
        )
        .exists()
    )


async def due_reminders(db: AsyncSession) -> list[Notification]:
    """For tournaments that start within REMIND_BEFORE. The caller commits, then sends.

    Computed from what is stored, so a restart neither forgets nor repeats one.
    """
    now = clock.now()
    rows = await db.execute(
        select(TournamentRow, func.array_agg(TournamentEntry.user_id))
        .join(TournamentEntry, TournamentEntry.tournament_id == TournamentRow.id)
        .where(
            TournamentRow.cancelled_at.is_(None),
            TournamentRow.starts_at > now,
            TournamentRow.starts_at <= now + REMIND_BEFORE,
            # Whoever joined later than this is on the site anyway.
            TournamentEntry.created_at < TournamentRow.starts_at - REMIND_BEFORE,
            TournamentEntry.user_id.is_not(None),
            _not_reminded(),
        )
        .group_by(TournamentRow.id)
    )
    found = []
    for tournament, user_ids in rows.all():
        found += await _claim(db, tournament, user_ids, now)
    return found


async def early_start(db: AsyncSession, tournament_id: uuid.UUID) -> list[Notification]:
    """The host started before the time: everybody else who has not heard of it yet is told,
    however late they joined, as they were waiting for a later time. The caller commits."""
    tournament = await db.get(TournamentRow, tournament_id)
    if tournament is None or tournament.cancelled_at is not None:
        return []
    now = clock.now()
    if tournament.host_id is not None:
        # The host has just pressed the button: recorded as told, and sent nothing.
        await db.execute(
            insert(TournamentReminder)
            .values(tournament_id=tournament_id, user_id=tournament.host_id, created_at=now)
            .on_conflict_do_nothing()
        )
    user_ids = list(
        await db.scalars(
            select(TournamentEntry.user_id).where(
                TournamentEntry.tournament_id == tournament_id,
                TournamentEntry.user_id.is_not(None),
                _not_reminded(),
            )
        )
    )
    return await _claim(db, tournament, user_ids, now)
