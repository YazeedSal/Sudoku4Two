"""Serves the built website. Only when WEB_DIR is set: development uses Vite.

The files are read into memory at startup (well under 1 MB) and looked up by their exact
path, so no request reaches the file system.
"""

import gzip
import hashlib
from dataclasses import dataclass
from pathlib import Path

from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json",
    ".xml": "application/xml",
}
# Asked for again every time, so that a new version is noticed.
_CHECKED = ("/index.html", "/sw.js", "/manifest.webmanifest")


@dataclass(frozen=True)
class File:
    body: bytes
    compressed: bytes | None
    headers: dict[str, str]


def load(directory: Path) -> dict[str, File]:
    files = {}
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        name = "/" + path.relative_to(directory).as_posix()
        body = path.read_bytes()
        kind = _TYPES.get(path.suffix, "application/octet-stream")
        compressed = None if kind == "image/png" else gzip.compress(body, 9, mtime=0)
        if name in _CHECKED:
            cache = "no-cache"
        elif name.startswith("/assets/"):
            # Vite puts a hash of the content in the name.
            cache = "public, max-age=31536000, immutable"
        else:
            cache = "public, max-age=3600"
        headers = {
            "content-type": kind,
            "cache-control": cache,
            "etag": f'W/"{hashlib.sha256(body).hexdigest()[:16]}"',
            "vary": "Accept-Encoding",
        }
        if compressed is not None and len(compressed) >= len(body):
            compressed = None
        files[name] = File(body, compressed, headers)
    if "/index.html" not in files:
        raise RuntimeError(f"WEB_DIR has no index.html: {directory}")
    return files


class SiteMiddleware:
    """Answers GET and HEAD for everything outside /api."""

    def __init__(self, app: ASGIApp, files: dict[str, File]) -> None:
        self.app = app
        self.files = files

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in ("GET", "HEAD")
            or scope["path"] == "/api"
            or scope["path"].startswith("/api/")
        ):
            return await self.app(scope, receive, send)
        await self._answer(scope)(scope, receive, send)

    def _answer(self, scope: Scope) -> Response:
        path = scope["path"]
        file = self.files.get(path)
        if file is None:
            # A file of an older build is gone; every other address is a page of the site.
            if path.startswith("/assets/"):
                return Response("Not found", 404, media_type="text/plain")
            file = self.files["/index.html"]
        request = Headers(scope=scope)
        if request.get("if-none-match") == file.headers["etag"]:
            return Response(status_code=304, headers=file.headers)
        if file.compressed is not None and "gzip" in request.get("accept-encoding", ""):
            return Response(file.compressed, headers={**file.headers, "content-encoding": "gzip"})
        return Response(file.body, headers=file.headers)
