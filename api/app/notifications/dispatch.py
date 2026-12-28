"""Sends notifications in the background, after what caused them is committed.

Nothing here is awaited by a request: a slow or failing channel costs the caller nothing.
What is waiting to be sent is in memory, so a restart loses it.
"""

import asyncio
import uuid
from collections.abc import Coroutine

from app.db import SessionLocal
from app.identity import ratelimit as limits
from app.live.log import log_failure
from app.notifications import rules
from app.notifications.messages import Channel, Notification

SECONDS = 5.0
MAX_PENDING = 5000


class Dispatcher:
    def __init__(self) -> None:
        self.channels: list[Channel] = []
        self._tasks: set[asyncio.Task] = set()

    def available(self) -> bool:
        return any(channel.available() for channel in self.channels)

    def submit(self, work: Coroutine) -> None:
        if len(self._tasks) >= MAX_PENDING:
            work.close()
            log_failure("A notification was dropped", OverflowError())
            return
        task = asyncio.create_task(self._guarded(work))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _guarded(self, work: Coroutine) -> None:
        try:
            await work
        except Exception as error:
            log_failure("Could not send a notification", error)

    async def deliver(self, notification: Notification) -> None:
        for channel in self.channels:
            if channel.available():
                await channel.deliver(notification)

    async def drain(self) -> None:
        """Waits until everything submitted is done."""
        while tasks := list(self._tasks):
            await asyncio.gather(*tasks, return_exceptions=True)
            # If all were done already, that did not let their own callbacks run: without
            # this the loop would never end.
            self._tasks.difference_update(tasks)

    async def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        await self.drain()


dispatcher = Dispatcher()


async def _send_invite(invite_id: uuid.UUID) -> None:
    async with SessionLocal() as db:
        notification = await rules.invite(db, invite_id)
    if notification is not None:
        await dispatcher.deliver(notification)


def invite_sent(invite_id: uuid.UUID, from_user: uuid.UUID, to_user: uuid.UUID) -> None:
    """Call after the invite is committed."""
    if not dispatcher.available():
        return
    key = f"{from_user} {to_user}"
    if limits.rate_limiter.hit(limits.INVITE_NOTES_PER_PAIR, key) is None:
        dispatcher.submit(_send_invite(invite_id))


def _send_all(notifications: list[Notification]) -> None:
    for notification in notifications:
        dispatcher.submit(dispatcher.deliver(notification))


async def _send_early_start(tournament_id: uuid.UUID) -> None:
    async with SessionLocal() as db, db.begin():
        found = await rules.early_start(db, tournament_id)
    _send_all(found)


def started_early(tournament_id: uuid.UUID) -> None:
    """Call after the new start time is committed."""
    if dispatcher.available():
        dispatcher.submit(_send_early_start(tournament_id))


async def tick() -> None:
    """Hands over the reminders that are due."""
    if not dispatcher.available():
        return
    async with SessionLocal() as db, db.begin():
        found = await rules.due_reminders(db)
    _send_all(found)


async def run() -> None:
    while True:
        try:
            await tick()
        except Exception as error:
            log_failure("The reminder task failed", error)
        await asyncio.sleep(SECONDS)
