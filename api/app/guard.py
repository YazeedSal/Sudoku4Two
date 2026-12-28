"""What every request passes through: the visitor's address, a size limit, security headers."""

import ipaddress

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.errors import error_response

MAX_BODY_BYTES = 64 * 1024
"""Far above the largest request of the contract."""

# 'self' covers the service worker, the manifest and the WebSocket of the same host.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    # Nothing about our addresses, which can carry codes, goes to other sites.
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
}


class ClientAddressMiddleware:
    """Behind the host's proxy, takes the visitor's address from the header it writes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and settings.client_ip_header:
            value = Headers(scope=scope).get(settings.client_ip_header, "")
            try:
                ipaddress.ip_address(value)
            except ValueError:
                pass
            else:
                scope = {**scope, "client": (value, 0)}
        await self.app(scope, receive, send)


class BodyLimitMiddleware:
    """Refuses large /api request bodies, with or without a Content-Length."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        too_large = error_response(413, "validation_error", "The request is too large.")
        length = Headers(scope=scope).get("content-length", "")
        if length.isdecimal() and int(length) > MAX_BODY_BYTES:
            return await too_large(scope, receive, send)
        # Read here, so that what is over the limit never reaches the application.
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                return await too_large(scope, receive, send)
        read: list[Message] = [{"type": "http.request", "body": bytes(body)}]

        async def replay() -> Message:
            return read.pop() if read else await receive()

        await self.app(scope, replay, send)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                # FastAPI's own /docs, in development, loads its scripts from elsewhere.
                if settings.web_dir is None and scope["path"] in ("/docs", "/redoc"):
                    del headers["Content-Security-Policy"]
                if settings.app_env != "development":
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        await self.app(scope, receive, send_with_headers)
