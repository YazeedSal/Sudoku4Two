"""Levels downloaded for offline play, and their results."""

import asyncio
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.db import SessionLocal
from app.game.models import OfflineLevelRow
from app.identity import ratelimit
from app.xp import rules
from tests.identity.helpers import PASSWORD, sign_in, sign_up


@pytest_asyncio.fixture(loop_scope="session")
async def player(client, bank):
    response = await client.post("/api/auth/guest")
    assert response.status_code == 201
    return client


async def download(client, difficulty="easy", count=10, exclude=()):
    body = {"difficulty": difficulty, "count": count, "exclude": list(exclude)}
    response = await client.post("/api/offline/levels", json=body)
    assert response.status_code == 200, response.text
    for level in response.json()["levels"]:
        client.__dict__.setdefault("tickets", {})[level["level_id"]] = level["ticket"]
    return response.json()


def result(client, puzzle, **changes):
    """A solved game of a level this client has downloaded."""
    return {
        "ticket": client.tickets[str(puzzle.id)],
        "result_id": str(uuid.uuid4()),
        "grid": puzzle.solution,
        **changes,
    }


async def send(client, body):
    return await client.post("/api/offline/results", json=body)


async def ok(client, body):
    response = await send(client, body)
    assert response.status_code == 200, response.text
    return response.json()


def code(response):
    return response.status_code, response.json()["error"]["code"]


def kinds(answer):
    return [(part["kind"], part["xp"]) for part in answer["xp"]["parts"]]


async def stats(client):
    return (await client.get("/api/me/stats")).json()


async def test_download_gives_the_unsolved_levels_without_solutions(player, bank):
    answer = await download(player)
    assert [(lv["number"], lv["puzzle"]) for lv in answer["levels"]] == [
        (1, bank[0].clues),
        (2, bank[1].clues),
    ]
    assert bank[0].solution not in str(answer)
    # The same ticket however often it is downloaded.
    assert await download(player) == answer
    # What the device holds, and what was solved, is left out.
    assert [
        lv["number"] for lv in (await download(player, exclude=[str(bank[0].id)]))["levels"]
    ] == [2]
    await ok(player, result(player, bank[0]))
    assert [lv["number"] for lv in (await download(player))["levels"]] == [2]
    assert (await download(player, exclude=[str(bank[1].id), "nonsense"]))["levels"] == []


async def test_downloading_needs_a_player(client, bank):
    body = {"difficulty": "easy", "count": 1, "exclude": []}
    assert code(await client.post("/api/offline/levels", json=body)) == (401, "unauthorized")


async def test_a_result_earns_the_base_only_and_no_best_time(player, bank):
    await download(player)
    answer = await ok(player, result(player, bank[0]))
    assert kinds(answer) == [("solved", rules.SOLO["easy"].base)]

    page = (await player.get("/api/levels?difficulty=easy")).json()
    assert (page["items"][0]["completed"], page["items"][0]["best_time_ms"]) == (True, None)
    mine = await stats(player)
    easy = mine["difficulties"][0]
    assert (easy["finished"], easy["best_time_ms"], easy["average_time_ms"]) == (1, None, None)
    assert (mine["xp"], mine["current_streak"], mine["play_time_ms"]) == (20, 1, 0)
    [past] = (await player.get("/api/me/games")).json()["items"]
    assert (past["offline"], past["elapsed_ms"], past["xp"]) == (True, 0, 20)
    game = (await player.get(f"/api/games/{answer['game_id']}")).json()
    assert game["mistakes"] is None and game["result"]["duration_ms"] is None


async def test_sending_again_counts_once(player, bank, frozen_clock):
    await download(player)
    body = result(player, bank[0])
    first = await ok(player, body)
    frozen_clock.advance(days=2)
    assert await ok(player, body) == first
    assert (await stats(player))["xp"] == 20
    assert code(await send(player, {**body, "grid": "1" * 81})) == (409, "move_id_reused")
    other = {**body, "ticket": player.tickets[str(bank[1].id)], "grid": bank[1].solution}
    assert code(await send(player, other)) == (409, "move_id_reused")


async def test_two_at_once_count_once(player, bank):
    await download(player)
    body = result(player, bank[0])
    answers = await asyncio.gather(*(ok(player, body) for _ in range(4)))
    assert all(answer == answers[0] for answer in answers)
    assert (await stats(player))["xp"] == 20


async def test_two_results_for_one_level_at_once_are_a_solve_and_a_repeat(player, bank):
    await download(player)
    answers = await asyncio.gather(*(ok(player, result(player, bank[0])) for _ in range(2)))
    assert sorted(kinds(answer)[0] for answer in answers) == [("repeat", 1), ("solved", 20)]


@pytest.mark.parametrize("grid", ["clues", "altered", "other"])
async def test_a_grid_that_is_not_the_solution_is_refused(player, bank, grid):
    await download(player)
    solution = bank[0].solution
    wrong = {
        "clues": bank[0].clues,
        "altered": solution[:-1] + str(int(solution[-1]) % 9 + 1),
        "other": bank[1].solution,
    }[grid]
    assert code(await send(player, result(player, bank[0], grid=wrong))) == (409, "wrong_grid")
    assert (await stats(player))["xp"] == 0


async def test_only_a_level_given_to_this_player_counts(player, bank):
    await download(player)
    # A ticket nobody was given, and not a ticket at all. A level id is no ticket either.
    for ticket in (str(uuid.uuid4()), "l1", str(bank[0].id)):
        body = result(player, bank[0], ticket=ticket)
        assert code(await send(player, body)) == (404, "not_found")
    # A room puzzle is never given out.
    assert str(bank[3].id) not in str(await download(player))


async def test_a_result_of_another_player_is_refused(player, bank, make_client):
    other = make_client()
    await other.post("/api/auth/guest")
    await download(player)
    await download(other)
    # A device that changed hands between looking and sending.
    body = result(player, bank[0])
    assert code(await send(other, body)) == (409, "wrong_player")
    assert (await stats(other))["xp"] == 0
    await ok(player, body)
    assert code(await send(other, body)) == (409, "wrong_player")


async def test_a_guest_who_signs_up_keeps_the_waiting_results(player, bank):
    await download(player)
    body = result(player, bank[0])
    await sign_up(player)
    assert kinds(await ok(player, body)) == [("solved", 20)]


async def test_results_wait_for_their_account(player, bank):
    await sign_up(player)
    await download(player)
    body = result(player, bank[0])
    await player.post("/api/auth/sign-out")
    assert code(await send(player, body)) == (401, "unauthorized")
    assert (await sign_in(player, password=PASSWORD)).status_code == 200
    await ok(player, body)


async def test_a_level_solved_online_meanwhile_makes_it_a_repeat(player, bank):
    await download(player)
    start = {"level_id": str(bank[0].id), "show_mistakes": True}
    game = (await player.post("/api/games", json=start)).json()
    # An active online game stays as it is.
    await ok(player, result(player, bank[1]))
    for cell in (i for i in range(81) if bank[0].clues[i] == "0"):
        move = {
            "move_id": str(uuid.uuid4()),
            "action": {"kind": "set", "cell": cell, "digit": int(bank[0].solution[cell])},
        }
        last = await player.post(f"/api/games/{game['game_id']}/moves", json=move)
    # Downloaded before it was started: the puzzle may have been studied.
    assert [p["kind"] for p in last.json()["xp"]["parts"]] == ["solved", "no_mistakes"]
    assert kinds(await ok(player, result(player, bank[0]))) == [("repeat", 1)]


async def test_an_active_online_game_stays_when_a_result_arrives(player, bank):
    await download(player)
    start = {"level_id": str(bank[0].id), "show_mistakes": True}
    game = (await player.post("/api/games", json=start)).json()
    await ok(player, result(player, bank[0]))
    assert (await player.get(f"/api/games/{game['game_id']}")).json()["status"] == "active"


async def test_over_the_daily_limit_nothing_is_lost(player, bank, frozen_clock, monkeypatch):
    monkeypatch.setattr(rules, "OFFLINE_GAMES_PER_DAY", 2)
    await download(player)
    bodies = [result(player, bank[0]) for _ in range(3)]
    await ok(player, bodies[0])
    await ok(player, bodies[1])
    refused = await send(player, bodies[2])
    assert code(refused) == (429, "limit_reached")
    assert refused.headers["retry-after"] == str(12 * 3600)
    # What was counted is still answered.
    await ok(player, bodies[0])
    frozen_clock.advance(hours=12)
    assert kinds(await ok(player, bodies[2])) == [("repeat", 1)]


async def test_submissions_are_rate_limited(player, bank, monkeypatch):
    limit = ratelimit.Limit("offline-result-user", 1, 60)
    monkeypatch.setattr(ratelimit, "OFFLINE_RESULTS_PER_USER", limit)
    await download(player)
    await ok(player, result(player, bank[0]))
    assert code(await send(player, result(player, bank[1]))) == (429, "rate_limited")


async def test_deleting_the_player_removes_the_downloads(player, bank):
    await download(player)
    await player.post("/api/auth/delete", json={"password": None})
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(OfflineLevelRow)) == 0
