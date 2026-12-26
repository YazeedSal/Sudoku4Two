"""Blocking, and that the blocked player cannot find out."""

import asyncio
import json
import re

import pytest

from app.identity import ratelimit
from tests.identity.helpers import error
from tests.social.conftest import SOCIAL

IDS = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TIMES = re.compile(r'"20\d\d-[^"]*"')


def anonymous(text: str, *names: str) -> str:
    """The text without what differs between two runs that are otherwise the same."""
    text = TIMES.sub('"time"', IDS.sub("id", text))
    for number, name in enumerate(names):
        text = text.replace(name, f"name{number}")
    return text


async def view(sender, target) -> str:
    """Everything a player can ask about another, after that other one did something."""
    seen = []

    async def note(method: str, path: str, body: dict | None = None) -> None:
        response = await sender.client.request(method, path, json=body)
        seen.append(f"{method} {path} {response.status_code} {response.text}")

    other = target.public_id
    room = (await sender.create())["game_id"]
    code = target.code
    await note("GET", SOCIAL)
    await note("GET", SOCIAL + "/blocks")
    await note("POST", SOCIAL + "/requests", {"username": target.username})
    await note("POST", SOCIAL + "/requests/by-code", {"invite_code": code})
    await note("GET", SOCIAL)
    for path in ("accept", "decline"):
        await note("POST", f"{SOCIAL}/requests/{other}/{path}")
    await note("POST", f"{SOCIAL}/friends/{other}/remove")
    await note("POST", SOCIAL + "/invites", {"public_id": other, "game_id": room})
    for period in ("week", "all"):
        for scope in ("everyone", "friends"):
            await note("GET", f"/api/leaderboard?period={period}&scope={scope}")
    await note("POST", f"{SOCIAL}/requests/{other}/cancel")
    await note("GET", SOCIAL)
    await note("POST", SOCIAL + "/requests", {"username": target.username})
    await note("GET", SOCIAL)
    await note("POST", f"{SOCIAL}/blocks/{other}")
    await note("POST", f"{SOCIAL}/blocks/{other}/unblock")
    await note("GET", SOCIAL)
    return anonymous("\n".join(seen), sender.username, target.username, room, code)


@pytest.mark.parametrize("before", ["nothing", "request", "friends", "their_request"])
async def test_blocked_looks_like_ignored(member, before):
    """The same history, ending in a block or in the quiet way of saying no."""
    views = []
    for variant in ("quiet", "block"):
        ratelimit.rate_limiter.reset()
        sender, target = await member(f"{variant}_s"), await member(f"{variant}_t")
        target.code = (await target.get("/settings"))["invite_code"]
        await sender.request(target)
        sender.public_id = (await target.get())["incoming"][0]["player"]["public_id"]
        await sender.ok(f"/requests/{target.public_id}/cancel")
        if before == "request":
            await sender.request(target)
        elif before == "friends":
            await sender.befriend(target)
        elif before == "their_request":
            await target.request(sender)
        if variant == "block":
            await target.ok(f"/blocks/{sender.public_id}")
        # What an unhappy player could do without blocking.
        elif before == "request":
            await target.ok(f"/requests/{sender.public_id}/decline")
        elif before == "friends":
            await target.ok(f"/friends/{sender.public_id}/remove")
        elif before == "their_request":
            await target.ok(f"/requests/{sender.public_id}/cancel")
        views.append(await view(sender, target))
    quiet, blocked = (v.replace("quiet_", "x_").replace("block_", "x_") for v in views)
    assert quiet == blocked


async def test_blocking_ends_everything_and_hides_new_requests(friends):
    ada, bob, _ = friends
    room = await bob.create()
    ada_id = (await bob.get())["friends"][0]["player"]["public_id"]
    await bob.ok("/invites", {"public_id": ada_id, "game_id": room["game_id"]})
    await ada.ok(f"/blocks/{bob.public_id}")
    await ada.ok(f"/blocks/{bob.public_id}")
    assert [p["username"] for p in (await ada.get("/blocks"))["items"]] == ["bob"]
    assert await ada.friends() == [] == await bob.friends()
    assert (await ada.get())["invites"] == []
    assert error(await ada.post("/requests", {"username": "bob"})) == (409, "blocked_by_you")

    assert (await bob.request(ada))["state"] == "requested"
    assert await bob.outgoing() == ["ada"] and await ada.incoming() == []
    bob_id = bob.public_id
    for path in (f"/requests/{bob_id}/accept", f"/requests/{bob_id}/decline"):
        assert error(await ada.post(path)) == (404, "not_found")

    # Unblocking does not bring the old request back, but a new one is shown.
    await ada.ok(f"/blocks/{bob_id}/unblock")
    assert error(await ada.post(f"/blocks/{bob_id}/unblock")) == (404, "not_found")
    assert await ada.incoming() == []
    await bob.ok(f"/requests/{ada.public_id}/cancel")
    await bob.request(ada)
    assert await ada.incoming() == ["bob"]


async def test_blocking_from_both_sides(friends):
    ada, bob, _ = friends
    ada_id = (await bob.get())["friends"][0]["player"]["public_id"]
    await asyncio.gather(ada.ok(f"/blocks/{bob.public_id}"), bob.ok(f"/blocks/{ada_id}"))
    assert await ada.friends() == [] == await bob.friends()
    for one, name in ((ada, "bob"), (bob, "ada")):
        assert [p["username"] for p in (await one.get("/blocks"))["items"]] == [name]
        assert error(await one.post("/requests", {"username": name})) == (409, "blocked_by_you")
    await ada.ok(f"/blocks/{bob.public_id}/unblock")
    # Bob still blocks Ada, so this stays unseen.
    assert (await ada.request(bob))["state"] == "requested"
    assert await bob.incoming() == []
    await bob.ok(f"/blocks/{ada_id}/unblock")
    assert (await bob.request(ada))["state"] == "friends"


async def test_blocking_while_the_other_one_asks(member):
    for number in range(8):
        ratelimit.rate_limiter.reset()
        ada, bob = await member(f"ada{number}"), await member(f"bob{number}")
        await ada.request(bob)
        bob_id = bob.public_id
        ada_id = (await bob.get())["incoming"][0]["player"]["public_id"]
        calls = [bob.post(f"/requests/{ada_id}/accept"), ada.post(f"/blocks/{bob_id}")]
        if number % 2:
            calls.reverse()
        await asyncio.gather(*calls)
        assert await ada.friends() == [] == await bob.friends()
        assert await ada.incoming() == [] == await ada.outgoing()


async def test_a_blocked_player_on_the_leaderboard_looks_like_anyone(friends):
    ada, bob, _ = friends
    before = (await bob.client.get("/api/leaderboard?period=all")).json()
    await ada.ok(f"/blocks/{bob.public_id}")
    assert (await bob.client.get("/api/leaderboard?period=all")).json() == before
    assert "block" not in json.dumps(await bob.get())
