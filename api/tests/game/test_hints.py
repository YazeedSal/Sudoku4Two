"""Hints over the API: who gets one, what it tells and what it costs."""

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.db import SessionLocal
from app.game.models import SoloGameRow
from app.identity import ratelimit
from engine.grid import EMPTY
from tests.game.test_solo import code, levels, start


@pytest_asyncio.fixture(loop_scope="session")
async def player(client, bank):
    assert (await client.post("/api/auth/guest")).status_code == 201
    return client


async def hint(game):
    response = await game.post("hint")
    assert response.status_code == 200, response.text
    return response.json()


async def stored(game) -> SoloGameRow:
    async with SessionLocal() as db:
        return await db.scalar(select(SoloGameRow).where(SoloGameRow.id == game.state["game_id"]))


async def follow(game):
    """Solves the game by hints alone. Returns the last move's answer."""
    grid = (await game.get())["board"]["grid"]
    last = None
    while EMPTY in grid:
        answer = await hint(game)
        assert answer["kind"] == "logic" and answer["grid"] == grid
        for step in answer["steps"]:
            for removed in step["remove"]:
                assert game.right(removed["cell"]) != removed["digit"]
        placed = answer["steps"][-1]["place"]
        assert placed["digit"] == game.right(placed["cell"])
        last = await game.ok("set", placed["cell"], placed["digit"])
        cell = placed["cell"]
        grid = grid[:cell] + str(placed["digit"]) + grid[cell + 1 :]
    return last


async def test_a_hint_says_the_next_step_and_never_the_solution(player, bank):
    game = await start(player, bank[0])
    response = await game.post("hint")
    assert response.status_code == 200
    answer = response.json()
    assert (answer["kind"], answer["seq"], answer["hints_used"]) == ("logic", 0, 1)
    assert answer["grid"] == bank[0].clues
    assert bank[0].solution not in response.text
    last = answer["steps"][-1]
    assert last["place"]["digit"] == game.right(last["place"]["cell"])
    assert (await game.get())["hints_used"] == 1


async def test_asking_again_without_a_move_is_free(player, bank):
    game = await start(player, bank[0])
    first = await hint(game)
    assert await hint(game) == first
    # Notes are not digits: the same position.
    await game.ok("toggle_note", game.empties[0], 1)
    again = await hint(game)
    assert (again["hints_used"], again["steps"]) == (1, first["steps"])
    await game.ok("set", game.empties[0], game.right(game.empties[0]))
    assert (await hint(game))["hints_used"] == 2


async def test_a_wrong_digit_is_named_and_not_counted(player, bank):
    game = await start(player, bank[0])
    cell = game.empties[3]
    await game.ok("set", cell, game.wrong(cell))
    answer = await hint(game)
    assert (answer["kind"], answer["hints_used"]) == ("wrong_digit", 0)
    (step,) = answer["steps"]
    assert (step["cells"], step["place"], step["remove"]) == ([cell], None, [])
    assert f"The {game.wrong(cell)} in row" in step["why"]
    assert (await stored(game)).hints_used == 0


async def test_a_game_that_hides_mistakes_has_no_hints(player, bank):
    game = await start(player, bank[0], show_mistakes=False)
    await game.ok("set", game.empties[0], game.wrong(game.empties[0]))
    assert code(await game.post("hint")) == (409, "hints_off")
    row = await stored(game)
    assert (row.hints_used, row.hinted_grid) == (0, None)


async def test_no_hint_while_paused_or_after_the_end(player, bank):
    game = await start(player, bank[0])
    await game.post("pause")
    assert code(await game.post("hint")) == (409, "game_paused")
    await game.post("resume")
    for cell in game.empties[:3]:
        await game.ok("set", cell, game.wrong(cell))
    assert code(await game.post("hint")) == (409, "game_not_active")
    solved = await start(player, bank[0])
    await solved.solve()
    assert code(await solved.post("hint")) == (409, "game_not_active")
    abandoned = await start(player, bank[1])
    await start(player, bank[1])
    assert code(await abandoned.post("hint")) == (409, "game_not_active")


async def test_only_your_own_game(player, make_client, bank):
    game = await start(player, bank[0])
    other = make_client("203.0.113.9")
    url = f"{game.url}/hint"
    assert code(await other.post(url)) == (401, "unauthorized")
    await other.post("/api/auth/guest")
    assert code(await other.post(url)) == (404, "not_found")
    assert (await stored(game)).hints_used == 0


async def test_a_room_has_no_hints(player, bank):
    room = await player.post("/api/rooms", json={"mode": "race", "difficulty": "easy"})
    assert room.status_code == 201, room.text
    url = f"/api/games/{room.json()['game_id']}/hint"
    assert code(await player.post(url)) == (404, "not_found")


async def test_hints_are_limited(player, bank, monkeypatch):
    monkeypatch.setattr(ratelimit, "HINTS_PER_USER", ratelimit.Limit("hint-test", 2, 60))
    game = await start(player, bank[0])
    await hint(game)
    await hint(game)
    response = await game.post("hint")
    assert code(response) == (429, "rate_limited")
    assert int(response.headers["Retry-After"]) > 0


async def test_time_is_counted_up_to_a_hint(player, bank, frozen_clock):
    game = await start(player, bank[0])
    frozen_clock.advance(seconds=20)
    await hint(game)
    assert (await stored(game)).elapsed_ms == 20_000


def parts(answer):
    return {part["kind"]: part["xp"] for part in answer["xp"]["parts"]}


@pytest.mark.parametrize(
    ("hinted", "expected"),
    [(False, {"solved": 20, "no_mistakes": 5, "speed": 4}), (True, {"solved": 20})],
)
async def test_a_hint_costs_the_bonuses_and_the_best_time(player, bank, hinted, expected):
    game = await start(player, bank[0])
    if hinted:
        await hint(game)
    last = await game.solve()
    assert parts(last) == expected
    after = await game.get()
    assert (after["hints_used"], after["xp"]) == (int(hinted), last["xp"])
    level = (await levels(player))["items"][0]
    assert level["completed"] is True
    assert level["best_time_ms"] == (None if hinted else 0)
    stats = (await player.get("/api/me/stats")).json()["difficulties"][0]
    assert stats["finished"] == 1
    assert stats["best_time_ms"] == (None if hinted else 0)
    assert stats["average_time_ms"] == 0


async def test_a_whole_level_can_be_solved_by_hints(player, bank):
    game = await start(player, bank[2])
    last = await follow(game)
    assert last["status"] == "finished"
    assert parts(last) == {"solved": 35}
    assert (await game.get())["hints_used"] == len(game.empties)
