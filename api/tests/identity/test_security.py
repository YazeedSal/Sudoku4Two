import logging

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from app.db import get_session
from app.identity import ratelimit
from app.identity.mail import LogMailer, NoMailer, get_mailer
from app.main import app
from app.origin import OriginCheckMiddleware, origin_allowed
from tests.identity.helpers import NEW_PASSWORD, PASSWORD, account, cookie, error, sign_up

STATE_CHANGING = [
    ("POST", "/api/auth/guest"),
    ("PATCH", "/api/auth/me"),
    ("POST", "/api/auth/sign-up"),
    ("POST", "/api/auth/sign-in"),
    ("POST", "/api/auth/sign-out"),
    ("POST", "/api/auth/sign-out-all"),
    ("POST", "/api/auth/password"),
    ("POST", "/api/auth/password-reset"),
    ("POST", "/api/auth/password-reset/confirm"),
    ("POST", "/api/auth/delete"),
]


@pytest.mark.parametrize("origin", [None, "https://evil.example", "http://test", "null"])
@pytest.mark.parametrize(("method", "path"), STATE_CHANGING)
async def test_bad_origin_is_refused(make_client, method, path, origin):
    response = await make_client(origin=origin).request(method, path, json={})
    assert error(response) == (403, "forbidden")


async def test_refused_request_changes_nothing(make_client, sql):
    await make_client(origin="https://evil.example").post("/api/auth/guest")
    assert (await sql("SELECT count(*) FROM users"))[0][0] == 0


async def test_reading_needs_no_origin(make_client):
    response = await make_client(origin=None).get("/api/auth/me")
    assert error(response) == (401, "unauthorized")


def test_origins_are_compared_as_browsers_write_them(monkeypatch):
    monkeypatch.setattr(settings, "allowed_origins", ["https://Example.com:443/", "http://a:81"])
    assert origin_allowed("https://example.com")
    assert origin_allowed("http://a:81")
    assert not origin_allowed("https://example.com.evil.example")
    assert not origin_allowed("http://example.com")
    monkeypatch.setattr(settings, "allowed_origins", [])
    monkeypatch.setattr(settings, "public_url", "http://localhost:5173/app")
    assert origin_allowed("http://localhost:5173")
    assert not origin_allowed("https://test")


@pytest.mark.parametrize(
    ("origin", "passes"), [("https://test", True), ("https://evil.example", False), (None, False)]
)
async def test_websocket_handshake_is_checked(origin, passes):
    reached, sent = [], []

    async def inner(scope, receive, send):
        reached.append(True)

    async def send(message):
        sent.append(message)

    headers = [(b"origin", origin.encode())] if origin else []
    await OriginCheckMiddleware(inner)({"type": "websocket", "headers": headers}, None, send)
    assert bool(reached) is passes
    assert sent == ([] if passes else [{"type": "websocket.close", "code": 1008}])


async def test_errors_never_repeat_what_was_sent(client):
    secret = "hunter2-SECRET"
    requests = [
        ("/api/auth/sign-up", {**account(), "password": secret, "extra": 1}),
        ("/api/auth/sign-up", {**account(), secret: 1}),
        ("/api/auth/sign-up", {**account(), "password": secret * 20}),
        ("/api/auth/sign-in", {"identifier": 1, "password": [secret]}),
        ("/api/auth/sign-in", secret),
        ("/api/auth/password-reset/confirm", {"token": secret + "!", "new_password": "x"}),
    ]
    for path, body in requests:
        response = await client.post(path, json=body)
        assert error(response) == (422, "validation_error")
        assert "SECRET" not in response.text
    response = await client.post(
        "/api/auth/sign-in",
        content=b'{"password": "hunter2-SECRET',
        headers={"content-type": "application/json"},
    )
    assert error(response) == (422, "validation_error")
    assert "SECRET" not in response.text


async def test_framework_errors_have_the_contract_shape(client):
    assert error(await client.get("/api/nothing")) == (404, "not_found")
    assert error(await client.get("/api/auth/sign-in")) == (405, "method_not_allowed")


class Broken:
    def __init__(self, exception):
        self.exception = exception

    async def execute(self, *_):
        raise self.exception

    scalar = execute


@pytest.fixture
def broken_database():
    def use(exception):
        app.dependency_overrides[get_session] = lambda: Broken(exception)

    yield use
    app.dependency_overrides.pop(get_session, None)


async def test_health_without_a_database(client, broken_database):
    broken_database(OSError("refused"))
    assert error(await client.get("/api/health")) == (503, "service_unavailable")


async def test_unexpected_error(make_client, broken_database):
    broken_database(RuntimeError("internal detail"))
    response = await make_client(raise_app_exceptions=False).post(
        "/api/auth/sign-in", json={"identifier": "ada", "password": PASSWORD}
    )
    assert error(response) == (500, "internal_error")
    assert "internal detail" not in response.text


async def test_no_secrets_in_responses_or_logs(client, outbox, caplog):
    caplog.set_level(logging.DEBUG)
    secrets = [PASSWORD, NEW_PASSWORD]
    responses = [await client.post("/api/auth/guest")]
    secrets.append(cookie(client))
    responses.append(await client.post("/api/auth/sign-up", json=account()))
    secrets.append(cookie(client))
    responses.append(await client.post("/api/auth/sign-up", json=account("ada_1")))
    responses.append(
        await client.post("/api/auth/sign-in", json={"identifier": "Ada_1", "password": PASSWORD})
    )
    secrets.append(cookie(client))
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    responses.append(await client.post("/api/auth/password", json=body))
    secrets.append(cookie(client))
    responses.append(
        await client.post("/api/auth/password-reset", json={"email": "ada@example.com"})
    )
    secrets.append(outbox.token)
    responses.append(
        await client.post(
            "/api/auth/password-reset/confirm",
            json={"token": outbox.token, "new_password": PASSWORD},
        )
    )
    for secret in secrets:
        assert secret not in caplog.text
        assert not any(secret in r.text for r in responses)
    assert not any("argon2" in r.text for r in responses)


# --- Rate limits -------------------------------------------------------------


async def assert_limited(send, allowed: int):
    for _ in range(allowed):
        assert (await send()).status_code != 429
    response = await send()
    assert error(response) == (429, "rate_limited")
    assert int(response.headers["retry-after"]) > 0


async def test_guest_creation_is_limited_per_address(make_client):
    def send(ip):
        return make_client(ip=ip).post("/api/auth/guest")

    await assert_limited(lambda: send("198.51.100.1"), 20)
    assert (await send("198.51.100.2")).status_code == 201


async def test_forwarded_header_does_not_change_the_address(client):
    number = iter(range(100))

    def send():
        client.cookies.clear()
        return client.post("/api/auth/guest", headers={"x-forwarded-for": f"10.0.0.{next(number)}"})

    await assert_limited(send, 20)


async def test_ipv6_is_limited_per_network(make_client):
    number = iter(range(1, 100))
    await assert_limited(
        lambda: make_client(ip=f"2001:db8::{next(number)}").post("/api/auth/guest"), 20
    )
    assert (await make_client(ip="2001:db8:0:1::1").post("/api/auth/guest")).status_code == 201


async def test_sign_up_is_limited(client):
    number = iter(range(100))

    def send():
        client.cookies.clear()
        n = next(number)
        return client.post("/api/auth/sign-up", json=account(f"user{n}", f"u{n}@example.com"))

    await assert_limited(send, 10)


async def test_sign_in_is_limited(make_client):
    await sign_up(make_client())

    def send(ip="198.51.100.1", identifier="Ada_1", password="wrong password"):
        body = {"identifier": identifier, "password": password}
        return make_client(ip=ip).post("/api/auth/sign-in", json=body)

    await assert_limited(send, 10)
    # The right password does not get past the limit, and nor does another spelling.
    assert (await send(identifier="ADA_1", password=PASSWORD)).status_code == 429
    assert (await send(ip="198.51.100.2", password=PASSWORD)).status_code == 200


async def test_sign_in_is_limited_across_addresses(make_client):
    number = iter(range(1, 100))
    await assert_limited(
        lambda: make_client(ip=f"198.51.100.{next(number)}").post(
            "/api/auth/sign-in", json={"identifier": "ada", "password": "wrong password"}
        ),
        50,
    )


async def test_reset_requests_are_limited_the_same_for_unknown_emails(client, outbox):
    for email in ("ada@example.com", "nobody@example.com"):
        await assert_limited(
            lambda email=email: client.post("/api/auth/password-reset", json={"email": email}), 3
        )


async def test_password_checks_of_a_session_are_limited(client):
    await sign_up(client)
    await assert_limited(
        lambda: client.post("/api/auth/delete", json={"password": "wrong password"}), 10
    )


def test_window_slides(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    limiter = ratelimit.MemoryRateLimiter(max_keys=2)
    limit = ratelimit.Limit("test", 2, 60)
    assert limiter.hit(limit, "a") is None
    now[0] += 30
    assert limiter.hit(limit, "a") is None
    assert limiter.hit(limit, "a") == 30
    now[0] += 31
    assert limiter.hit(limit, "a") is None
    for key in "bcd":
        limiter.hit(limit, key)
    assert len(limiter._hits) <= 2


# --- Settings and email ------------------------------------------------------


def test_safe_defaults(monkeypatch):
    for name in ("APP_ENV", "COOKIE_SECURE"):
        monkeypatch.delenv(name)
    defaults = Settings(_env_file=None)
    assert defaults.app_env == "production" and defaults.cookie_secure


def test_insecure_cookie_only_in_development():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", cookie_secure=False)
    Settings(_env_file=None, app_env="development", cookie_secure=False)


async def test_reset_link_is_logged_only_in_development(monkeypatch, caplog):
    link = "https://test/reset-password#token=SECRET"
    with pytest.raises(RuntimeError):
        LogMailer()
    assert isinstance(get_mailer(), NoMailer)
    await get_mailer().send_password_reset("ada@example.com", link)
    assert "not sent" in caplog.text
    assert "SECRET" not in caplog.text and "ada@example.com" not in caplog.text

    monkeypatch.setattr(settings, "app_env", "development")
    assert isinstance(get_mailer(), LogMailer)
    await get_mailer().send_password_reset("ada@example.com", link)
    assert link in caplog.text
