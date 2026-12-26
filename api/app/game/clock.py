"""Playing time, measured by the server.

The clock runs from the start of a game until it ends, except while paused. A browser
that goes away cannot say so, therefore time is counted from one request on the game to
the next, and never more than IDLE_CAP for one such gap. Closing the tab costs at most
that much; thinking for less than it between two moves is counted in full.
"""

from datetime import UTC, datetime, timedelta

IDLE_CAP = timedelta(minutes=5)


def now() -> datetime:
    """The server's time. Tests replace this."""
    return datetime.now(UTC)


def counted_ms(since: datetime, until: datetime) -> int:
    gap = min(max(until - since, timedelta(0)), IDLE_CAP)
    return gap // timedelta(milliseconds=1)
