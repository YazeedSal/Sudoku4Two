"""Against a local stand-in for Brevo: nothing here leaves the machine."""

import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings, settings
from app.identity import mail, reset
from app.identity.mail import BrevoMailer, get_mailer
from app.identity.ratelimit import Limit, rate_limiter
from tests.identity.helpers import error, sign_up

ADDRESS = "ada@example.com"
LINK = "https://test/reset-password#token=SECRET-TOKEN&x"
KEY = "SECRET-KEY"


class Brevo(ThreadingHTTPServer):
    status = 201
    delay = 0.0

    def __init__(self):
        self.requests: list[tuple[str, dict, dict]] = []
        super().__init__(("127.0.0.1", 0), Handler)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.requests.append((self.path, dict(self.headers), body))
        time.sleep(self.server.delay)
        self.send_response(self.server.status)
        self.send_header("content-length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def brevo(monkeypatch):
    server = Brevo()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(mail, "BREVO_URL", f"http://127.0.0.1:{server.server_port}/v3/smtp/email")
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr(KEY))
    monkeypatch.setattr(settings, "mail_from", "no-reply@example.com")
    yield server
    server.shutdown()
    server.server_close()


def assert_nothing_secret(text):
    for secret in (ADDRESS, "SECRET-TOKEN", KEY):
        assert secret not in text


async def test_the_email_that_is_sent(brevo, caplog):
    await BrevoMailer().send_password_reset(ADDRESS, LINK)
    [(path, headers, body)] = brevo.requests
    assert path == "/v3/smtp/email"
    assert headers["api-key"] == KEY
    assert body["sender"] == {"email": "no-reply@example.com", "name": "Sudoku4Two"}
    assert body["to"] == [{"email": ADDRESS}]
    assert LINK in body["textContent"]
    # Escaped, and not a link for Brevo to rewrite.
    assert "token=SECRET-TOKEN&amp;x" in body["htmlContent"]
    assert "href" not in body["htmlContent"]
    assert_nothing_secret(caplog.text)


@pytest.mark.parametrize("status", [400, 401, 429, 500])
async def test_a_refusal_is_logged_and_not_tried_again(brevo, caplog, status):
    brevo.status = status
    await BrevoMailer().send_password_reset(ADDRESS, LINK)
    assert len(brevo.requests) == 1
    assert f"HTTP {status}" in caplog.text
    assert_nothing_secret(caplog.text)


async def test_no_answer_in_time_is_not_tried_again(brevo, caplog, monkeypatch):
    monkeypatch.setattr(mail, "TIMEOUT_SECONDS", 0.2)
    brevo.delay = 0.6
    await BrevoMailer().send_password_reset(ADDRESS, LINK)
    assert len(brevo.requests) == 1
    assert "ReadTimeout" in caplog.text
    assert_nothing_secret(caplog.text)


async def test_no_connection_is_tried_once_more(brevo, caplog, monkeypatch):
    attempts = []
    post = httpx.AsyncClient.post

    async def counted(self, *args, **kwargs):
        attempts.append(1)
        return await post(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "post", counted)
    brevo.shutdown()
    brevo.server_close()
    await BrevoMailer().send_password_reset(ADDRESS, LINK)
    assert len(attempts) == 2
    assert "ConnectError" in caplog.text
    assert_nothing_secret(caplog.text)


async def test_a_bad_key_is_not_quoted(brevo, caplog, monkeypatch):
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr(KEY + "\n"))
    await BrevoMailer().send_password_reset(ADDRESS, LINK)
    assert "not sent" in caplog.text
    assert_nothing_secret(caplog.text)


def test_a_key_needs_a_sender():
    with pytest.raises(ValidationError) as refused:
        Settings(_env_file=None, brevo_api_key=KEY, mail_from="")
    assert KEY not in str(refused.value)


async def test_the_request_sends_through_brevo(client, brevo):
    await sign_up(client)
    body = {"email": ADDRESS}
    assert (await client.post("/api/auth/password-reset", json=body)).status_code == 202
    [(_, _, sent)] = brevo.requests
    assert "https://test/reset-password#token=" in sent["textContent"]


async def test_without_email_every_address_is_told_the_same(client, sql):
    await sign_up(client)
    assert get_mailer() is None
    answers = [
        await client.post("/api/auth/password-reset", json={"email": email})
        for email in (ADDRESS, "nobody@example.com")
    ]
    assert error(answers[0]) == (503, "email_unavailable")
    assert answers[0].content == answers[1].content
    assert (await sql("SELECT count(*) FROM password_reset_tokens"))[0][0] == 0


async def ask(client, email=ADDRESS):
    # The limit of requests an hour is another matter.
    rate_limiter._hits = {
        k: v for k, v in rate_limiter._hits.items() if k[0].name == "reset-mail-all"
    }
    response = await client.post("/api/auth/password-reset", json={"email": email})
    assert response.status_code == 202, response.text


async def test_an_account_gets_five_emails_a_day(client, outbox, sql):
    await sign_up(client)
    for _ in range(7):
        await ask(client)
    assert len(outbox.sent) == 5
    # The last one sent still works.
    body = {"token": outbox.token, "new_password": "another long password"}
    await sql("UPDATE password_reset_tokens SET created_at = now() - interval '25 hours'")
    assert (await client.post("/api/auth/password-reset/confirm", json=body)).status_code == 200


async def test_a_day_later_there_are_emails_again(client, outbox, sql):
    await sign_up(client)
    for _ in range(5):
        await ask(client)
    await sql(
        "UPDATE password_reset_tokens SET created_at = now() - interval '25 hours',"
        " expires_at = now() - interval '24 hours'"
    )
    await ask(client)
    assert len(outbox.sent) == 6
    assert (await sql("SELECT count(*) FROM password_reset_tokens"))[0][0] == 1


async def test_the_whole_site_has_a_daily_limit(client, make_client, outbox, monkeypatch, caplog):
    monkeypatch.setattr(reset, "RESET_MAILS_PER_DAY", Limit("reset-mail-all", 1, 86400))
    await sign_up(client)
    await sign_up(make_client(ip="198.51.100.9"), username="Bob_1", email="bob@example.com")
    with caplog.at_level(logging.WARNING):
        await ask(client)
        await ask(client, "bob@example.com")
    assert [to for to, _ in outbox.sent] == [ADDRESS]
    assert "daily limit" in caplog.text
