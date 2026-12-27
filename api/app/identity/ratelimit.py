"""Rate limits, kept in the memory of this process.

Limits: they start again when the server restarts, and each worker process
counts for itself. For more than one process, give RateLimiter a shared store.

The client address is the one the ASGI server reports. No header is read here.
Uvicorn replaces the address with X-Forwarded-For only for connections from the
proxies in --forwarded-allow-ips (default 127.0.0.1). Behind a proxy on another
machine that option must name it, or all visitors share one limit.
"""

import ipaddress
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from fastapi import Request

from app.errors import ApiError


@dataclass(frozen=True)
class Limit:
    name: str
    count: int
    seconds: int


MINUTES = 60
HOUR = 60 * MINUTES

GUEST_PER_IP = Limit("guest-ip", 20, HOUR)
SIGN_UP_PER_IP = Limit("sign-up-ip", 10, HOUR)
SIGN_IN_PER_IP = Limit("sign-in-ip", 30, 15 * MINUTES)
SIGN_IN_PER_IP_AND_NAME = Limit("sign-in-ip-name", 10, 15 * MINUTES)
# Slows guessing from many addresses; the price is that others can use it up for someone.
SIGN_IN_PER_NAME = Limit("sign-in-name", 50, 15 * MINUTES)
RESET_REQUEST_PER_IP = Limit("reset-ip", 10, HOUR)
RESET_REQUEST_PER_EMAIL = Limit("reset-email", 3, HOUR)
# Emails really sent, so that Brevo's free plan (300 a day) is not used up. Reaching it is
# silent: the answer to a request never depends on it.
RESET_MAILS_PER_DAY = Limit("reset-mail-all", 250, 24 * HOUR)
RESET_PER_IP = Limit("reset-confirm-ip", 20, HOUR)
PASSWORD_CHECK_PER_USER = Limit("password-user", 10, 15 * MINUTES)
# Far above what a person does, also when undo sends several moves at once.
MOVES_PER_USER = Limit("move-user", 600, MINUTES)
# Far above what a person reads, also one who follows hint after hint.
HINTS_PER_USER = Limit("hint-user", 90, MINUTES)
GAME_STARTS_PER_USER = Limit("game-start-user", 60, 10 * MINUTES)
# Offline play. A device sends its waiting results one after another.
OFFLINE_DOWNLOADS_PER_USER = Limit("offline-download-user", 30, 10 * MINUTES)
OFFLINE_RESULTS_PER_USER = Limit("offline-result-user", 120, 10 * MINUTES)
# Rooms. Lookups and failed joins are limited so that join codes cannot be guessed.
ROOM_CREATES_PER_USER = Limit("room-create-user", 30, 10 * MINUTES)
ROOM_LOOKUPS_PER_USER = Limit("room-lookup-user", 30, 10 * MINUTES)
ROOM_LOOKUPS_PER_IP = Limit("room-lookup-ip", 60, 10 * MINUTES)
FAILED_JOINS_PER_USER = Limit("room-join-failed-user", 20, 10 * MINUTES)
FAILED_JOINS_PER_IP = Limit("room-join-failed-ip", 40, 10 * MINUTES)
LIVE_CONNECTS_PER_USER = Limit("live-connect-user", 60, MINUTES)
# Quick match. A new search (not the polls that keep one going) counts as a start.
MATCH_STARTS_PER_USER = Limit("match-start-user", 20, 10 * MINUTES)
MATCH_STARTS_PER_IP = Limit("match-start-ip", 120, 10 * MINUTES)
MATCH_POLLS_PER_USER = Limit("match-poll-user", 90, MINUTES)
REACTIONS_PER_USER = Limit("reaction-user", 5, 10)
# Friends. Requests are limited so that usernames and invite codes cannot be searched.
FRIEND_REQUESTS_PER_USER = Limit("friend-request-user", 30, HOUR)
FRIEND_REQUESTS_PER_IP = Limit("friend-request-ip", 60, HOUR)
INVITE_CODE_RENEWALS_PER_USER = Limit("invite-code-user", 10, HOUR)
ROOM_INVITES_PER_USER = Limit("room-invite-user", 30, 10 * MINUTES)
PUSH_SUBSCRIBES_PER_USER = Limit("push-subscribe-user", 20, 10 * MINUTES)
# Inviting again after a dismissal must not become a way to ring somebody's phone all day.
INVITE_NOTES_PER_PAIR = Limit("invite-note-pair", 5, 10 * MINUTES)
LEADERBOARD_PER_USER = Limit("leaderboard-user", 120, 10 * MINUTES)


class RateLimiter(Protocol):
    def hit(self, limit: Limit, key: str) -> int | None:
        """Counts one attempt. Returns None, or the seconds to wait if it is refused."""

    def exhausted(self, limit: Limit, key: str) -> bool:
        """Whether the next attempt would be refused. Counts nothing."""


class MemoryRateLimiter:
    """A sliding window. Refused attempts are not counted."""

    def __init__(self, max_keys: int = 100_000) -> None:
        self._hits: dict[tuple[Limit, str], deque[float]] = {}
        self._max_keys = max_keys

    def hit(self, limit: Limit, key: str) -> int | None:
        now = time.monotonic()
        hits = self._hits.get((limit, key))
        if hits is None:
            self._make_room(now)
            hits = self._hits[(limit, key)] = deque()
        while hits and hits[0] <= now - limit.seconds:
            hits.popleft()
        if len(hits) >= limit.count:
            return math.ceil(hits[0] + limit.seconds - now)
        hits.append(now)
        return None

    def exhausted(self, limit: Limit, key: str) -> bool:
        cutoff = time.monotonic() - limit.seconds
        return sum(hit > cutoff for hit in self._hits.get((limit, key), ())) >= limit.count

    def _make_room(self, now: float) -> None:
        if len(self._hits) < self._max_keys:
            return
        for entry, hits in list(self._hits.items()):
            if not hits or hits[-1] <= now - entry[0].seconds:
                del self._hits[entry]
        while len(self._hits) >= self._max_keys:
            del self._hits[next(iter(self._hits))]

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = MemoryRateLimiter()


def client_address(request: Request) -> str:
    host = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    # One visitor usually has a whole IPv6 /64.
    if address.version == 6:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return host


def check(limit: Limit, key: str) -> None:
    wait = rate_limiter.hit(limit, key)
    if wait is not None:
        raise ApiError(
            429,
            "rate_limited",
            "Too many attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )
