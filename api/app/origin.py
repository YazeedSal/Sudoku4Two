"""Protection against requests made by other websites with the visitor's cookie.

Browsers send an Origin header with every state-changing request and every
WebSocket handshake, and a page cannot forge it. Anything that is not on the
list, or has no Origin at all, is refused.
"""

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings
from app.errors import error_response

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_DEFAULT_PORTS = {"http": 80, "https": 443}


def _normalise(url: str) -> str | None:
    """scheme://host[:port] as a browser writes it, or None."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        return None
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    suffix = "" if port in (None, _DEFAULT_PORTS[parts.scheme]) else f":{port}"
    return f"{parts.scheme}://{host}{suffix}"


def origin_allowed(origin: str | None) -> bool:
    if origin is None:
        return False
    allowed = settings.allowed_origins or [settings.public_url]
    return origin in {_normalise(url) for url in allowed} - {None}


class OriginCheckMiddleware:
    """Checks every state-changing HTTP request and every WebSocket handshake."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        websocket = scope["type"] == "websocket"
        if websocket or (scope["type"] == "http" and scope["method"] not in _SAFE_METHODS):
            if not origin_allowed(Headers(scope=scope).get("origin")):
                if websocket:
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    response = error_response(403, "forbidden", "This origin is not allowed.")
                    await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
