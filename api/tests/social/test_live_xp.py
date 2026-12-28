"""XP, statistics, streaks and history from races and co-op games."""

from sqlalchemy import text

from app.db import SessionLocal
from app.live.service import live
from app.xp import rules
from app.xp.stats import _history
from tests.identity.helpers import PASSWORD
from tests.live.games import open_room, start
from tests.social.play import coop, enter, finished, parts, race, until


async def stats(player) -> dict:
    return (await player.client.get("/api/me/stats")).json()


async def history(player, **params) -> dict:
    response = await player.client.get("/api/me/games", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_numbers():
    def give(difficulty, result, correct=40, **more):
        options = {"empties": 40, "repeat": False, "earlier_today": 0, **more}
        return sum(p.xp for p in rules.live_parts(difficulty, result, correct=correct, **options))

    table = {
        "win": (25, 43, 75, 125),
        "loss": (8, 14, 24, 40),
        "forfeit_win": (10, 17, 30, 50),
        "coop": (15, 26, 45, 75),
    }
    for result, numbers in table.items():
        assert tuple(give(d, result) for d in rules.SOLO) == numbers, result
        assert give("easy", result, repeat=True) == (1 if result else 0)
    for result in ("loss", "forfeit_win", "coop"):
        assert give("hard", result, correct=9) == 0 < give("hard", result, correct=10)
    assert give("expert", "win", earlier_today=4) == 125
    assert give("expert", "win", earlier_today=5) == 31
    # A clean first solo solve is worth more than a shared one.
    assert all(give(d, "coop") < n.base + n.no_mistakes for d, n in rules.SOLO.items())


async def test_a_completed_race(friends, frozen_clock):
    a, b, _ = friends
    won, lost = await race(a, b, frozen_clock, loser=50)
    assert parts(won) == {"solved": 20, "won": 5} and won["xp"]["amount"] == 25
    assert parts(lost) == {"raced": 8}
    assert (await stats(a))["xp"] == 25 and (await stats(b))["xp"] == 8


async def test_a_loser_who_did_little_gets_nothing(friends, frozen_clock):
    a, b, _ = friends
    won, lost = await race(a, b, frozen_clock, loser=10)
    assert won["xp"]["amount"] == 25 and lost["xp"] is None
    mine, theirs = await stats(a), await stats(b)
    assert (mine["races_won"], mine["races_lost"], mine["current_streak"]) == (1, 0, 1)
    assert (theirs["races_won"], theirs["races_lost"], theirs["current_streak"]) == (0, 1, 0)


async def giving_up(a, b, clock, winner_cells: float, quitter_cells: float, how: str):
    game = await start(a, b, clock)
    total = len(game.empty)
    await enter(game, game.sa, game.empty[: round(total * winner_cells)])
    await enter(game, game.sb, game.empty[: round(total * quitter_cells)])
    if how == "away":
        await game.sb.drop()
        clock.advance(minutes=2)
        await live.sweep()
        return await until(game.sa, "finished"), None
    game.sb.send(how)
    won = await until(game.sa, "finished")
    lost = None if how == "leave" else await until(game.sb, "finished")
    return won, lost


async def test_winning_because_the_other_stopped(friends, frozen_clock):
    a, b, _ = friends
    for how in ("give_up", "leave", "away"):
        won, lost = await giving_up(a, b, frozen_clock, 0.5, 0.8, how)
        assert parts(won) == {"forfeit": 10}, how
        assert lost is None or lost["xp"] is None
    assert (await stats(a))["xp"] == 30 and (await stats(b))["xp"] == 0
    assert (await stats(b))["races_lost"] == 3


async def test_an_instant_surrender_earns_nobody_anything(friends, frozen_clock):
    a, b, _ = friends
    won, lost = await giving_up(a, b, frozen_clock, 0, 0, "give_up")
    assert won["xp"] is None and lost["xp"] is None


async def test_an_abandoned_race_earns_nothing(friends, frozen_clock):
    a, b, _ = friends
    game = await start(a, b, frozen_clock)
    await enter(game, game.sa, game.empty[:30])
    await game.sa.drop()
    await game.sb.drop()
    frozen_clock.advance(minutes=2)
    await live.sweep()
    assert (await stats(a))["xp"] == 0 and (await stats(a))["races_lost"] == 0
    (item,) = (await history(a))["items"]
    assert (item["status"], item["outcome"], item["xp"]) == ("abandoned", "abandoned", None)


async def test_coop(friends, frozen_clock):
    a, b, _ = friends
    mine, theirs = await coop(a, b, frozen_clock, first=20)
    assert parts(mine) == parts(theirs) == {"coop": 15}
    assert (await stats(a))["coop_solved"] == 1 == (await stats(b))["coop_solved"]
    mine, theirs = await coop(a, b, frozen_clock, first=3)
    assert mine["xp"] is None and parts(theirs) == {"coop": 15}


async def test_a_coop_player_who_left_gets_nothing(friends, frozen_clock):
    a, b, _ = friends
    game = await start(a, b, frozen_clock, "coop")
    half = len(game.empty) // 2
    await enter(game, game.sa, game.empty[:half])
    game.sa.send("leave")
    await game.sa.closed()
    await enter(game, game.sb, game.empty[half:])
    done = await until(game.sb, "finished")
    # Half of the grid was theirs: more than the quarter it takes.
    assert parts(done) == {"coop": 15}
    assert (await stats(a))["xp"] == 0 and (await stats(a))["coop_solved"] == 0


async def test_each_is_told_only_their_own_and_again_on_reconnect(friends, frozen_clock):
    a, b, _ = friends
    game = await start(a, b, frozen_clock)
    await enter(game, game.sb, game.empty[:20])
    await enter(game, game.sa, game.empty)
    won, lost = await finished(game)
    assert won["xp"]["amount"] == 25 and lost["xp"]["amount"] == 8
    for socket, amount in ((game.sa, 25), (game.sb, 8)):
        assert [m["xp"]["amount"] for m in socket.log if m.get("xp")] == [amount]
    for player, amount in ((a, 25), (b, 8)):
        await (game.sa if player is a else game.sb).drop()
        socket = await player.join(game.id)
        await socket.expect("joined")
        assert (await socket.expect("state"))["xp"]["amount"] == amount


async def test_many_games_with_one_person_give_less(friends, frozen_clock):
    a, b, c = friends
    amounts = []
    for _ in range(7):
        won, _ = await race(a, b, frozen_clock)
        amounts.append(won["xp"]["amount"])
    assert amounts == [25] * 5 + [6, 6]
    assert parts(won) == {"same_partner": 6}
    # Somebody else, and the next day, count in full again.
    won, _ = await race(a, c, frozen_clock)
    assert won["xp"]["amount"] == 25
    frozen_clock.advance(days=1)
    won, _ = await race(b, a, frozen_clock)
    assert won["xp"]["amount"] == 25


async def test_the_same_puzzle_again_counts_as_a_repeat(friends, frozen_clock, sql):
    a, b, _ = friends
    await sql("DELETE FROM puzzles WHERE id NOT IN (SELECT id FROM puzzles LIMIT 1)")
    first, _ = await race(a, b, frozen_clock)
    again, _ = await race(a, b, frozen_clock)
    assert first["xp"]["amount"] == 25 and parts(again) == {"repeat": 1}


async def test_a_deleted_player(friends, frozen_clock):
    a, b, _ = friends
    game = await start(a, b, frozen_clock)
    await enter(game, game.sa, game.empty[:30])
    response = await b.client.post("/api/auth/delete", json={"password": PASSWORD})
    assert response.status_code == 200, response.text
    await live.sweep()
    assert parts(await until(game.sa, "finished")) == {"forfeit": 10}


async def test_streaks_and_history_mix_all_kinds(friends, frozen_clock):
    a, b, _ = friends
    await race(a, b, frozen_clock)
    frozen_clock.advance(days=1)
    await coop(a, b, frozen_clock, first=20)
    frozen_clock.advance(days=1)
    await race(b, a, frozen_clock, loser=50)
    assert (await stats(a))["current_streak"] == 3 == (await stats(a))["longest_streak"]

    page = await history(a, page_size=2)
    second = await history(a, page=2, page_size=2)
    items = page["items"] + second["items"]
    assert page["total"] == 3 and len(second["items"]) == 1
    assert [(i["kind"], i["outcome"], i["status"], i["xp"]) for i in items] == [
        ("race", "lost", "finished", 8),
        ("coop", "solved", "finished", 15),
        ("race", "won", "finished", 25),
    ]
    assert all(i["level_id"] is None and i["number"] is None for i in items)
    assert [i["elapsed_ms"] for i in items] == [0, 0, 0]
    mine = await stats(a)
    assert (mine["races_won"], mine["races_lost"], mine["coop_solved"]) == (1, 1, 1)
    assert (mine["games_finished"], mine["play_time_ms"]) == (0, 0)


async def test_history_uses_its_indexes(friends):
    a, _, _ = friends
    async with SessionLocal() as db:
        await db.execute(text("SET LOCAL enable_seqscan = off"))
        await db.execute(text("SET LOCAL enable_bitmapscan = off"))
        # Sorting the few rows of a test can look as cheap as reading them in order.
        await db.execute(text("SET LOCAL enable_sort = off"))
        query = _history(a.user_id, 20).compile(db.bind, compile_kwargs={"literal_binds": True})
        plan = "\n".join(await db.scalars(text(f"EXPLAIN {query}")))
    assert "ix_games_history" in plan and "ix_live_seats_history" in plan, plan


async def test_a_new_room_left_open_earns_nothing(friends):
    a, b, _ = friends
    await open_room(a, b)
    assert (await stats(a))["xp"] == 0
