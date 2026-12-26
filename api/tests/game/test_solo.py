"""The solo endpoints."""

import asyncio
import logging
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.game import hooks, service
from app.game.models import GameMove, SoloGameRow
from app.identity import ratelimit
from app.puzzles.models import Puzzle


@pytest_asyncio.fixture(loop_scope="session")
async def player(client, bank):
    assert (await client.post("/api/auth/guest")).status_code == 201
    return client


class Game:
    """A started game and what a browser would know about it."""

    def __init__(self, client, puzzle, state):
        self.client, self.puzzle, self.state = client, puzzle, state
        self.url = f"/api/games/{state['game_id']}"
        self.empties = [i for i in range(81) if puzzle.clues[i] == "0"]
        self.given = next(i for i in range(81) if puzzle.clues[i] != "0")

    def right(self, cell):
        return int(self.puzzle.solution[cell])

    def wrong(self, cell):
        return self.right(cell) % 9 + 1

    async def move(self, kind, cell, digit=None, move_id=None):
        action = {"kind": kind, "cell": cell}
        if digit is not None:
            action["digit"] = digit
        body = {"move_id": move_id or str(uuid.uuid4()), "action": action}
        return await self.client.post(f"{self.url}/moves", json=body)

    async def ok(self, kind, cell, digit=None, move_id=None):
        response = await self.move(kind, cell, digit, move_id)
        assert response.status_code == 200, response.text
        return response.json()

    async def get(self):
        response = await self.client.get(self.url)
        assert response.status_code == 200, response.text
        return response.json()

    async def post(self, what):
        return await self.client.post(f"{self.url}/{what}")

    async def solve(self):
        for cell in self.empties:
            last = await self.ok("set", cell, self.right(cell))
        return last


async def start(client, puzzle, show_mistakes=True) -> Game:
    body = {"level_id": str(puzzle.id), "show_mistakes": show_mistakes}
    response = await client.post("/api/games", json=body)
    assert response.status_code == 201, response.text
    return Game(client, puzzle, response.json())


def code(response):
    return response.status_code, response.json()["error"]["code"]


async def levels(client, difficulty="easy", **params):
    response = await client.get("/api/levels", params={"difficulty": difficulty, **params})
    assert response.status_code == 200, response.text
    return response.json()


# --- Levels ----------------------------------------------------------------


async def test_levels_are_listed_in_order_without_room_puzzles(player, bank):
    page = await levels(player)
    assert page["total"] == 2
    assert [(i["number"], i["level_id"]) for i in page["items"]] == [
        (1, str(bank[0].id)),
        (2, str(bank[1].id)),
    ]
    assert page["items"][0]["completed"] is False
    assert page["items"][0]["best_time_ms"] is page["items"][0]["active_game_id"] is None
    second = await levels(player, page=2, page_size=1)
    assert [i["number"] for i in second["items"]] == [2]
    assert (await levels(player, page=10**30))["items"] == []
    assert (await levels(player, "expert")) == {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
    }


async def test_the_level_list_shows_this_players_progress(player, bank, make_client, frozen_clock):
    first = await start(player, bank[0])
    frozen_clock.advance(seconds=90)
    await first.solve()
    second = await start(player, bank[0])
    frozen_clock.advance(seconds=40)
    await second.solve()
    third = await start(player, bank[0])
    other_level = await start(player, bank[1])

    one, two = (await levels(player))["items"]
    assert (one["completed"], one["best_time_ms"]) == (True, 40_000)
    assert one["active_game_id"] == third.state["game_id"]
    assert (two["completed"], two["best_time_ms"]) == (False, None)
    assert two["active_game_id"] == other_level.state["game_id"]

    stranger = make_client()
    await stranger.post("/api/auth/guest")
    for item in (await levels(stranger))["items"]:
        assert (item["completed"], item["active_game_id"]) == (False, None)


# --- Starting and ownership ------------------------------------------------


async def test_a_new_game(player, bank):
    game = await start(player, bank[0])
    state = game.state
    assert state["board"] == {
        "puzzle": bank[0].clues,
        "grid": bank[0].clues,
        "notes": [0] * 81,
        "wrong_cells": [],
    }
    assert (state["status"], state["paused"], state["seq"]) == ("active", False, 0)
    assert (state["mistakes"], state["mistake_limit"], state["elapsed_ms"]) == (0, 3, 0)
    assert state["result"] is None
    assert await game.get() == state


@pytest.mark.parametrize("level", ["room", "nothing", "not-a-uuid", "upper"])
async def test_only_levels_can_be_started(player, bank, level):
    level_id = {
        "room": str(bank[3].id),
        "nothing": str(uuid.uuid4()),
        "not-a-uuid": "l1",
        "upper": str(bank[0].id).upper(),
    }[level]
    response = await player.post("/api/games", json={"level_id": level_id, "show_mistakes": True})
    assert code(response) == (404, "not_found")


async def test_without_a_session_there_is_nothing(client, bank):
    game = f"/api/games/{uuid.uuid4()}"
    move = {"move_id": "move-0001", "action": {"kind": "clear", "cell": 0}}
    for response in [
        await client.get("/api/levels?difficulty=easy"),
        await client.post("/api/games", json={"level_id": "l1", "show_mistakes": True}),
        await client.get(game),
        await client.post(f"{game}/moves", json=move),
        await client.post(f"{game}/pause"),
        await client.post(f"{game}/resume"),
    ]:
        assert code(response) == (401, "unauthorized")


async def test_bad_requests(player, bank):
    game = await start(player, bank[0])
    assert code(await player.get("/api/levels?difficulty=extreme")) == (422, "validation_error")
    assert code(await player.get("/api/games/..%20")) == (422, "validation_error")
    assert code(await player.get(f"/api/games/{uuid.uuid4()}")) == (404, "not_found")
    assert code(await player.get("/api/games/g1")) == (404, "not_found")
    assert code(await game.move("set", 81, 1)) == (422, "validation_error")
    assert code(await game.move("set", 0)) == (422, "validation_error")
    assert code(await game.move("clear", 0, move_id="short")) == (422, "validation_error")
    response = await player.post(f"{game.url}/pause", headers={"origin": "https://evil.example"})
    assert code(response) == (403, "forbidden")


async def test_other_peoples_games_do_not_exist(player, bank, make_client):
    game = await start(player, bank[0])
    cell = game.empties[0]
    await game.ok("set", cell, game.right(cell), move_id="the-owners-move")
    stranger = make_client()
    await stranger.post("/api/auth/guest")
    theirs = Game(stranger, bank[0], game.state)
    for response in [
        await stranger.get(theirs.url),
        await theirs.move("clear", cell),
        await theirs.move("set", cell, game.right(cell), move_id="the-owners-move"),
        await theirs.post("pause"),
        await theirs.post("resume"),
    ]:
        assert code(response) == (404, "not_found")
    assert (await game.get())["seq"] == 1


async def test_starting_again_abandons_the_old_game(player, bank, frozen_clock):
    old = await start(player, bank[0])
    cell = old.empties[0]
    await old.ok("set", cell, old.right(cell), move_id="move-before")
    frozen_clock.advance(seconds=5)
    new = await start(player, bank[0])
    assert new.state["game_id"] != old.state["game_id"]
    assert new.state["board"]["grid"] == bank[0].clues

    ended = await old.get()
    assert (ended["status"], ended["paused"], ended["elapsed_ms"]) == ("abandoned", False, 5000)
    assert ended["result"] == {
        "player_id": "p1",
        "outcome": "abandoned",
        "filled_cells": 1,
        "mistakes": 0,
        "duration_ms": None,
    }
    for response in [
        await old.move("clear", cell),
        await old.move("set", cell, old.right(cell), move_id="move-before"),
        await old.post("pause"),
        await old.post("resume"),
    ]:
        assert code(response) == (409, "game_not_active")


async def test_two_starts_at_once_leave_one_active_game(player, bank):
    body = {"level_id": str(bank[0].id), "show_mistakes": True}
    responses = await asyncio.gather(*(player.post("/api/games", json=body) for _ in range(8)))
    assert {r.status_code for r in responses} == {201}
    async with SessionLocal() as db:
        statuses = list(await db.scalars(select(SoloGameRow.status)))
    assert sorted(statuses) == ["abandoned"] * 7 + ["active"]


async def test_the_database_allows_one_active_game_per_level(player, bank):
    await start(player, bank[0])
    with pytest.raises(IntegrityError, match="uq_games_active"):
        async with SessionLocal() as db, db.begin():
            await db.execute(
                text(
                    "INSERT INTO games (id, user_id, puzzle_id, status, show_mistakes, grid,"
                    " notes, seq, mistakes, elapsed_ms, started_at)"
                    " SELECT gen_random_uuid(), user_id, puzzle_id, status, show_mistakes, grid,"
                    " notes, seq, mistakes, elapsed_ms, started_at FROM games"
                )
            )


async def test_deleting_a_user_removes_their_games_but_not_the_puzzles(player, bank):
    game = await start(player, bank[0])
    cell = game.empties[0]
    await game.ok("set", cell, game.right(cell))
    response = await player.post("/api/auth/delete", json={"password": None})
    assert response.status_code == 200, response.text
    async with SessionLocal() as db:
        for table in (SoloGameRow, GameMove):
            assert await db.scalar(select(func.count()).select_from(table)) == 0
        assert await db.scalar(select(func.count()).select_from(Puzzle)) == 4


# --- Moves -----------------------------------------------------------------


async def test_moves_change_the_board(player, bank):
    game = await start(player, bank[0])
    a = game.empties[0]
    digit = game.right(a)

    first = await game.ok("toggle_note", a, 1)
    assert first["changes"] == [{"cell": a, "digit": 0, "notes": 1, "wrong": False}]
    assert (first["seq"], first["status"], first["result"]) == (1, "active", None)

    second = await game.ok("set", a, digit)
    assert second["changes"] == [{"cell": a, "digit": digit, "notes": 0, "wrong": False}]
    assert (second["seq"], second["filled_cells"], second["mistakes"]) == (2, 1, 0)

    # A move that changes nothing is accepted, and counts in seq.
    same = await game.ok("set", a, digit)
    assert (same["seq"], same["changes"]) == (3, [])

    cleared = await game.ok("clear", a)
    assert (cleared["seq"], cleared["filled_cells"]) == (4, 0)
    state = await game.get()
    assert (state["seq"], state["board"]["grid"]) == (4, bank[0].clues)


async def test_refused_moves_change_nothing(player, bank):
    game = await start(player, bank[0])
    a = game.empties[0]
    await game.ok("set", a, game.right(a))
    before = await game.get()
    assert code(await game.move("set", game.given, 1)) == (409, "given_cell")
    assert code(await game.move("clear", game.given)) == (409, "given_cell")
    assert code(await game.move("toggle_note", game.given, 1)) == (409, "given_cell")
    assert code(await game.move("toggle_note", a, 1)) == (409, "cell_filled")
    assert await game.get() == before


async def test_the_third_shown_mistake_fails_the_game(player, bank, monkeypatch, frozen_clock):
    ended = []

    async def game_over(db, row):
        ended.append((str(row.id), row.status))

    monkeypatch.setattr(hooks, "game_over", game_over)
    game = await start(player, bank[0])
    a, b = game.empties[:2]
    one = await game.ok("set", a, game.wrong(a))
    assert (one["mistakes"], one["changes"][0]["wrong"]) == (1, True)
    assert (await game.get())["board"]["wrong_cells"] == [a]
    assert (await game.ok("set", a, game.wrong(a)))["mistakes"] == 1
    await game.ok("clear", a)
    assert (await game.ok("set", a, game.wrong(a)))["mistakes"] == 2
    frozen_clock.advance(seconds=3)
    third = await game.ok("set", b, game.wrong(b), move_id="the-last-move")
    assert (third["status"], third["mistakes"]) == ("failed", 3)
    assert third["result"] == {
        "player_id": "p1",
        "outcome": "failed",
        "filled_cells": 2,
        "mistakes": 3,
        "duration_ms": None,
    }
    frozen_clock.advance(minutes=1)
    state = await game.get()
    assert (state["status"], state["elapsed_ms"], state["paused"]) == ("failed", 3000, False)
    assert state["board"]["wrong_cells"] == sorted([a, b])
    assert code(await game.move("clear", a)) == (409, "game_not_active")
    # The lost answer to the deciding move can still be fetched.
    again = await game.ok("set", b, game.wrong(b), move_id="the-last-move")
    assert again == third
    assert ended == [(game.state["game_id"], "failed")]
    assert (await levels(player))["items"][0]["active_game_id"] is None


async def test_finishing(player, bank, frozen_clock, monkeypatch):
    ended = []

    async def game_over(db, row):
        ended.append(row.status)

    monkeypatch.setattr(hooks, "game_over", game_over)
    game = await start(player, bank[0])
    a = game.empties[0]
    await game.ok("set", a, game.wrong(a))
    frozen_clock.advance(seconds=100)
    last = await game.solve()
    assert last["status"] == "finished"
    assert last["result"] == {
        "player_id": "p1",
        "outcome": "solved",
        "filled_cells": len(game.empties),
        "mistakes": 1,
        "duration_ms": 100_000,
    }
    assert ended == ["finished"]
    state = await game.get()
    assert state["board"]["grid"] == bank[0].solution
    assert state["result"] == last["result"]


async def test_hidden_mistakes_reveal_nothing(player, bank, caplog):
    caplog.set_level(logging.DEBUG)
    game = await start(player, bank[0], show_mistakes=False)
    bodies = [game.state]
    for cell in game.empties[:5]:
        bodies.append(await game.ok("set", cell, game.wrong(cell)))
    for cell in game.empties[5:]:
        bodies.append(await game.ok("set", cell, game.right(cell)))
    bodies.append(await game.get())
    bodies.append((await game.post("pause")).json())
    bodies.append((await game.post("resume")).json())
    # Full, but wrong: still to be played, and nothing says where.
    full = bodies[-1]
    assert (full["status"], "0" in full["board"]["grid"]) == ("active", False)

    for body in bodies:
        assert body["mistakes"] is None
        assert body["result"] is None
        assert body.get("mistake_limit") is None
        assert body.get("board", {}).get("wrong_cells", []) == []
        assert not any(change["wrong"] for change in body.get("changes", []))
        assert bank[0].solution not in str(body)

    abandoned = await start(player, bank[0], show_mistakes=False)
    old = await game.get()
    assert (old["status"], old["result"]["mistakes"]) == ("abandoned", None)
    assert old["mistakes"] is None

    cells = abandoned.empties
    for cell in cells[:5]:
        await abandoned.ok("set", cell, abandoned.wrong(cell))
    for cell in cells[:5]:
        await abandoned.ok("set", cell, abandoned.right(cell))
    for cell in cells[5:]:
        last = await abandoned.ok("set", cell, abandoned.right(cell))
    assert (last["status"], last["mistakes"], last["result"]["mistakes"]) == (
        "finished",
        None,
        None,
    )
    assert bank[0].solution not in caplog.text


async def test_a_failing_server_does_not_say_the_solution(player, bank, make_client, caplog):
    game = await start(player, bank[0])
    breaking = make_client(raise_app_exceptions=False)
    breaking.cookies = player.cookies
    async with SessionLocal() as db, db.begin():
        await db.execute(text("ALTER TABLE game_moves ADD CONSTRAINT broken CHECK (seq < 0)"))
    try:
        cell = game.empties[0]
        response = await Game(breaking, bank[0], game.state).move("set", cell, game.right(cell))
    finally:
        async with SessionLocal() as db, db.begin():
            await db.execute(text("ALTER TABLE game_moves DROP CONSTRAINT broken"))
    assert code(response) == (500, "internal_error")
    assert bank[0].solution not in response.text + caplog.text
    assert (await game.get())["seq"] == 0


# --- Resends and parallel requests -----------------------------------------


async def test_a_resend_is_not_applied_twice(player, bank):
    game = await start(player, bank[0])
    a, b = game.empties[:2]
    first = await game.ok("toggle_note", a, 5, move_id="move-note-1")
    assert await game.ok("toggle_note", a, 5, move_id="move-note-1") == first
    assert (await game.get())["board"]["notes"][a] == 1 << 4

    wrong = await game.ok("set", b, game.wrong(b), move_id="move-wrong")
    await game.ok("clear", b)
    again = await game.ok("set", b, game.wrong(b), move_id="move-wrong")
    assert (again["seq"], again["changes"]) == (wrong["seq"], wrong["changes"])
    # The counters are those of now, and the mistake was counted once.
    assert (again["mistakes"], again["filled_cells"]) == (1, 0)

    for reused in [("toggle_note", a, 6), ("toggle_note", b, 5), ("clear", a, None)]:
        assert code(await game.move(*reused, move_id="move-note-1")) == (409, "move_id_reused")

    await game.post("pause")
    assert await game.ok("toggle_note", a, 5, move_id="move-note-1")
    assert (await game.get())["seq"] == 3


async def test_move_ids_belong_to_one_game(player, bank):
    one, two = await start(player, bank[0]), await start(player, bank[1])
    await one.ok("toggle_note", one.empties[0], 1, move_id="shared-id-1")
    assert (await two.ok("toggle_note", two.empties[0], 1, move_id="shared-id-1"))["seq"] == 1


async def test_only_the_latest_moves_are_remembered(player, bank, monkeypatch):
    monkeypatch.setattr(service, "MOVES_KEPT", 3)
    game = await start(player, bank[0])
    a = game.empties[0]
    for i in range(6):
        await game.ok("toggle_note", a, 1, move_id=f"toggle-{i:04}")
    async with SessionLocal() as db:
        assert sorted(await db.scalars(select(GameMove.seq))) == [4, 5, 6]


async def test_parallel_moves_are_serialised(player, bank):
    game = await start(player, bank[0])
    cells = game.empties[:12]
    responses = await asyncio.gather(*(game.ok("set", c, game.right(c)) for c in cells))
    assert sorted(r["seq"] for r in responses) == list(range(1, 13))
    state = await game.get()
    assert state["seq"] == 12
    assert all(state["board"]["grid"][c] == str(game.right(c)) for c in cells)


async def test_parallel_resends_count_once(player, bank):
    game = await start(player, bank[0])
    a = game.empties[0]
    responses = await asyncio.gather(
        *(game.ok("set", a, game.wrong(a), move_id="same-move-1") for _ in range(10))
    )
    assert {(r["seq"], r["mistakes"]) for r in responses} == {(1, 1)}


async def test_parallel_mistakes_stop_at_the_limit(player, bank):
    game = await start(player, bank[0])
    responses = await asyncio.gather(
        *(game.move("set", c, game.wrong(c)) for c in game.empties[:10])
    )
    assert sorted(r.status_code for r in responses) == [200] * 3 + [409] * 7
    state = await game.get()
    assert (state["mistakes"], state["status"], state["seq"]) == (3, "failed", 3)


# --- Pause and time --------------------------------------------------------


async def test_pauses_are_not_counted(player, bank, frozen_clock):
    game = await start(player, bank[0])
    a = game.empties[0]
    frozen_clock.advance(seconds=10)
    assert (await game.ok("toggle_note", a, 1))["elapsed_ms"] == 10_000
    frozen_clock.advance(seconds=2)
    paused = (await game.post("pause")).json()
    assert (paused["paused"], paused["elapsed_ms"], paused["status"]) == (True, 12_000, "active")
    frozen_clock.advance(minutes=30)
    assert (await game.post("pause")).json() == paused
    assert await game.get() == paused
    assert code(await game.move("toggle_note", a, 1)) == (409, "game_paused")
    resumed = (await game.post("resume")).json()
    assert (resumed["paused"], resumed["elapsed_ms"]) == (False, 12_000)
    frozen_clock.advance(seconds=1)
    assert (await game.post("resume")).json()["elapsed_ms"] == 13_000
    frozen_clock.advance(milliseconds=1500)
    assert (await game.get())["elapsed_ms"] == 14_500


async def test_a_long_silence_counts_only_up_to_the_cap(player, bank, frozen_clock):
    game = await start(player, bank[0])
    frozen_clock.advance(hours=9)
    assert (await game.get())["elapsed_ms"] == 300_000
    # Each gap is capped by itself, so thinking with requests in between counts in full.
    for _ in range(3):
        frozen_clock.advance(minutes=4)
        state = await game.get()
    assert state["elapsed_ms"] == 300_000 + 3 * 240_000


async def test_a_clock_set_back_takes_no_time_away(player, bank, frozen_clock):
    game = await start(player, bank[0])
    frozen_clock.advance(seconds=-60)
    assert (await game.get())["elapsed_ms"] == 0


# --- Rate limits -----------------------------------------------------------


async def test_quick_play_is_not_limited_but_floods_are(player, bank, monkeypatch):
    assert ratelimit.MOVES_PER_USER.count >= 600
    assert ratelimit.GAME_STARTS_PER_USER.count >= 30
    monkeypatch.setattr(ratelimit, "MOVES_PER_USER", ratelimit.Limit("test-move", 2, 60))
    monkeypatch.setattr(ratelimit, "GAME_STARTS_PER_USER", ratelimit.Limit("test-start", 1, 60))
    game = await start(player, bank[0])
    again = await player.post(
        "/api/games", json={"level_id": str(bank[1].id), "show_mistakes": True}
    )
    assert code(again) == (429, "rate_limited")
    for _ in range(2):
        await game.ok("toggle_note", game.empties[0], 1)
    refused = await game.move("toggle_note", game.empties[0], 1)
    assert code(refused) == (429, "rate_limited")
    assert int(refused.headers["retry-after"]) > 0
