"""Asking a friend into a waiting room."""

import asyncio

from app.live.service import live
from app.social.models import RoomInvite
from tests.identity.helpers import error
from tests.live.games import count_down, open_room
from tests.social.test_friends import rows


async def invite(sender, friend, room):
    return await sender.post(
        "/invites", {"public_id": friend.public_id, "game_id": room["game_id"]}
    )


async def pending(player) -> list[dict]:
    return (await player.get())["invites"]


async def setup(friends):
    """Ada and Bob are friends and know each other's public ids."""
    ada, bob, cyd = friends
    ada.public_id = (await bob.get())["friends"][0]["player"]["public_id"]
    return ada, bob, cyd


async def test_invite_accept_and_dismiss(friends, frozen_clock):
    ada, bob, _ = await setup(friends)
    # Offline friends can be invited too.
    frozen_clock.advance(hours=1)
    room = await ada.create("coop")
    for _ in range(2):
        assert (await invite(ada, bob, room)).status_code == 200
    (got,) = await pending(bob)
    assert got["player"]["username"] == "ada" and got["mode"] == "coop"
    assert "join_code" not in got and "game_id" not in got
    target = await bob.ok(f"/invites/{got['invite_id']}/accept")
    assert target == {
        "game_id": room["game_id"],
        "join_code": room["join_code"],
        "mode": "coop",
        "difficulty": "easy",
    }
    await bob.ok(f"/invites/{got['invite_id']}/dismiss")
    assert await pending(bob) == []
    for path in ("accept", "dismiss"):
        response = await bob.post(f"/invites/{got['invite_id']}/{path}")
        assert error(response) == (404, "not_found")
    await invite(ada, bob, room)
    assert len(await pending(bob)) == 1


async def test_who_may_invite_whom(friends):
    ada, bob, cyd = await setup(friends)
    room = await ada.create()
    await invite(ada, bob, room)
    (got,) = await pending(bob)
    for response in (await cyd.post(f"/invites/{got['invite_id']}/accept"),):
        assert error(response) == (404, "not_found")
    # A stranger is not a friend; somebody else's room is none of the sender's.
    await cyd.request(bob)
    assert error(await invite(cyd, bob, room)) == (404, "not_found")
    assert error(await invite(bob, ada, room)) == (404, "not_found")
    assert error(await invite(ada, bob, {"game_id": "nothing"})) == (404, "not_found")


async def test_an_invite_ends_when_the_room_fills(friends):
    ada, bob, cyd = await setup(friends)
    room = await ada.create()
    await invite(ada, bob, room)
    socket = await cyd.join(room["game_id"])
    await socket.expect("joined")
    assert await pending(bob) == [] and await rows(RoomInvite) == 0
    assert error(await invite(ada, bob, room)) == (409, "room_full")
    # The place is free again, but the old invite stays over.
    socket.send("leave")
    await socket.closed()
    assert await pending(bob) == []


async def test_an_invite_ends_when_the_room_starts_or_ends(friends, frozen_clock):
    ada, bob, cyd = await setup(friends)
    game = await open_room(ada, cyd)
    await count_down(game)
    frozen_clock.advance(seconds=4)
    await live.sweep()
    assert error(await invite(ada, bob, {"game_id": game.id}))[0] == 409


async def test_an_invite_ends_when_the_sender_leaves_or_the_room_disappears(friends, frozen_clock):
    ada, bob, cyd = await setup(friends)
    room = await ada.create()
    await invite(ada, bob, room)
    socket = await ada.join(room["game_id"])
    await socket.expect("joined")
    socket.send("leave")
    await socket.closed()
    assert await pending(bob) == [] and await rows(RoomInvite) == 0

    room = await ada.create()
    await invite(ada, bob, room)
    frozen_clock.advance(hours=1)
    await live.sweep()
    assert await pending(bob) == [] and await rows(RoomInvite) == 0


async def test_removing_or_blocking_ends_invites_both_ways(friends, sql):
    ada, bob, _ = await setup(friends)
    for end in (f"/friends/{ada.public_id}/remove", f"/blocks/{ada.public_id}"):
        await invite(ada, bob, await ada.create())
        await invite(bob, ada, await bob.create())
        assert await rows(RoomInvite) == 2
        await bob.ok(end)
        assert await rows(RoomInvite) == 0
        # The same answer for a removed and a blocked friend.
        assert error(await invite(ada, bob, await ada.create())) == (404, "not_found")
        if "friends" in end:
            await bob.befriend(ada)


async def test_inviting_while_the_room_fills(friends):
    ada, bob, cyd = await setup(friends)
    for _ in range(5):
        room = await ada.create()
        socket = cyd.open(room["game_id"])
        socket.send("join", last_seq=None)
        await asyncio.gather(invite(ada, bob, room), socket.expect("joined"))
        assert await pending(bob) == []
        await socket.drop()
