"""What friends see each other doing."""

import uuid

import pytest

from app.db import SessionLocal
from app.game import clock
from app.live.service import live
from app.puzzles.models import LEVEL_POOL, Puzzle
from app.social import presence
from tests.game.puzzles import FIXED
from tests.live.games import count_down, open_room
from tests.social.play import race

OFFLINE = {"state": "offline", "difficulty": None}
ONLINE = {"state": "online", "difficulty": None}


def easy(state: str) -> dict:
    return {"state": state, "difficulty": "easy"}


async def test_online_follows_recent_requests(friends, frozen_clock):
    ada, bob, _ = friends
    assert await ada.status_of(bob) == ONLINE
    frozen_clock.advance(seconds=149)
    assert await ada.status_of(bob) == ONLINE
    frozen_clock.advance(seconds=1)
    assert await ada.status_of(bob) == OFFLINE
    # Any request of an account will do.
    await bob.client.get("/api/auth/me")
    assert await ada.status_of(bob) == ONLINE


async def test_the_time_of_a_request_is_written_at_most_once_a_minute(friends, frozen_clock, sql):
    ada, _, _ = friends

    async def seen():
        ((value,),) = await sql(
            "SELECT last_seen_at FROM social_players WHERE user_id = :id", id=ada.user_id
        )
        return value

    first = await seen()
    frozen_clock.advance(seconds=59)
    await ada.get()
    assert await seen() == first
    frozen_clock.advance(seconds=1)
    await ada.get()
    assert await seen() == clock.now()
    assert presence.TOUCH_EVERY < presence.ONLINE_WINDOW


async def test_playing_solo(friends, frozen_clock):
    ada, bob, _ = friends
    clues, solution = FIXED[0]
    level = Puzzle(
        id=uuid.uuid4(),
        clues=clues[::-1],
        solution=solution[::-1],
        difficulty="hard",
        score=40,
        pool=LEVEL_POOL,
        number=1,
    )
    async with SessionLocal() as db, db.begin():
        db.add(level)
    game = await bob.client.post(
        "/api/games", json={"level_id": str(level.id), "show_mistakes": True}
    )
    assert game.status_code == 201, game.text
    url = f"/api/games/{game.json()['game_id']}"
    solo = {"state": "solo", "difficulty": "hard"}
    assert await ada.status_of(bob) == solo
    await bob.client.post(f"{url}/pause")
    assert await ada.status_of(bob) == ONLINE
    await bob.client.post(f"{url}/resume")
    assert await ada.status_of(bob) == solo
    # A game left open while doing something else.
    for _ in range(4):
        frozen_clock.advance(minutes=1)
        await bob.get()
    assert await ada.status_of(bob) == ONLINE


async def test_rooms_races_and_coop(friends, frozen_clock):
    ada, bob, cyd = friends
    room = await bob.create()
    # Not there yet.
    assert await ada.status_of(bob) == ONLINE
    socket = await bob.join(room["game_id"])
    await socket.expect("joined")
    assert await ada.status_of(bob) == easy("waiting")
    # A live connection alone is enough to be online.
    frozen_clock.advance(minutes=10)
    assert await ada.status_of(bob) == easy("waiting")
    await socket.drop()
    frozen_clock.advance(minutes=10)
    assert await ada.status_of(bob) == OFFLINE

    for mode in ("race", "coop"):
        game = await open_room(cyd, bob, mode)
        assert await ada.status_of(bob) == easy(mode)
        await count_down(game)
        assert await ada.status_of(bob) == easy(mode)
        frozen_clock.advance(seconds=4)
        await live.sweep()
        assert await ada.status_of(bob) == easy(mode)
        await game.sa.drop()
        await game.sb.drop()
        frozen_clock.advance(minutes=10)
        assert await ada.status_of(bob) == OFFLINE
        await bob.get()
        assert await ada.status_of(bob) == ONLINE


async def test_after_a_game_the_player_is_online(friends, frozen_clock):
    ada, bob, cyd = friends
    await race(bob, cyd, frozen_clock)
    assert await ada.status_of(bob) == ONLINE


@pytest.mark.parametrize("doing", ["online", "waiting"])
async def test_a_hidden_player_looks_offline_everywhere(friends, doing):
    ada, bob, _ = friends
    if doing == "waiting":
        socket = await bob.join((await bob.create())["game_id"])
        await socket.expect("joined")
    assert (await ada.status_of(bob))["state"] == doing
    response = await bob.client.patch("/api/social/settings", json={"status_hidden": True})
    assert response.json()["status_hidden"] is True
    assert await ada.status_of(bob) == OFFLINE
    # The hidden one still sees the others.
    assert await bob.status_of(ada) == ONLINE
    await bob.client.patch("/api/social/settings", json={"status_hidden": False})
    assert (await ada.status_of(bob))["state"] == doing


async def test_only_friends_see_a_status(friends):
    ada, bob, cyd = friends
    await cyd.request(ada)
    seen = await cyd.get()
    assert seen["friends"] == [] and all("status" not in r for r in seen["outgoing"])
