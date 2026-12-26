"""Requests and friendships."""

import asyncio
import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.identity import ratelimit
from app.social import friends as service
from app.social.models import Block, Relation, RoomInvite
from tests.identity.helpers import PASSWORD, error
from tests.social.conftest import SOCIAL


async def rows(model=Relation) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def test_request_accept_and_remove(trio):
    ada, bob, _ = trio
    result = await ada.ok("/requests", {"username": "BOB"})
    assert result["state"] == "requested" and result["player"]["username"] == "bob"
    assert result["player"]["level"] == 1
    assert await ada.outgoing() == ["bob"] and await bob.incoming() == ["ada"]
    assert await ada.friends() == [] == await bob.friends()
    # Asking again changes nothing.
    assert (await ada.request(bob))["state"] == "requested"
    assert await rows() == 1

    ada.public_id = (await bob.get())["incoming"][0]["player"]["public_id"]
    accepted = await bob.ok(f"/requests/{ada.public_id}/accept")
    assert accepted["state"] == "friends"
    assert await ada.friends() == ["bob"] and await bob.friends() == ["ada"]
    assert await ada.outgoing() == [] == await bob.incoming()
    # Accepting twice and asking a friend are harmless.
    await bob.ok(f"/requests/{ada.public_id}/accept")
    assert (await bob.request(ada))["state"] == "friends"

    await ada.ok(f"/friends/{bob.public_id or result['player']['public_id']}/remove")
    assert await ada.friends() == [] == await bob.friends()
    assert await rows() == 0


async def test_cancel(trio):
    ada, bob, cyd = trio
    await ada.request(bob)
    ada_id = (await bob.get())["incoming"][0]["player"]["public_id"]
    # Only the two involved, and each only what is theirs to do.
    for who, path in (
        (ada, f"/requests/{bob.public_id}/accept"),
        (bob, f"/requests/{ada_id}/cancel"),
        (cyd, f"/requests/{ada_id}/accept"),
        (cyd, f"/requests/{bob.public_id}/cancel"),
        (ada, f"/friends/{bob.public_id}/remove"),
    ):
        assert error(await who.post(path)) == (404, "not_found")
    await ada.ok(f"/requests/{bob.public_id}/cancel")
    assert await bob.incoming() == [] == await ada.outgoing()


async def test_declining_is_silent(trio):
    ada, bob, _ = trio
    await ada.request(bob)
    before = await ada.get()
    ada_id = (await bob.get())["incoming"][0]["player"]["public_id"]
    await bob.ok(f"/requests/{ada_id}/decline")
    assert await bob.incoming() == []
    assert await ada.get() == before
    assert (await ada.request(bob))["state"] == "requested"
    assert await bob.incoming() == []
    for path in ("accept", "decline"):
        assert error(await bob.post(f"/requests/{ada_id}/{path}")) == (404, "not_found")
    # Cancelling and asking anew shows it again.
    await ada.ok(f"/requests/{bob.public_id}/cancel")
    await ada.request(bob)
    assert await bob.incoming() == ["ada"]


async def test_asking_back_after_declining_makes_friends(trio):
    ada, bob, _ = trio
    await ada.request(bob)
    ada_id = (await bob.get())["incoming"][0]["player"]["public_id"]
    await bob.ok(f"/requests/{ada_id}/decline")
    assert (await bob.request(ada))["state"] == "friends"
    assert await ada.friends() == ["bob"]


async def test_both_asking_at_the_same_moment(member):
    for number in range(8):
        a, b = await member(f"left{number}"), await member(f"right{number}")
        one, two = await asyncio.gather(a.request(b), b.request(a))
        assert sorted([one["state"], two["state"]]) == ["friends", "requested"]
        assert await a.friends() == [b.username] and await b.friends() == [a.username]
        ratelimit.rate_limiter.reset()
    assert await rows() == 8


async def test_the_same_request_many_times_at_once(trio):
    ada, bob, _ = trio
    results = await asyncio.gather(*(ada.request(bob) for _ in range(5)))
    assert {r["state"] for r in results} == {"requested"}
    assert await rows() == 1


async def test_the_database_itself_refuses_duplicates_and_oneself(trio, sql):
    ada, bob, _ = trio
    low, high = sorted([ada.user_id, bob.user_id])
    insert = (
        "INSERT INTO friend_relations (user_low, user_high, status, requested_by, declined,"
        " created_at) VALUES (:a, :b, 'requested', :a, false, now())"
    )
    await sql(insert, a=low, b=high)
    for a, b in ((low, high), (high, low), (low, low)):
        with pytest.raises(IntegrityError):
            await sql(insert, a=a, b=b)
    for table, columns in (("blocks", "blocker_id, blocked_id, created_at"),):
        with pytest.raises(IntegrityError):
            await sql(f"INSERT INTO {table} ({columns}) VALUES (:a, :a, now())", a=low)


async def test_oneself_and_strangers_that_do_not_exist(trio):
    ada, bob, _ = trio
    assert error(await ada.post("/requests", {"username": "ADA"})) == (409, "own_account")
    mine = (await ada.get("/settings"))["invite_code"]
    assert error(await ada.post("/requests/by-code", {"invite_code": mine})) == (409, "own_account")
    await ada.request(bob)
    assert error(await ada.post("/requests", {"username": "nobody"})) == (404, "not_found")
    missing = "00000000-0000-0000-0000-000000000000"
    for path in (
        f"/requests/{missing}/accept",
        f"/requests/{missing}/decline",
        f"/requests/{missing}/cancel",
        f"/friends/{missing}/remove",
        f"/blocks/{missing}",
        f"/blocks/{missing}/unblock",
        "/requests/abc/accept",
        # The internal id is not an address of anybody.
        f"/blocks/{bob.user_id}",
    ):
        assert error(await ada.post(path)) == (404, "not_found"), path


async def test_the_invite_link(trio):
    ada, bob, cyd = trio
    code = (await ada.get("/settings"))["invite_code"]
    assert (await ada.get("/settings"))["invite_code"] == code
    result = await bob.ok("/requests/by-code", {"invite_code": code})
    assert result["state"] == "requested" and result["player"]["username"] == "ada"
    assert await ada.incoming() == ["bob"]
    renewed = (await ada.ok("/invite-code"))["invite_code"]
    assert renewed != code
    assert error(await cyd.post("/requests/by-code", {"invite_code": code})) == (404, "not_found")
    await cyd.ok("/requests/by-code", {"invite_code": renewed})


GUEST_CALLS = [
    ("GET", "", None),
    ("GET", "/blocks", None),
    ("GET", "/settings", None),
    ("PATCH", "/settings", {"status_hidden": True}),
    ("POST", "/invite-code", None),
    ("POST", "/requests", {"username": "ada"}),
    ("POST", "/requests/by-code", {"invite_code": "ABCDEFGHJK"}),
    ("POST", "/requests/x/accept", None),
    ("POST", "/requests/x/decline", None),
    ("POST", "/requests/x/cancel", None),
    ("POST", "/friends/x/remove", None),
    ("POST", "/blocks/x", None),
    ("POST", "/blocks/x/unblock", None),
    ("POST", "/invites", {"public_id": "x", "game_id": "y"}),
    ("POST", "/invites/x/accept", None),
    ("POST", "/invites/x/dismiss", None),
]


async def test_guests_and_visitors_get_nothing(trio, make_client):
    guest, visitor = make_client(), make_client()
    assert (await guest.post("/api/auth/guest")).status_code == 201
    for method, path, body in GUEST_CALLS:
        response = await guest.request(method, SOCIAL + path, json=body)
        assert error(response) == (403, "forbidden"), path
        response = await visitor.request(method, SOCIAL + path, json=body)
        assert error(response) == (401, "unauthorized"), path


async def test_nothing_private_is_told(friends):
    ada, bob, cyd = friends
    await cyd.request(ada)
    code = (await ada.get("/settings"))["invite_code"]
    answers = [
        await ada.get(),
        await bob.get(),
        await cyd.get(),
        await cyd.ok("/requests/by-code", {"invite_code": code}),
        await bob.request(cyd),
    ]
    told = json.dumps(answers)
    assert "@" not in told and "example.com" not in told
    for person in (ada, bob, cyd):
        assert person.user_id not in told
    assert set(answers[0]["friends"][0]["player"]) == {
        "public_id",
        "username",
        "display_name",
        "level",
    }
    # A stranger's overview names only those they asked or were asked by.
    assert [r["player"]["username"] for r in answers[2]["incoming"]] == []
    assert answers[2]["friends"] == []


async def test_requests_are_rate_limited(trio, monkeypatch):
    ada, _, _ = trio
    for number in range(ratelimit.FRIEND_REQUESTS_PER_USER.count):
        response = await ada.post("/requests", {"username": f"nobody{number}"})
        assert response.status_code == 404
    response = await ada.post("/requests", {"username": "bob"})
    assert error(response) == (429, "rate_limited") and int(response.headers["Retry-After"]) > 0
    response = await ada.post("/requests/by-code", {"invite_code": "ABCDEFGHJK"})
    assert response.status_code == 429


async def test_limits_on_friends_and_requests(trio, member, monkeypatch):
    ada, bob, cyd = trio
    dee = await member("dee")
    monkeypatch.setattr(service, "OUTGOING_LIMIT", 1)
    await ada.request(bob)
    assert error(await ada.post("/requests", {"username": "cyd"})) == (409, "limit_reached")
    monkeypatch.setattr(service, "FRIEND_LIMIT", 1)
    assert (await bob.request(ada))["state"] == "friends"
    await cyd.request(ada)
    cyd_id = (await ada.get())["incoming"][0]["player"]["public_id"]
    assert error(await ada.post(f"/requests/{cyd_id}/accept")) == (409, "limit_reached")
    assert error(await ada.post("/requests", {"username": "cyd"})) == (409, "limit_reached")
    await dee.request(cyd)


async def test_deleting_an_account_removes_everything(friends, sql):
    ada, bob, cyd = friends
    await cyd.request(ada)
    room = await ada.create()
    await ada.ok("/invites", {"public_id": bob.public_id, "game_id": room["game_id"]})
    await ada.ok(f"/blocks/{(await ada.get())['incoming'][0]['player']['public_id']}")
    await ada.get("/settings")
    response = await ada.client.post("/api/auth/delete", json={"password": PASSWORD})
    assert response.status_code == 200, response.text
    assert await rows() == await rows(Block) == await rows(RoomInvite) == 0
    assert await sql("SELECT 1 FROM social_players WHERE user_id = :id", id=ada.user_id) == []
    assert (await bob.get()) == {"friends": [], "incoming": [], "outgoing": [], "invites": []}
    assert (await cyd.get())["outgoing"] == []
    assert error(await bob.post(f"/friends/{ada.public_id or 'x'}/remove"))[0] == 404


async def test_a_guest_who_signs_up_has_a_public_id(member, make_client, sql):
    client = make_client()
    await client.post("/api/auth/guest")
    await client.post(
        "/api/auth/sign-up",
        json={"username": "late", "email": "late@example.com", "password": PASSWORD},
    )
    other = await member("early")
    result = await other.ok("/requests", {"username": "late"})
    ((public_id,),) = await sql("SELECT public_id::text FROM users WHERE username = 'late'")
    assert result["player"]["public_id"] == public_id
    await sql("INSERT INTO users (id, display_name) VALUES (gen_random_uuid(), 'raw')")
    assert await sql("SELECT count(*) - count(DISTINCT public_id) FROM users") == [(0,)]
