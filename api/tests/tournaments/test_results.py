import asyncio
import uuid

import pytest

from app.db import SessionLocal
from app.tournaments import results, review, standings, worker
from tests.tournaments.conftest import tick


async def give(sql, player, solved: int, last_ms: int | None):
    await sql(
        "UPDATE tournament_entries SET solved_count = :s, last_solve_ms = :l WHERE user_id = :u",
        s=solved,
        l=last_ms,
        u=uuid.UUID(player.id),
    )


async def awards(sql):
    rows = await sql(
        "SELECT user_id::text, amount, parts FROM xp_awards WHERE source_kind = 'tournament'"
    )
    return {user: (amount, {p["kind"]: p["xp"] for p in parts}) for user, amount, parts in rows}


async def test_order_and_ties(public, sql, frozen_clock):
    players, tournament = await public(4)
    a, b, c, d = players
    await give(sql, a, 2, 50_000)
    await give(sql, b, 3, 90_000)
    await give(sql, c, 2, 50_000)
    await give(sql, d, 2, 40_000)
    table = await a.standings(tournament)
    assert [(r["display_name"], r["place"]) for r in table["top"]] == [
        (b.name, 1),
        (d.name, 2),
        *sorted([(a.name, 3), (c.name, 3)]),
    ]
    assert table["you"] == {
        "place": 3,
        "display_name": a.name,
        "solved": 2,
        "last_solve_ms": 50_000,
        "you": True,
    }
    assert set(table["top"][0]) == {"place", "display_name", "solved", "last_solve_ms", "you"}


async def test_own_place_outside_the_top_and_the_cache(public, sql, frozen_clock):
    (me,), tournament = await public(1)
    await sql(
        "INSERT INTO tournament_entries (id, tournament_id, position, seq, mistakes, entry_ms, "
        "moves, solved_count, last_solve_ms) "
        "SELECT gen_random_uuid(), :t, 0, 0, 0, '{}', 0, 1, n * 1000 "
        "FROM generate_series(1, 25) n",
        t=uuid.UUID(tournament["tournament_id"]),
    )
    table = await me.standings(tournament)
    assert len(table["top"]) == 20 and table["participant_count"] == 26
    assert table["you"]["place"] == 26
    assert table["top"][0]["display_name"] == "Deleted player"
    await give(sql, me, 2, 1)
    assert (await me.standings(tournament))["you"]["place"] == 26
    frozen_clock.advance(seconds=2)
    assert (await me.standings(tournament))["you"]["place"] == 1


async def test_results_are_stored_once_after_downtime(public, sql, frozen_clock):
    players, tournament = await public(5)
    for index, player in enumerate(players[:4]):
        for _ in range(4 - index):
            await player.solve(tournament, seconds=100)
    assert await awards(sql) == {}
    frozen_clock.advance(days=2)  # the server was down
    standings.reset()
    assert (await players[0].standings(tournament))["final"] is False
    await asyncio.gather(tick(), tick())
    await tick()
    got = await awards(sql)
    # Four solved something: too few for a place bonus.
    assert {got[p.id][0] for p in players[:4]} == {40, 30, 20, 10}
    assert players[4].id not in got
    assert got[players[0].id][1] == {"solved": 40}
    standings.reset()
    table = await players[4].standings(tournament)
    assert table["final"] and table["you"]["place"] == 5
    stats = (await players[0].client.get("/api/me/stats")).json()
    assert stats["xp"] == 40


async def test_the_place_bonus_needs_a_field(public, sql, frozen_clock):
    players, tournament = await public(5)
    for player in players:
        await player.solve(tournament, seconds=100)
    frozen_clock.advance(hours=1)
    await tick()
    got = await awards(sql)
    assert [got[p.id][1] for p in players[:4]] == [
        {"solved": 10, "place": 30},
        {"solved": 10, "place": 20},
        {"solved": 10, "place": 12},
        {"solved": 10},
    ]


async def test_a_private_one_of_two_accounts_earns_no_bonus(make_player, sql, frozen_clock):
    host = await make_player()
    friend = await make_player()
    tournament = await host.create()
    await friend.join(tournament)
    frozen_clock.advance(minutes=15)
    await host.solve(tournament)
    await friend.solve(tournament)
    frozen_clock.advance(hours=1)
    await tick()
    assert [parts for _, parts in (await awards(sql)).values()] == [{"solved": 10}] * 2

    # The same puzzle again, in another tournament, is a repeat.
    again = await host.create()
    [(solved,)] = await sql("SELECT DISTINCT puzzle_id FROM tournament_solves")
    ids = {"t": uuid.UUID(again["tournament_id"]), "p": solved}
    await sql("DELETE FROM tournament_puzzles WHERE tournament_id = :t AND puzzle_id = :p", **ids)
    await sql(
        "UPDATE tournament_puzzles SET puzzle_id = :p WHERE tournament_id = :t AND position = "
        "(SELECT min(position) FROM tournament_puzzles WHERE tournament_id = :t)",
        **ids,
    )
    frozen_clock.advance(minutes=15)
    await host.solve(again)
    frozen_clock.advance(hours=1)
    await tick()
    rows = await sql(
        "SELECT parts FROM xp_awards WHERE source_id = :t",
        t=uuid.UUID(again["tournament_id"]),
    )
    assert rows[0][0] == [{"kind": "repeat", "xp": 1}]


async def test_a_deleted_account_breaks_nothing(public, sql, frozen_clock):
    (a, b), tournament = await public(2)
    await a.solve(tournament, seconds=100)
    await b.solve(tournament, seconds=200)
    deleted = await a.client.post("/api/auth/delete", json={"password": "correct horse battery"})
    assert deleted.status_code == 200
    frozen_clock.advance(hours=1)
    await tick()
    table = await b.standings(tournament)
    assert table["final"] and table["you"]["place"] == 2
    assert table["top"][0]["display_name"] == "Deleted player"
    assert list(await awards(sql)) == [b.id]


async def test_a_deleted_host_leaves_the_tournament(make_player, frozen_clock):
    host = await make_player()
    guest = await make_player(account=False)
    tournament = await host.create()
    await guest.join(tournament)
    await host.client.post("/api/auth/delete", json={"password": "correct horse battery"})
    frozen_clock.advance(minutes=15)
    assert (await guest.play(tournament))["puzzle"]["number"] == 1


# --- Flags -----------------------------------------------------------------


async def flags(sql, player):
    rows = await sql(
        "SELECT review, flags, id FROM tournament_entries WHERE user_id = :u",
        u=uuid.UUID(player.id),
    )
    return rows[0]


async def test_a_strong_player_is_not_flagged(public, sql):
    (player,), tournament = await public(1)
    for _ in range(4):
        await player.solve(tournament, seconds=60)
    state, found, _ = await flags(sql, player)
    assert state is None and found is None


async def test_too_fast_is_flagged_left_out_and_reviewed(public, sql, frozen_clock):
    players, tournament = await public(6)
    cheat, *honest = players
    for _ in range(3):
        answer = await cheat.solve(tournament, seconds=15)
    assert "being checked" in answer["play"]["review_notice"]
    for index, player in enumerate(honest):
        await player.solve(tournament, seconds=100 + index)
    state, found, entry_id = await flags(sql, cheat)
    assert state == "pending"
    assert {f["reason"] for f in found} == {"too_fast"}
    assert found[0]["limit_ms"] == 90_000 and found[0]["ms"] < 90_000

    standings.reset()
    table = await honest[0].standings(tournament)
    assert cheat.name not in [r["display_name"] for r in table["top"]]
    assert table["review_notice"] is None
    own = await cheat.standings(tournament)
    assert own["you"]["place"] is None and own["review_notice"]

    frozen_clock.advance(hours=1)
    await worker.tick()
    got = await awards(sql)
    assert cheat.id not in got and got[honest[0].id][1]["place"] == 30
    listed = await review.pending()
    assert len(listed) == 1 and str(entry_id) in listed[0] and "too_fast" in listed[0]

    assert await review.decide(entry_id, True) == "approved"
    got = await awards(sql)
    assert got[cheat.id][1] == {"solved": 30, "place": 30}
    standings.reset()
    assert (await cheat.standings(tournament))["you"]["place"] == 1
    assert (await honest[0].standings(tournament))["you"]["place"] == 2
    with pytest.raises(ValueError):
        await review.decide(entry_id, False)


async def test_a_rejected_result_stays_out(public, sql, frozen_clock):
    (cheat,), tournament = await public(1)
    await cheat.solve(tournament, seconds=5)
    state, found, entry_id = await flags(sql, cheat)
    assert state == "pending" and found[0]["reason"] == "puzzle_too_fast"
    assert await review.decide(entry_id, False) == "rejected"
    frozen_clock.advance(hours=1)
    await tick()
    assert await awards(sql) == {}
    own = await cheat.standings(tournament)
    assert own["you"]["place"] is None and "not counted" in own["review_notice"]


async def test_entries_on_a_timer_are_flagged(public, sql):
    (player,), tournament = await public(1)
    for _ in range(3):
        await player.solve(tournament, gaps=[3.0] * 81)
    state, found, _ = await flags(sql, player)
    assert state == "pending" and found[0]["reason"] == "too_regular"
    assert found[0]["variation"] == 0


async def test_private_tournaments_flag_nothing(private, sql):
    host, _, tournament = private
    for _ in range(4):
        await host.solve(tournament, gaps=[0.01] * 81)
    state, found, _ = await flags(sql, host)
    assert state is None and found is None


async def test_review_of_an_unknown_entry(database):
    async with SessionLocal() as db:
        try:
            await results.review(db, uuid.uuid4(), True)
        except ValueError:
            return
    raise AssertionError("accepted")
