"""A WebSocket client that drives the ASGI app in the test's own event loop.

Every message received is recorded, and checked against the contract.
"""

import asyncio
import json

from app.contract.live import server_message
from app.main import app

WAIT = 5.0


class Closed(Exception):
    pass


class Socket:
    def __init__(self, game_id: str, cookie: str | None, origin: str | None, ip: str) -> None:
        headers = [(b"host", b"test")]
        if origin:
            headers.append((b"origin", origin.encode()))
        if cookie:
            headers.append((b"cookie", f"__Host-session={cookie}".encode()))
        path = f"/api/live/{game_id}"
        self.scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "wss",
            "path": path,
            "raw_path": path.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": headers,
            "client": (ip, 1234),
            "server": ("test", 443),
            "subprotocols": [],
        }
        self.log: list[dict] = []
        self.close_code: int | None = None
        self.accepted = False
        self.reading = asyncio.Event()
        """Cleared to play a receiver that does not take its messages."""
        self.reading.set()
        self._to_app: asyncio.Queue = asyncio.Queue()
        self._inbox: asyncio.Queue = asyncio.Queue()
        self._to_app.put_nowait({"type": "websocket.connect"})
        self.task = asyncio.create_task(app(self.scope, self._to_app.get, self._receive_from_app))

    async def _receive_from_app(self, event: dict) -> None:
        if event["type"] == "websocket.accept":
            self.accepted = True
        elif event["type"] == "websocket.send":
            await self.reading.wait()
            message = json.loads(event["text"])
            server_message.validate_json(event["text"])
            self.log.append(message)
            self._inbox.put_nowait(message)
        elif event["type"] == "websocket.close":
            self.close_code = event.get("code", 1000)
            self._inbox.put_nowait(None)
            self._to_app.put_nowait({"type": "websocket.disconnect", "code": self.close_code})

    def send_text(self, text: str) -> None:
        self._to_app.put_nowait({"type": "websocket.receive", "text": text})

    def send_bytes(self, data: bytes) -> None:
        self._to_app.put_nowait({"type": "websocket.receive", "bytes": data})

    def send(self, type: str, **fields) -> None:
        self.send_text(json.dumps({"type": type, **fields}))

    async def receive(self) -> dict:
        message = await asyncio.wait_for(self._inbox.get(), WAIT)
        if message is None:
            self._inbox.put_nowait(None)
            raise Closed(self.close_code)
        return message

    async def expect(self, type: str) -> dict:
        """The next message, which must be of this type."""
        message = await self.receive()
        assert message["type"] == type, message
        return message

    async def flush(self) -> list[dict]:
        """Everything sent to this client before the server answered a ping."""
        self.send("ping", ping_id=999)
        messages = []
        while (message := await self.receive())["type"] != "pong":
            messages.append(message)
        return messages

    async def nothing(self) -> None:
        assert await self.flush() == []

    async def closed(self) -> int:
        """Reads until the server closes, and returns the close code."""
        with_close = asyncio.wait_for(asyncio.shield(self.task), WAIT)
        await with_close
        return self.close_code

    async def drop(self, code: int = 1006) -> None:
        """The client goes away. Returns when the server has dealt with it."""
        self._to_app.put_nowait({"type": "websocket.disconnect", "code": code})
        await asyncio.wait_for(self.task, WAIT)

    async def kill(self) -> None:
        """The process dies under the connection: no clean-up runs."""
        self.task.cancel()
        try:
            await self.task
        except asyncio.CancelledError:
            pass
