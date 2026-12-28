import gzip

import pytest
from httpx import ASGITransport, AsyncClient

from app import site
from app.config import Settings, settings
from app.guard import MAX_BODY_BYTES, ClientAddressMiddleware


@pytest.mark.parametrize(
    "given, used",
    [
        ("postgresql://u:p%40w@host:5432/db", "postgresql+asyncpg://u:p%40w@host:5432/db"),
        ("postgres://u@host/db?sslmode=require", "postgresql+asyncpg://u@host/db?ssl=require"),
        ("postgresql+asyncpg://u@host/db", "postgresql+asyncpg://u@host/db"),
    ],
)
def test_the_database_url_hosts_give_is_taken(given, used):
    assert Settings(_env_file=None, database_url=given).database_url == used


def test_the_public_address_can_come_from_render(monkeypatch):
    monkeypatch.delenv("PUBLIC_URL")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com")
    assert Settings(_env_file=None).public_url == "https://x.onrender.com"
    monkeypatch.setenv("PUBLIC_URL", "https://own.example")
    assert Settings(_env_file=None).public_url == "https://own.example"


async def test_security_headers(client):
    response = await client.get("/api/nowhere")
    assert response.status_code == 404
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["strict-transport-security"].startswith("max-age=")


async def test_large_bodies_are_refused(client):
    async def chunks():
        for _ in range(MAX_BODY_BYTES // 1000 + 1):
            yield b" " * 1000

    for content in (b" " * (MAX_BODY_BYTES + 1), chunks()):
        response = await client.post("/api/auth/sign-in", content=content)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "validation_error"


async def test_the_visitor_address_comes_only_from_the_named_header(monkeypatch):
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["client"][0])

    async def ask(headers):
        scope = {"type": "http", "client": ("10.0.0.1", 1), "headers": headers}
        await ClientAddressMiddleware(app)(scope, None, None)

    spoofed = [(b"x-forwarded-for", b"1.1.1.1"), (b"cf-connecting-ip", b"2001:db8::7")]
    await ask(spoofed)
    monkeypatch.setattr(settings, "client_ip_header", "CF-Connecting-IP")
    await ask(spoofed)
    await ask([(b"cf-connecting-ip", b"nonsense")])
    assert seen == ["10.0.0.1", "2001:db8::7", "10.0.0.1"]


@pytest.fixture
async def website(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html>" + "page " * 100)
    (tmp_path / "sw.js").write_text("// worker")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-abc.js").write_text("let a = 1\n" * 100)
    (tmp_path.parent / "secret").write_text("secret")

    async def api(scope, receive, send):
        await send({"type": "http.response.start", "status": 418, "headers": []})
        await send({"type": "http.response.body", "body": b"api"})

    app = site.SiteMiddleware(api, site.load(tmp_path))
    async with AsyncClient(transport=ASGITransport(app), base_url="https://test") as client:
        yield client


async def test_the_built_website(website):
    for path in ("/", "/levels/easy/3", "/api-not", "/../secret", "/%2e%2e/secret"):
        response = await website.get(path)
        assert response.text.startswith("<!doctype html>"), path
        assert response.headers["cache-control"] == "no-cache"
    assert (await website.get("/sw.js")).headers["cache-control"] == "no-cache"

    asset = await website.get("/assets/app-abc.js", headers={"accept-encoding": "identity"})
    assert "immutable" in asset.headers["cache-control"]
    assert "content-encoding" not in asset.headers
    packed = await website.get("/assets/app-abc.js")
    assert packed.headers["content-encoding"] == "gzip"
    assert packed.text == asset.text
    assert int(packed.headers["content-length"]) == len(gzip.compress(asset.content, 9, mtime=0))
    again = await website.get("/", headers={"if-none-match": response.headers["etag"]})
    assert again.status_code == 304

    assert (await website.head("/")).status_code == 200
    assert (await website.get("/assets/gone.js")).status_code == 404
    for response in (
        await website.get("/api/nowhere"),
        await website.get("/api"),
        await website.post("/levels"),
    ):
        assert response.status_code == 418
