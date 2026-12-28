import asyncio
import hashlib
import json

import pytest

from app.identity import routes
from tests.identity.helpers import (
    NEW_PASSWORD,
    PASSWORD,
    account,
    cookie,
    error,
    sign_in,
    sign_up,
)


async def test_guest_is_created_with_a_name_and_a_session(client, sql):
    response = await client.post("/api/auth/guest")
    assert response.status_code == 201
    me = response.json()
    assert me["is_guest"] and me["username"] is None and me["email"] is None
    assert len(me["display_name"].split()) == 3
    assert (await client.get("/api/auth/me")).json() == me

    again = await client.post("/api/auth/guest")
    assert (again.status_code, again.json()) == (200, me)
    assert (await sql("SELECT count(*) FROM users"))[0][0] == 1


async def test_cookie_flags_and_only_a_hash_is_stored(client, sql):
    response = await client.post("/api/auth/guest")
    header = response.headers["set-cookie"].lower()
    assert header.startswith("__host-session=")
    for flag in ("httponly", "secure", "samesite=lax", "path=/", "max-age=15552000"):
        assert flag in header
    assert "domain=" not in header
    token = cookie(client)
    assert len(token) >= 43  # 256 bits in base64
    [(stored,)] = await sql("SELECT token_hash FROM sessions")
    assert stored == hashlib.sha256(token.encode()).digest()
    assert token not in response.text


async def test_sign_up_keeps_a_name_the_guest_chose(client):
    await client.post("/api/auth/guest")
    await client.patch("/api/auth/me", json={"new_display_name": "Lucky Ada"})
    assert (await sign_up(client, username="Ada_1"))["display_name"] == "Lucky Ada"


async def test_sign_up_turns_the_guest_into_the_account(client, sql):
    guest = (await client.post("/api/auth/guest")).json()
    old = cookie(client)
    me = await sign_up(client, username="Ada_1")
    assert me["user_id"] == guest["user_id"]
    assert me["display_name"] == "Ada_1"
    assert not me["is_guest"] and me["username"] == "Ada_1" and me["email"] == "ada@example.com"
    assert cookie(client) != old
    assert (await sql("SELECT count(*) FROM users"))[0][0] == 1
    assert (await sql("SELECT count(*) FROM sessions"))[0][0] == 1
    [(stored,)] = await sql("SELECT password_hash FROM users")
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


async def test_old_token_is_dead_after_rotation(make_client):
    client, thief = make_client(), make_client()
    await client.post("/api/auth/guest")
    thief.cookies.set("__Host-session", cookie(client))
    await sign_up(client)
    assert error(await thief.get("/api/auth/me")) == (401, "unauthorized")

    thief.cookies.clear()
    thief.cookies.set("__Host-session", cookie(client))
    await sign_in(client)
    assert (await thief.get("/api/auth/me")).status_code == 401


async def test_sign_up_without_a_session(client):
    me = await sign_up(client)
    assert me["display_name"] == "Ada_1"
    assert (await client.get("/api/auth/me")).json() == me


async def test_sign_up_while_signed_in_is_refused(client):
    await sign_up(client)
    response = await client.post("/api/auth/sign-up", json=account("Bob", "bob@example.com"))
    assert error(response) == (409, "already_signed_in")


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (account("ADA_1", "other@example.com"), "username_taken"),
        (account("Bob", "ADA@Example.COM"), "email_taken"),
    ],
)
async def test_duplicates_differing_only_in_case(make_client, sql, body, code):
    await sign_up(make_client())
    second = make_client()
    guest = (await second.post("/api/auth/guest")).json()
    assert error(await second.post("/api/auth/sign-up", json=body)) == (409, code)
    # The guest is untouched and still signed in.
    assert (await second.get("/api/auth/me")).json() == guest
    assert (await sql("SELECT count(*) FROM users"))[0][0] == 2


@pytest.fixture
def together(monkeypatch):
    """Holds two requests at the hashing step, after both have looked at the database."""
    barrier = asyncio.Barrier(2)
    real = routes.hash_password

    async def wait_then_hash(password):
        await asyncio.wait_for(barrier.wait(), 5)
        return await real(password)

    monkeypatch.setattr(routes, "hash_password", wait_then_hash)


@pytest.mark.parametrize("as_guest", [False, True])
@pytest.mark.parametrize(
    ("first", "second", "code"),
    [
        (account("Ada", "a@example.com"), account("ada", "b@example.com"), "username_taken"),
        (account("Ada", "a@example.com"), account("Bob", "A@example.com"), "email_taken"),
    ],
)
async def test_two_sign_ups_at_once(make_client, sql, together, as_guest, first, second, code):
    clients = [make_client(), make_client()]
    if as_guest:
        for client in clients:
            await client.post("/api/auth/guest")
    responses = await asyncio.gather(
        clients[0].post("/api/auth/sign-up", json=first),
        clients[1].post("/api/auth/sign-up", json=second),
    )
    won, lost = sorted(responses, key=lambda r: r.status_code)
    assert won.status_code == 201
    assert error(lost) == (409, code)
    assert (await sql("SELECT count(*) FROM users WHERE username IS NOT NULL"))[0][0] == 1


async def test_one_guest_signing_up_twice_at_once(make_client, sql, together):
    first, second = make_client(), make_client()
    await first.post("/api/auth/guest")
    second.cookies.set("__Host-session", cookie(first))
    responses = await asyncio.gather(
        first.post("/api/auth/sign-up", json=account("Ada", "a@example.com")),
        second.post("/api/auth/sign-up", json=account("Bob", "b@example.com")),
    )
    won, lost = sorted(responses, key=lambda r: r.status_code)
    assert won.status_code == 201
    assert error(lost) == (409, "already_signed_in")
    assert await sql("SELECT username FROM users") == [(won.json()["username"],)]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"username": "ab"}, "username"),
        ({"username": "a" * 21}, "username"),
        ({"username": "has space"}, "username"),
        ({"username": "émile"}, "username"),
        ({"username": "ada\n"}, "username"),
        ({"email": "nope"}, "email"),
        ({"email": "a\u0000@example.com"}, "email"),
        ({"password": "7 chars"}, "password"),
        ({"password": "x" * 129}, "password"),
        ({"password": "half a pair \ud800"}, "password"),
        ({"password": 12345678}, "password"),
    ],
)
async def test_invalid_sign_up(client, change, field):
    body = {**account(), **change}
    # Sent as ASCII so that the lone surrogate survives the trip.
    response = await client.post(
        "/api/auth/sign-up", content=json.dumps(body), headers={"content-type": "application/json"}
    )
    assert error(response) == (422, "validation_error")
    assert [f["field"] for f in response.json()["error"]["fields"]] == [field]


async def test_password_needs_no_composition(client):
    await sign_up(client, password="aaaaaaaa")


@pytest.mark.parametrize("identifier", ["Ada_1", "ada_1", "ada@example.com", "ADA@EXAMPLE.COM"])
async def test_sign_in_with_username_or_email(make_client, identifier):
    me = await sign_up(make_client())
    client = make_client()
    response = await sign_in(client, identifier)
    assert (response.status_code, response.json()) == (200, me)
    assert (await client.get("/api/auth/me")).json() == me


async def test_wrong_password_and_unknown_user_look_the_same(client, monkeypatch):
    await sign_up(client)
    client.cookies.clear()
    checked = []
    real = routes.verify_password

    async def record(password_hash, password):
        checked.append(password_hash)
        return await real(password_hash, password)

    monkeypatch.setattr(routes, "verify_password", record)
    responses = [
        await sign_in(client, "Ada_1", "wrong password"),
        await sign_in(client, "Nobody", PASSWORD),
        await sign_in(client, "nobody@example.com", PASSWORD),
    ]
    assert [error(r) for r in responses] == [(401, "invalid_credentials")] * 3
    assert len({r.text for r in responses}) == 1
    assert all("set-cookie" not in r.headers for r in responses)
    # A password check happens in every case, also with no account to check against.
    assert len(checked) == 3


async def test_signing_in_from_a_guest_leaves_the_guest_alone(make_client, sql):
    me = await sign_up(make_client())
    client = make_client()
    guest = (await client.post("/api/auth/guest")).json()
    assert (await sign_in(client)).json() == me
    [(name, username)] = await sql(
        "SELECT display_name, username FROM users WHERE id = :id", id=guest["user_id"]
    )
    assert (name, username) == (guest["display_name"], None)
    assert await sql("SELECT 1 FROM sessions WHERE user_id = :id", id=guest["user_id"]) == []


async def test_sign_out(make_client):
    client, copy = make_client(), make_client()
    await sign_up(client)
    copy.cookies.set("__Host-session", cookie(client))
    response = await client.post("/api/auth/sign-out")
    assert response.json() == {"ok": True}
    assert cookie(client) is None
    assert "secure" in response.headers["set-cookie"].lower()
    assert (await copy.get("/api/auth/me")).status_code == 401
    # Harmless to repeat.
    assert (await client.post("/api/auth/sign-out")).status_code == 200


async def test_sign_out_everywhere(make_client):
    first, second = make_client(), make_client()
    await sign_up(first)
    await sign_in(second)
    assert (await first.post("/api/auth/sign-out-all")).status_code == 200
    for client in (first, second):
        assert error(await client.get("/api/auth/me")) == (401, "unauthorized")
    assert error(await first.post("/api/auth/sign-out-all")) == (401, "unauthorized")


async def test_expired_session(client, sql):
    await client.post("/api/auth/guest")
    await sql(
        "UPDATE sessions SET created_at = now() - interval '2 day', "
        "expires_at = now() - interval '1 second'"
    )
    assert error(await client.get("/api/auth/me")) == (401, "unauthorized")


async def test_a_session_past_half_its_life_is_extended(client, sql):
    await sign_up(client)
    assert "set-cookie" not in (await client.get("/api/auth/me")).headers
    await sql("UPDATE sessions SET expires_at = now() + interval '1 day'")
    assert "set-cookie" in (await client.get("/api/auth/me")).headers
    assert await sql("SELECT expires_at > now() + interval '29 day' FROM sessions") == [(True,)]


async def test_change_display_name(client):
    await client.post("/api/auth/guest")
    response = await client.patch("/api/auth/me", json={"new_display_name": "Ada Lovelace"})
    assert response.json()["display_name"] == "Ada Lovelace"
    assert (await client.get("/api/auth/me")).json()["display_name"] == "Ada Lovelace"
    for bad in ("", " padded ", "x" * 31, "tab\there", "\u202ereversed", "nul\u0000"):
        response = await client.patch("/api/auth/me", json={"new_display_name": bad})
        assert error(response) == (422, "validation_error"), repr(bad)


async def test_change_password(make_client):
    client, other = make_client(), make_client()
    me = await sign_up(client)
    await sign_in(other)
    old = cookie(client)
    body = {"current_password": "wrong password", "new_password": NEW_PASSWORD}
    assert error(await client.post("/api/auth/password", json=body)) == (403, "invalid_credentials")
    assert (await other.get("/api/auth/me")).status_code == 200

    body["current_password"] = PASSWORD
    response = await client.post("/api/auth/password", json=body)
    assert (response.status_code, response.json()) == (200, me)
    assert cookie(client) != old
    assert (await client.get("/api/auth/me")).status_code == 200
    assert (await other.get("/api/auth/me")).status_code == 401
    assert (await sign_in(other)).status_code == 401
    assert (await sign_in(other, password=NEW_PASSWORD)).status_code == 200


async def test_change_password_needs_an_account(client):
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    assert error(await client.post("/api/auth/password", json=body)) == (401, "unauthorized")
    await client.post("/api/auth/guest")
    assert error(await client.post("/api/auth/password", json=body)) == (403, "forbidden")


async def test_delete_account(make_client, sql, outbox):
    client, other = make_client(), make_client()
    await sign_up(client)
    await sign_in(other)
    await client.post("/api/auth/password-reset", json={"email": "ada@example.com"})
    for password in (None, "wrong password"):
        response = await client.post("/api/auth/delete", json={"password": password})
        assert error(response) == (403, "invalid_credentials")

    response = await client.post("/api/auth/delete", json={"password": PASSWORD})
    assert response.json() == {"ok": True}
    assert cookie(client) is None
    assert (await other.get("/api/auth/me")).status_code == 401
    for table in ("users", "sessions", "password_reset_tokens"):
        assert (await sql(f"SELECT count(*) FROM {table}"))[0][0] == 0


async def test_guest_deletes_without_a_password(client, sql):
    await client.post("/api/auth/guest")
    assert (await client.post("/api/auth/delete", json={"password": None})).status_code == 200
    assert (await sql("SELECT count(*) FROM users"))[0][0] == 0
