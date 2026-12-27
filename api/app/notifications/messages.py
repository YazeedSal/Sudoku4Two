"""What one player is to be told, however it reaches them."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol


@dataclass(frozen=True)
class Notification:
    user_id: uuid.UUID
    title: str
    body: str
    path: str
    """Where it leads: a path inside the site."""
    replaces: str
    """A later notification with the same value takes the place of this one."""
    lifetime: timedelta
    """After this it is not worth delivering any more."""


class Channel(Protocol):
    """A way of delivery: Web Push now, the phone app's own later."""

    def available(self) -> bool:
        """Whether it is set up at all."""

    async def deliver(self, notification: Notification) -> None:
        """Sends to every device of the player that this channel knows. May take long."""
