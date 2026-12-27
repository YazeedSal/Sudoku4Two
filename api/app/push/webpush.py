"""Delivery by the Web Push standard (RFC 8030), encrypted (RFC 8291) and signed (RFC 8292).

The encryption is http-ece's and the signature py-vapid's, both of the web-push-libs
project; only the request itself is made here, so that it can be limited.
"""

import asyncio
import hashlib
import json
import logging
import os
import ssl
import time
import uuid
from urllib.parse import urlsplit

import http_ece
import httpx
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import delete

from app.config import settings
from app.db import SessionLocal
from app.live.log import log_failure
from app.notifications.messages import Notification
from app.push import guard, keys, subscriptions
from app.push.models import PushSubscription

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5.0
# Also for a service that answers, but byte by byte.
TOTAL_SECONDS = 10.0
# Waits before the second and third try.
RETRY_SECONDS = (2.0, 10.0)
LONGEST_WAIT = 30.0
AT_ONCE = 20
# A big tournament starts hundreds of deliveries: they must not use up the database connections.
LOOKUPS_AT_ONCE = 3
SIGNATURE_SECONDS = 12 * 60 * 60


def encrypt(data: bytes, p256dh: str, auth: str) -> bytes:
    """For the holder of the browser's private key only. New keys and salt every time."""
    return http_ece.encrypt(
        data,
        salt=os.urandom(16),
        private_key=ec.generate_private_key(ec.SECP256R1()),
        dh=keys.unb64(p256dh),
        auth_secret=keys.unb64(auth),
        version="aes128gcm",
    )


def payload(notification: Notification) -> bytes:
    """Only what is shown, and where it leads."""
    return json.dumps(
        {"title": notification.title, "body": notification.body, "path": notification.path},
        separators=(",", ":"),
    ).encode()


def topic(notification: Notification) -> str:
    """At most 32 base64url characters, and no id readable in them."""
    return keys.b64(hashlib.sha256(notification.replaces.encode()).digest()[:24])


class WebPushChannel:
    def __init__(self) -> None:
        self.policy = guard.PushServiceOnly()
        self.retry_seconds = RETRY_SECONDS
        self.timeout = TIMEOUT_SECONDS
        self._slots: asyncio.Semaphore | None = None
        self._lookups = asyncio.Semaphore(LOOKUPS_AT_ONCE)
        self._tls: ssl.SSLContext | None = None

    def available(self) -> bool:
        return bool(settings.vapid_private_key.get_secret_value())

    async def deliver(self, notification: Notification) -> None:
        vapid = keys.signer()
        if vapid is None:
            return
        async with self._lookups, SessionLocal() as db:
            found = await subscriptions.of_user(db, notification.user_id)
        if not found:
            return
        self._slots = self._slots or asyncio.Semaphore(AT_ONCE)
        results = await asyncio.gather(
            *(self._send(vapid, s, notification) for s in found), return_exceptions=True
        )
        for error in results:
            if isinstance(error, Exception):
                log_failure("Could not send a push message", error)

    async def _send(self, vapid, subscription, notification: Notification) -> None:
        ends = time.monotonic() + notification.lifetime.total_seconds()
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(subscription.endpoint))
        body = encrypt(payload(notification), subscription.p256dh, subscription.auth)
        for attempt in range(len(self.retry_seconds) + 1):
            left = int(ends - time.monotonic())
            if left <= 0:
                return
            headers = {
                **vapid.sign(
                    {
                        "aud": origin,
                        "sub": keys.subject(),
                        "exp": int(time.time()) + SIGNATURE_SECONDS,
                    }
                ),
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(left),
                "Topic": topic(notification),
                "Urgency": "high",
            }
            async with self._slots:
                status, retry_after = await self._post(subscription.endpoint, headers, body)
            if status is not None and 200 <= status < 300:
                return
            if status in (404, 410):
                await self._forget(subscription.id, subscription.endpoint)
                return
            # None: no answer. Anything else that is not asked to be tried again is final.
            if status is not None and status != 429 and status < 500:
                log.warning("A push service refused a message with status %s", status)
                return
            if attempt < len(self.retry_seconds):
                wait = self.retry_seconds[attempt]
                if retry_after is not None:
                    wait = max(wait, min(retry_after, LONGEST_WAIT))
                await asyncio.sleep(wait)
        log.warning("Gave up on a push message (last status %s)", status)

    async def _post(
        self, endpoint: str, headers: dict[str, str], body: bytes
    ) -> tuple[int | None, float | None]:
        """The status and Retry-After. The reply's body is never read."""
        try:
            async with asyncio.timeout(TOTAL_SECONDS):
                if not await self.policy.reachable(endpoint):
                    log.warning("A push address is not allowed or leads nowhere public")
                    return 400, None
                # Made once: reading the certificates holds up the whole server for a moment.
                self._tls = self._tls or httpx.create_ssl_context(trust_env=False)
                async with (
                    httpx.AsyncClient(
                        verify=self._tls,
                        timeout=self.timeout,
                        follow_redirects=False,
                        trust_env=False,
                    ) as client,
                    client.stream("POST", endpoint, headers=headers, content=body) as response,
                ):
                    after = response.headers.get("retry-after", "")
                    return response.status_code, float(after) if after.isdigit() else None
        except (httpx.HTTPError, OSError, TimeoutError):
            return None, None

    async def _forget(self, subscription_id: uuid.UUID, endpoint: str) -> None:
        async with SessionLocal() as db, db.begin():
            await db.execute(
                delete(PushSubscription).where(
                    PushSubscription.id == subscription_id, PushSubscription.endpoint == endpoint
                )
            )
