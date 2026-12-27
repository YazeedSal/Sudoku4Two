"""A push service of our own on this machine, and browsers that subscribe to it.

Nothing here leaves the computer. The server's address guard only lets the real push
services through, so the tests replace it, in code, with one that lets this one through.
"""

import asyncio
import json
import os
from dataclasses import dataclass, field

import http_ece
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import SecretStr

from app.config import settings
from app.notifications import dispatch
from app.push import keys
from app.push.routes import channel
from tests.identity.conftest import outbox, sql  # noqa: F401  (fixtures)


@dataclass
class Received:
    path: str
    headers: dict[str, str]
    body: bytes


@dataclass
class FakeService:
    url: str = ""
    requests: list[Received] = field(default_factory=list)
    # Per path: the statuses still to answer with, then 201.
    answers: dict[str, list[int]] = field(default_factory=dict)
    delay: float = 0
    headers: dict[str, str] = field(default_factory=dict)

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            path = head[0].split()[1]
            headers = {k.lower(): v.strip() for k, v in (h.split(":", 1) for h in head[1:] if h)}
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            self.requests.append(Received(path, headers, body))
            await asyncio.sleep(self.delay)
            waiting = self.answers.get(path)
            status = waiting.pop(0) if waiting else 201
            extra = "".join(f"{k}: {v}\r\n" for k, v in self.headers.items())
            writer.write(
                f"HTTP/1.1 {status} X\r\n{extra}Content-Length: 0\r\n"
                "Connection: close\r\n\r\n".encode()
            )
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()


class LocalPolicy:
    def __init__(self, url: str) -> None:
        self.url = url

    def allows(self, endpoint: str) -> bool:
        return endpoint.startswith(self.url + "/")

    async def reachable(self, endpoint: str) -> bool:
        return self.allows(endpoint)


@pytest.fixture
def vapid(monkeypatch) -> str:
    key = keys.new_private_key()
    monkeypatch.setattr(settings, "vapid_private_key", SecretStr(key))
    return key


@pytest_asyncio.fixture(loop_scope="session")
async def service(vapid, monkeypatch):
    fake = FakeService()
    server = await asyncio.start_server(fake.serve, "127.0.0.1", 0)
    fake.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    monkeypatch.setattr(channel(), "policy", LocalPolicy(fake.url))
    monkeypatch.setattr(channel(), "retry_seconds", (0.0, 0.0))
    monkeypatch.setattr(channel(), "_slots", None)
    yield fake
    await dispatch.dispatcher.close()
    server.close()


class Browser:
    """One device: its address at the push service and the keys only it has."""

    def __init__(self, service: FakeService, name: str) -> None:
        self.service = service
        self.path = f"/push/{name}"
        self.endpoint = service.url + self.path
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.secret = os.urandom(16)

    def subscription(self, replaces: str | None = None) -> dict:
        public = self.private.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        return {
            "endpoint": self.endpoint,
            "keys": {"p256dh": keys.b64(public), "auth": keys.b64(self.secret)},
            "replaces": replaces,
        }

    async def subscribe(self, client, replaces: str | None = None) -> None:
        response = await client.post("/api/push/subscriptions", json=self.subscription(replaces))
        assert response.status_code == 200, response.text

    def requests(self) -> list[Received]:
        return [r for r in self.service.requests if r.path == self.path]

    async def received(self) -> list[dict]:
        """What this device was sent, decrypted, once everything has been sent."""
        await dispatch.dispatcher.drain()
        return [
            json.loads(
                http_ece.decrypt(
                    r.body, private_key=self.private, auth_secret=self.secret, version="aes128gcm"
                )
            )
            for r in self.requests()
        ]


@pytest.fixture
def browser(service):
    def make(name: str) -> Browser:
        return Browser(service, name)

    return make
