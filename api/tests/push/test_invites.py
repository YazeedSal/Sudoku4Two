"""Who hears about an invite, and on which device."""

import asyncio
import json
import time

from py_vapid import Vapid02

from app.config import settings
from app.notifications import dispatch
from app.push import keys
from app.push.routes import channel
from app.push.webpush import TIMEOUT_SECONDS
from tests.identity.helpers import NEW_PASSWORD, PASSWORD, error, sign_in
from tests.social.conftest import bank, friends, frozen_clock, member, trio  # noqa: F401
from tests.social.test_invites import invite, setup


async def pair(friends, browser):
    """Ada invites; Bob has a device and has not looked at the site for a while."""
    ada, bob, cyd = await setup(friends)
    device = browser("bob")
    await device.subscribe(bob.client)
    return ada, bob, cyd, device


async def away(frozen_clock):
    frozen_clock.advance(minutes=1)


async def test_the_message(friends, browser, frozen_clock, service, sql, vapid):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    room = await ada.create("coop")
    assert (await invite(ada, bob, room)).status_code == 200
    (got,) = await device.received()
    ((invite_id,),) = await sql("SELECT id FROM room_invites")
    assert got == {
        "title": "Game invite",
        "body": "ada invites you to a co-op game, easy.",
        "path": f"/friends?invite={invite_id}",
    }
    (request,) = device.requests()
    assert request.headers["content-encoding"] == "aes128gcm"
    assert 0 < int(request.headers["ttl"]) <= 600
    assert len(request.headers["topic"]) == 32
    assert room["join_code"].encode() not in request.body
    # Signed with the server's key, for this service.
    authorization = request.headers["authorization"]
    assert Vapid02.verify(authorization)
    token, key = (part.split("=", 1)[1] for part in authorization.split(" ", 1)[1].split(","))
    claims = json.loads(keys.unb64(token.split(".")[1]))
    assert claims["aud"] == service.url and claims["sub"] == "https://test"
    assert claims["exp"] - time.time() <= 24 * 3600
    state = (await bob.client.get("/api/push")).json()
    assert state["public_key"] == key and vapid not in json.dumps(state)


async def test_once_per_invite_and_one_topic_per_sender(friends, browser, frozen_clock):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    room = await ada.create()
    for _ in range(3):
        await invite(ada, bob, room)
    assert len(await device.received()) == 1
    await invite(ada, bob, await ada.create())
    assert len(await device.received()) == 2
    first, second = device.requests()
    assert first.headers["topic"] == second.headers["topic"]


async def test_dismissing_and_inviting_again_is_limited(friends, browser, frozen_clock):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    room = await ada.create()
    for _ in range(8):
        await invite(ada, bob, room)
        await dispatch.dispatcher.drain()
        (got,) = (await bob.get())["invites"]
        await bob.ok(f"/invites/{got['invite_id']}/dismiss")
        await away(frozen_clock)
    assert len(await device.received()) == 5


async def test_not_while_the_receiver_is_looking(friends, browser, frozen_clock):
    ada, bob, _, device = await pair(friends, browser)
    await bob.get()  # the page asks every 25 seconds while it is visible
    frozen_clock.advance(seconds=30)
    await invite(ada, bob, await ada.create())
    assert await device.received() == []
    frozen_clock.advance(seconds=10)
    await invite(ada, bob, await ada.create())
    assert len(await device.received()) == 1


async def test_not_when_switched_off(friends, browser, frozen_clock):
    ada, bob, _, device = await pair(friends, browser)
    path = "/api/notifications/settings"
    assert (await bob.client.get(path)).json() == {"invites": True, "tournaments": True}
    off = {"invites": False, "tournaments": True}
    assert (await bob.client.patch(path, json=off)).json() == off
    assert (await bob.client.get(path)).json() == off
    await away(frozen_clock)
    await invite(ada, bob, await ada.create())
    assert await device.received() == []
    await bob.client.patch(path, json={"invites": True, "tournaments": False})
    await invite(ada, bob, await ada.create())
    assert len(await device.received()) == 1


async def test_not_when_the_invite_cannot_be_accepted(friends, browser, frozen_clock, monkeypatch):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    held = []
    monkeypatch.setattr(dispatch.dispatcher, "submit", held.append)
    for end in ("fill", "block"):
        room = await ada.create()
        await invite(ada, bob, room)
        if end == "fill":
            socket = (await setup(friends))[2].open(room["game_id"])
            socket.send("join", last_seq=None)
            await socket.expect("joined")
        else:
            await bob.ok(f"/blocks/{ada.public_id}")
        await held.pop()
        assert device.requests() == []


async def test_strangers_and_refused_invites_tell_nobody(friends, browser, frozen_clock):
    ada, bob, cyd, device = await pair(friends, browser)
    await away(frozen_clock)
    await invite(cyd, bob, await cyd.create())
    await bob.ok(f"/blocks/{ada.public_id}")
    assert error(await invite(ada, bob, await ada.create())) == (404, "not_found")
    assert await device.received() == []


async def test_every_device_of_the_account(friends, browser, frozen_clock, make_client):
    ada, bob, _, device = await pair(friends, browser)
    other = make_client(ip="198.51.100.99")
    assert (await sign_in(other, "bob")).status_code == 200
    second = browser("tablet")
    await second.subscribe(other)
    await away(frozen_clock)
    await invite(ada, bob, await ada.create())
    assert len(await device.received()) == 1 and len(await second.received()) == 1


async def test_somebody_else_on_the_same_device(friends, browser, frozen_clock, sql):
    ada, bob, cyd, device = await pair(friends, browser)
    await cyd.befriend(bob)
    # Cyd signs in on Bob's browser, without Bob signing out.
    assert (await sign_in(bob.client, "cyd")).status_code == 200
    assert await sql("SELECT 1 FROM push_subscriptions") == []
    await away(frozen_clock)
    await invite(ada, bob, await ada.create())
    assert await device.received() == []


async def test_an_address_moves_to_whoever_subscribed_last(friends, browser, frozen_clock):
    ada, bob, cyd, device = await pair(friends, browser)
    # The same browser address, in a session that knows nothing of Bob's (cookies cleared).
    await device.subscribe(cyd.client)
    assert (await bob.client.get("/api/push")).json()["subscriptions"] == []
    assert len((await cyd.client.get("/api/push")).json()["subscriptions"]) == 1
    await away(frozen_clock)
    await invite(ada, bob, await ada.create())
    assert await device.received() == []


async def test_signing_out_and_deleting_end_it(friends, browser, sql):
    _, bob, cyd, _ = await pair(friends, browser)
    await browser("cyd").subscribe(cyd.client)
    await bob.client.post("/api/auth/sign-out")
    assert len(await sql("SELECT 1 FROM push_subscriptions")) == 1
    await cyd.client.post("/api/auth/delete", json={"password": PASSWORD})
    assert await sql("SELECT 1 FROM push_subscriptions") == []


async def test_a_new_password_keeps_only_this_device(friends, browser, make_client, sql):
    _, bob, _, device = await pair(friends, browser)
    other = make_client(ip="198.51.100.99")
    await sign_in(other, "bob")
    await browser("tablet").subscribe(other)
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    assert (await bob.client.post("/api/auth/password", json=body)).status_code == 200
    assert await sql("SELECT endpoint FROM push_subscriptions") == [(device.endpoint,)]


async def test_a_password_reset_ends_all(friends, browser, make_client, sql, outbox):
    await pair(friends, browser)
    stranger = make_client(ip="198.51.100.98")
    await stranger.post("/api/auth/password-reset", json={"email": "bob@example.com"})
    body = {"token": outbox.token, "new_password": NEW_PASSWORD}
    assert (await stranger.post("/api/auth/password-reset/confirm", json=body)).status_code == 200
    assert await sql("SELECT 1 FROM push_subscriptions") == []


async def test_an_expired_session_is_not_sent_to(friends, browser, frozen_clock, sql):
    ada, bob, _, device = await pair(friends, browser)
    await sql(
        "UPDATE sessions SET expires_at = now() - interval '1 day' WHERE user_id = :id",
        id=bob.user_id,
    )
    await away(frozen_clock)
    await invite(ada, bob, await ada.create())
    assert await device.received() == []


async def test_gone_addresses_are_removed(friends, browser, frozen_clock, service, sql):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    for status in (404, 410):
        await device.subscribe(bob.client)
        service.answers[device.path] = [status]
        before = len(device.requests())
        await invite(ada, bob, await ada.create())
        await dispatch.dispatcher.drain()
        assert len(device.requests()) == before + 1
        assert await sql("SELECT 1 FROM push_subscriptions") == []


async def test_failures_are_tried_again_a_few_times(friends, browser, frozen_clock, service, sql):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    for answers, tries in (
        ([500, 429, 201], 3),
        ([503] * 9, 3),
        ([400], 1),
        ([403], 1),
        ([302], 1),
    ):
        service.answers[device.path] = list(answers)
        service.headers = {"Location": f"{service.url}/elsewhere"}
        before = len(device.requests())
        await invite(ada, bob, await ada.create())
        await dispatch.dispatcher.drain()
        assert len(device.requests()) - before == tries, answers
    # A redirect is not followed, and a failing service costs nobody their subscription.
    assert [r for r in service.requests if r.path == "/elsewhere"] == []
    assert len(await sql("SELECT 1 FROM push_subscriptions")) == 1


async def test_a_slow_service_slows_nothing(friends, browser, frozen_clock, service, monkeypatch):
    ada, bob, _, device = await pair(friends, browser)
    await away(frozen_clock)
    assert TIMEOUT_SECONDS <= 5
    monkeypatch.setattr(channel(), "timeout", 0.3)
    service.delay = 2
    started = time.monotonic()
    assert (await invite(ada, bob, await ada.create())).status_code == 200
    assert time.monotonic() - started < 0.25
    await dispatch.dispatcher.drain()
    assert len(device.requests()) == 3
    assert time.monotonic() - started < 3


async def test_a_service_that_is_not_there(friends, browser, frozen_clock, monkeypatch, sql):
    ada, bob, _, _ = await pair(friends, browser)
    await away(frozen_clock)
    listener = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    port = listener.sockets[0].getsockname()[1]
    listener.close()
    await listener.wait_closed()
    await sql("UPDATE push_subscriptions SET endpoint = :url", url=f"http://127.0.0.1:{port}/x")
    monkeypatch.setattr(channel().policy, "url", f"http://127.0.0.1:{port}")
    assert (await invite(ada, bob, await ada.create())).status_code == 200
    await dispatch.dispatcher.drain()
    assert len(await sql("SELECT 1 FROM push_subscriptions")) == 1


async def test_without_keys_everything_else_works(friends, browser, frozen_clock, monkeypatch):
    from pydantic import SecretStr

    ada, bob, _, device = await pair(friends, browser)
    monkeypatch.setattr(settings, "vapid_private_key", SecretStr(""))
    await away(frozen_clock)
    assert (await invite(ada, bob, await ada.create())).status_code == 200
    assert await device.received() == []
    state = (await bob.client.get("/api/push")).json()
    assert state["available"] is False and state["public_key"] is None
    response = await bob.client.post("/api/push/subscriptions", json=device.subscription())
    assert error(response) == (503, "push_unavailable")
    path = "/api/push/subscriptions/remove"
    assert (await bob.client.post(path, json={"endpoint": device.endpoint})).status_code == 200
