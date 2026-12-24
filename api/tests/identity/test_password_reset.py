import asyncio
import hashlib

from tests.identity.helpers import NEW_PASSWORD, PASSWORD, cookie, error, sign_in, sign_up


async def request_reset(client, email="ada@example.com"):
    return await client.post("/api/auth/password-reset", json={"email": email})


async def confirm(client, token, password=NEW_PASSWORD):
    return await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": password}
    )


async def test_reset_ends_all_sessions_and_changes_the_password(make_client, sql, outbox):
    client, other = make_client(), make_client()
    await sign_up(client)
    await sign_in(other)
    response = await request_reset(client, "ADA@example.com")
    assert (response.status_code, response.json()) == (202, {"ok": True})
    [(to, link)] = outbox.sent
    assert to == "ada@example.com"
    assert link.startswith("https://test/reset-password#token=")
    assert outbox.token not in response.text
    [(stored, minutes)] = await sql(
        "SELECT token_hash, extract(epoch FROM expires_at - created_at) / 60 "
        "FROM password_reset_tokens"
    )
    assert stored == hashlib.sha256(outbox.token.encode()).digest()
    assert 29 < minutes < 31

    assert (await confirm(client, outbox.token)).status_code == 200
    assert cookie(client) is None
    assert (await other.get("/api/auth/me")).status_code == 401
    assert (await sql("SELECT count(*) FROM sessions"))[0][0] == 0
    assert (await sign_in(client, password=PASSWORD)).status_code == 401
    assert (await sign_in(client, password=NEW_PASSWORD)).status_code == 200


async def test_token_works_once(client, outbox):
    await sign_up(client)
    await request_reset(client)
    assert (await confirm(client, outbox.token)).status_code == 200
    assert error(await confirm(client, outbox.token, "yet another one")) == (400, "invalid_token")
    assert (await sign_in(client, password=NEW_PASSWORD)).status_code == 200


async def test_one_token_used_twice_at_once(make_client, outbox):
    first, second = make_client(), make_client()
    await sign_up(first)
    await request_reset(first)
    responses = await asyncio.gather(
        confirm(first, outbox.token), confirm(second, outbox.token, "yet another one")
    )
    assert sorted(r.status_code for r in responses) == [200, 400]


async def test_expired_and_unknown_tokens(client, sql, outbox):
    await sign_up(client)
    await request_reset(client)
    await sql("UPDATE password_reset_tokens SET expires_at = now() - interval '1 second'")
    assert error(await confirm(client, outbox.token)) == (400, "invalid_token")
    assert error(await confirm(client, "x" * 43)) == (400, "invalid_token")
    assert (await sign_in(client)).status_code == 200


async def test_a_new_request_replaces_the_old_token(client, outbox):
    await sign_up(client)
    await request_reset(client)
    first = outbox.token
    await request_reset(client)
    assert error(await confirm(client, first)) == (400, "invalid_token")
    assert (await confirm(client, outbox.token)).status_code == 200


async def test_changing_the_password_cancels_the_link(client, outbox):
    await sign_up(client)
    await request_reset(client)
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    await client.post("/api/auth/password", json=body)
    assert error(await confirm(client, outbox.token)) == (400, "invalid_token")


async def test_unknown_email_gets_the_same_answer(client, sql, outbox):
    await sign_up(client)
    known = await request_reset(client)
    unknown = await request_reset(client, "nobody@example.com")
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert len(outbox.sent) == 1
    assert (await sql("SELECT count(*) FROM password_reset_tokens"))[0][0] == 1
