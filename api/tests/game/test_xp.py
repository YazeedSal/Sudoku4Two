"""XP, levels, streaks, statistics and history."""

import asyncio
import subprocess
import sys
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select, text, update

from app.db import SessionLocal
from app.game.models import SoloGameRow
from app.identity.models import User
from app.xp import backfill, leaderboard, rules, service, stats
from app.xp.models import PlayerXp, XpAward
from tests.conftest import API_DIR
from tests.game.test_solo import start
from tests.identity.helpers import account


@pytest_asyncio.fixture(loop_scope="session")
async def player(client, bank):
    assert (await client.post("/api/auth/guest")).status_code == 201
    return client


async def solved(player, puzzle, frozen_clock, seconds=60, show_mistakes=True, mistakes=0):
    """Plays a whole game, and returns it and the answer to its last move."""
    game = await start(player, puzzle, show_mistakes)
    for cell in game.empties[:mistakes]:
        await game.ok("set", cell, game.wrong(cell))
    frozen_clock.time += timedelta(seconds=seconds)
    # Silence only counts up to five minutes, so long games need requests in between.
    return game, await game.solve()


async def slow(player, puzzle, frozen_clock, minutes):
    game = await start(player, puzzle)
    for _ in range(minutes):
        frozen_clock.advance(minutes=1)
        await game.get()
    return await game.solve()


def parts(body):
    return {part["kind"]: part["xp"] for part in body["xp"]["parts"]}


async def my_stats(client):
    response = await client.get("/api/me/stats")
    assert response.status_code == 200, response.text
    return response.json()


async def history(client, **params):
    response = await client.get("/api/me/games", params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def rows(model):
    async with SessionLocal() as db:
        return list(await db.scalars(select(model)))


# --- The numbers -----------------------------------------------------------


def test_levels_start_where_they_say():
    assert [rules.xp_for_level(n) for n in (1, 2, 5, 10, 20)] == [0, 50, 350, 1350, 5225]
    for level in range(1, 2000):
        start_xp = rules.xp_for_level(level)
        assert rules.level_for(start_xp) == level
        assert rules.level_for(rules.xp_for_level(level + 1) - 1) == level
    assert rules.level_for(10**15) > 1_000_000


@pytest.mark.parametrize("difficulty", list(rules.SOLO))
def test_parts_by_difficulty(difficulty):
    n = rules.SOLO[difficulty]

    def total(**changes):
        facts = {
            "mistakes": 0,
            "elapsed_ms": n.speed_limit_ms,
            "repeat": False,
            "first_attempt": True,
            **changes,
        }
        return sum(p.xp for p in rules.solo_parts(difficulty, **facts))

    assert total() == n.base + n.no_mistakes + n.speed
    assert total(mistakes=1) == n.base + n.speed
    assert total(elapsed_ms=n.speed_limit_ms + 1) == n.base + n.no_mistakes
    assert total(first_attempt=False) == n.base + n.no_mistakes
    assert total(repeat=True) == n.base // 20 > 0


@pytest.mark.parametrize(
    ("days", "today", "expected"),
    [
        ([], 10, (0, 0)),
        ([10], 10, (1, 1)),
        ([8, 9], 10, (2, 2)),
        ([7, 8], 10, (0, 2)),
        ([1, 2, 3, 5, 6], 6, (2, 3)),
    ],
)
def test_streaks(days, today, expected):
    assert stats.streaks([date(2026, 1, d) for d in days], date(2026, 1, today)) == expected


# --- Awarding --------------------------------------------------------------


async def test_a_solved_game_says_what_it_earned_and_keeps_saying_it(player, bank, frozen_clock):
    game = await start(player, bank[0])
    assert game.state["xp"] is None
    a = game.empties[0]
    assert (await game.ok("set", a, game.right(a), move_id="first-move"))["xp"] is None
    frozen_clock.advance(seconds=60)
    for cell in game.empties[1:-1]:
        await game.ok("set", cell, game.right(cell))
    cell = game.empties[-1]
    last = await game.ok("set", cell, game.right(cell), move_id="last-move")
    expected = {
        "amount": 29,
        "parts": [
            {"kind": "solved", "xp": 20},
            {"kind": "no_mistakes", "xp": 5},
            {"kind": "speed", "xp": 4},
        ],
        "level_before": 1,
        "level_after": 1,
    }
    assert last["xp"] == expected
    assert await game.ok("set", cell, game.right(cell), move_id="last-move") == last
    assert (await game.ok("set", a, game.right(a), move_id="first-move"))["xp"] == expected
    assert (await game.get())["xp"] == expected

    # Later gains do not change what an earlier game reports, and a level can be gained.
    _, other = await solved(player, bank[1], frozen_clock)
    assert (other["xp"]["level_before"], other["xp"]["level_after"]) == (1, 2)
    assert (await game.get())["xp"] == expected

    awards = await rows(XpAward)
    assert (
        sorted((a.source_kind, a.reason, a.amount) for a in awards) == [("solo", "solved", 29)] * 2
    )
    assert (await my_stats(player))["xp"] == 58


async def test_failed_and_abandoned_games_earn_nothing(player, bank):
    abandoned = await start(player, bank[0])
    failed = await start(player, bank[0])
    for cell in failed.empties[:3]:
        last = await failed.ok("set", cell, failed.wrong(cell))
    assert (last["status"], last["xp"]) == ("failed", None)
    assert (await abandoned.get())["xp"] is (await failed.get())["xp"] is None
    assert await rows(XpAward) == []
    me = await my_stats(player)
    assert (me["xp"], me["level"], me["current_streak"]) == (0, 1, 0)
    assert (me["games_failed"], me["games_abandoned"], me["games_finished"]) == (1, 1, 0)


@pytest.mark.parametrize("show_mistakes", [True, False])
async def test_a_repeat_gives_very_little(player, bank, frozen_clock, show_mistakes):
    await solved(player, bank[2], frozen_clock)
    for _ in range(2):
        _, again = await solved(player, bank[2], frozen_clock, 1, show_mistakes)
        assert parts(again) == {"repeat": 1}


async def test_speed_counts_only_on_the_first_attempt(player, bank, frozen_clock):
    await start(player, bank[0])  # looked at, then started again
    _, again = await solved(player, bank[0], frozen_clock, 1)
    assert parts(again) == {"solved": 20, "no_mistakes": 5}

    await (await start(player, bank[1])).get()
    game = await start(player, bank[1])
    for cell in game.empties[:3]:
        await game.ok("set", cell, game.wrong(cell))
    _, after_failing = await solved(player, bank[1], frozen_clock, 1)
    assert "speed" not in parts(after_failing)


async def test_slow_and_careless_games_get_the_base_only(player, bank, frozen_clock):
    last = await slow(player, bank[0], frozen_clock, 6)
    assert parts(last) == {"solved": 20, "no_mistakes": 5}
    _, last = await solved(player, bank[2], frozen_clock, mistakes=1)
    assert parts(last) == {"solved": 35, "speed": 7}


@pytest.mark.parametrize("mistakes", [0, 1, 7])
async def test_hidden_mistakes_show_only_as_a_bonus_after_the_end(
    player, bank, frozen_clock, mistakes
):
    game, last = await solved(player, bank[0], frozen_clock, show_mistakes=False, mistakes=mistakes)
    assert last["mistakes"] is last["result"]["mistakes"] is None
    # The same for one mistake as for seven: the count cannot be worked out.
    assert last["xp"]["amount"] == (29 if mistakes == 0 else 24)
    assert (await game.get())["xp"] == last["xp"]
    assert "mistake" not in str((await history(player))["items"])
    assert "mistake" not in str(await my_stats(player))


# --- At once, and only once ------------------------------------------------


async def test_two_games_ending_at_the_same_moment(player, bank, frozen_clock):
    games = [await start(player, puzzle) for puzzle in bank[:3]]
    for game in games:
        for cell in game.empties[:-1]:
            await game.ok("set", cell, game.right(cell))
    answers = await asyncio.gather(
        *(g.ok("set", g.empties[-1], g.right(g.empties[-1])) for g in games)
    )
    total = 29 + 29 + 52
    assert sum(a["xp"]["amount"] for a in answers) == total
    awards = sorted(await rows(XpAward), key=lambda a: a.total_after)
    running = 0
    for row in awards:
        running += row.amount
        assert row.total_after == running
    assert [row.total for row in await rows(PlayerXp)] == [total]


async def test_resends_of_the_last_move_at_once_award_once(player, bank):
    game = await start(player, bank[0])
    for cell in game.empties[:-1]:
        await game.ok("set", cell, game.right(cell))
    cell = game.empties[-1]
    answers = await asyncio.gather(
        *(game.ok("set", cell, game.right(cell), move_id="the-last-move") for _ in range(8))
    )
    assert all(a["xp"] == answers[0]["xp"] for a in answers)
    assert len(await rows(XpAward)) == 1


async def test_one_source_is_awarded_once_per_player(player, bank):
    async with SessionLocal() as db, db.begin():
        users = [User(display_name="x"), User(display_name="y")]
        db.add_all(users)
    source = uuid.uuid4()

    async def give(user):
        async with SessionLocal() as db, db.begin():
            return await service.award(
                db,
                user_id=user.id,
                source_kind="not-a-game",
                source_id=source,
                reason="placing",
                parts=[rules.Part("solved", 10)],
                earned_at=datetime.now(UTC),
            )

    done = await asyncio.gather(*(give(user) for user in users for _ in range(5)))
    assert sum(done) == 2
    assert sorted(row.total for row in await rows(PlayerXp)) == [10, 10]
    # Such an award is no finished game, so starts no streak.
    async with SessionLocal() as db:
        assert await stats._days(db, users[0].id) == []


async def test_totals_can_be_recomputed_from_the_record(player, bank, frozen_clock):
    await solved(player, bank[0], frozen_clock)
    await solved(player, bank[2], frozen_clock)
    before = (await rows(PlayerXp))[0].total
    async with SessionLocal() as db, db.begin():
        await db.execute(update(PlayerXp).values(total=999_999))
    await backfill.recompute()
    assert (await rows(PlayerXp))[0].total == before == 29 + 52


async def test_the_backfill_awards_old_games_as_if_live(player, bank, frozen_clock):
    for puzzle, seconds in ((bank[0], 60), (bank[0], 60), (bank[2], 60)):
        await solved(player, puzzle, frozen_clock, seconds)
    await start(player, bank[1])
    await solved(player, bank[1], frozen_clock)

    def record(awards):
        return sorted((a.source_id, a.amount, a.total_after, a.earned_at) for a in awards)

    live = record(await rows(XpAward))
    async with SessionLocal() as db, db.begin():
        await db.execute(delete(XpAward))
        await db.execute(delete(PlayerXp))
    assert await backfill.backfill() == 4
    assert record(await rows(XpAward)) == live
    assert await backfill.backfill() == 0
    assert record(await rows(XpAward)) == live
    assert [row.total for row in await rows(PlayerXp)] == [sum(a[1] for a in live)]


async def test_the_backfill_command_runs_by_itself(player, bank, frozen_clock):
    # In its own process, where only what the command imports is loaded.
    await solved(player, bank[0], frozen_clock)
    async with SessionLocal() as db, db.begin():
        await db.execute(delete(XpAward))
        await db.execute(delete(PlayerXp))
    command = [sys.executable, "-m", "app.xp.backfill", "--recompute"]
    done = await asyncio.to_thread(
        subprocess.run, command, cwd=API_DIR, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    assert "1 games awarded" in done.stdout
    assert [row.total for row in await rows(PlayerXp)] == [29]


# --- Guests, accounts, deletion --------------------------------------------


async def test_signing_up_keeps_the_xp_and_deleting_removes_it(player, bank, frozen_clock):
    await solved(player, bank[0], frozen_clock)
    before = await my_stats(player)
    assert (await player.post("/api/auth/sign-up", json=account())).status_code == 201
    assert await my_stats(player) == before
    assert len((await history(player))["items"]) == 1
    response = await player.post("/api/auth/delete", json={"password": account()["password"]})
    assert response.status_code == 200, response.text
    assert await rows(XpAward) == await rows(PlayerXp) == []


# --- Streaks ---------------------------------------------------------------


async def test_streaks_follow_utc_days(player, bank, frozen_clock):
    async def on(day, hour, puzzle=bank[0]):
        frozen_clock.time = datetime(2027, 1, day, hour, tzinfo=UTC)
        await solved(player, puzzle, frozen_clock, 1)

    async def streak(day, hour=12):
        frozen_clock.time = datetime(2027, 1, day, hour, tzinfo=UTC)
        me = await my_stats(player)
        return me["current_streak"], me["longest_streak"]

    await on(1, 23)
    assert await streak(1, 23) == (1, 1)
    await on(2, 0)  # an hour later, the next day
    await on(2, 20)  # twice a day counts once
    assert await streak(2) == (2, 2)
    await on(3, 1)
    assert await streak(4, 23) == (3, 3)  # nothing yet today: still standing
    assert await streak(5, 0) == (0, 3)
    await on(6, 9)
    assert await streak(6) == (1, 3)


# --- Statistics and history ------------------------------------------------


async def test_statistics(player, bank, frozen_clock):
    await solved(player, bank[0], frozen_clock, 90)
    await solved(player, bank[0], frozen_clock, 30)
    await solved(player, bank[2], frozen_clock, 100)
    unfinished = await start(player, bank[1])
    frozen_clock.advance(seconds=10)
    await unfinished.get()

    me = await my_stats(player)
    assert (me["xp"], me["level"], me["level_xp"], me["level_xp_needed"]) == (82, 2, 32, 75)
    assert [d["difficulty"] for d in me["difficulties"]] == ["easy", "medium", "hard", "expert"]
    assert me["difficulties"][0] == {
        "difficulty": "easy",
        "finished": 2,
        "levels_completed": 1,
        "best_time_ms": 30_000,
        "average_time_ms": 60_000,
    }
    assert me["difficulties"][3] == {
        "difficulty": "expert",
        "finished": 0,
        "levels_completed": 0,
        "best_time_ms": None,
        "average_time_ms": None,
    }
    assert (me["games_finished"], me["games_failed"], me["games_abandoned"]) == (3, 0, 0)
    assert me["play_time_ms"] == 230_000


async def test_history_is_paged_newest_first(player, bank, frozen_clock):
    ids = []
    for puzzle in (bank[0], bank[2]):
        game, _ = await solved(player, puzzle, frozen_clock)
        ids.append(game.state["game_id"])
    frozen_clock.advance(seconds=1)
    old = await start(player, bank[1])
    frozen_clock.advance(seconds=5)
    active = await start(player, bank[1])  # abandons the old one; itself not ended
    ids.append(old.state["game_id"])

    page = await history(player, page_size=2)
    assert (page["total"], page["page"], page["page_size"]) == (3, 1, 2)
    second = await history(player, page=2, page_size=2)
    items = page["items"] + second["items"]
    assert [i["game_id"] for i in items] == ids[::-1]
    assert active.state["game_id"] not in str(items)
    assert [(i["difficulty"], i["number"], i["status"], i["xp"]) for i in items] == [
        ("easy", 2, "abandoned", None),
        ("medium", 1, "finished", 52),
        ("easy", 1, "finished", 29),
    ]
    assert items[0]["elapsed_ms"] == 5000
    assert (await history(player, page=10**30))["items"] == []
    assert (await player.get("/api/me/games?page_size=101")).status_code == 422


async def test_only_your_own_numbers_are_told(player, bank, make_client, frozen_clock):
    game, _ = await solved(player, bank[0], frozen_clock)
    stranger = make_client()
    for url in ("/api/me/stats", "/api/me/games"):
        assert (await stranger.get(url)).status_code == 401
    await stranger.post("/api/auth/guest")
    theirs = await my_stats(stranger)
    assert (theirs["xp"], theirs["games_finished"], theirs["longest_streak"]) == (0, 0, 0)
    assert (await history(stranger))["total"] == 0
    assert (await stranger.get(game.url)).status_code == 404
    # The same level is new to them: no repeat.
    _, first = await solved(stranger, bank[0], frozen_clock)
    assert first["xp"]["amount"] == 29


# --- Rankings --------------------------------------------------------------


async def test_rankings_use_their_indexes(database):
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    this_week = rules.week_of(now)
    async with SessionLocal() as db, db.begin():
        users = [
            User(display_name="x", username=f"user{i}", email=f"user{i}@x.test", password_hash="x")
            for i in range(3)
        ]
        users.append(User(display_name="guest"))
        db.add_all(users)
        await db.flush()
        for user, amount, days_ago in (
            (0, 30, 0),
            (1, 20, 0),
            (0, 5, 0),
            (2, 500, 30),
            (3, 900, 0),
        ):
            await service.award(
                db,
                user_id=users[user].id,
                source_kind="solo",
                source_id=uuid.uuid4(),
                reason="solved",
                parts=[rules.Part("solved", amount)],
                earned_at=now - timedelta(days=days_ago),
            )
    week = leaderboard.top(this_week, 10)
    async with SessionLocal() as db:
        a, b, c, _guest = (u.id for u in users)
        top = await db.execute(leaderboard.top(None, 2))
        assert [tuple(r) for r in top] == [(c, 500), (a, 35)]
        assert [tuple(r) for r in await db.execute(week)] == [(a, 35), (b, 20)]
        assert await db.scalar(leaderboard.players_above(None, 35)) == 1
        assert await db.scalar(leaderboard.players_above(this_week, 20)) == 1
        assert await db.scalar(leaderboard.xp_of(this_week, a)) == 35
        # Too few rows for the planner to prefer an index by itself.
        await db.execute(text("SET LOCAL enable_seqscan = off"))
        await db.execute(text("SET LOCAL enable_bitmapscan = off"))
        await db.execute(text("SET LOCAL enable_sort = off"))
        for query, index in (
            (leaderboard.top(None, 2), "ix_player_xp_total"),
            (week, "ix_weekly_xp_ranking"),
        ):
            sql = query.compile(db.bind, compile_kwargs={"literal_binds": True})
            plan = "\n".join(await db.scalars(text(f"EXPLAIN {sql}")))
            assert index in plan, plan
        assert await db.scalar(select(func.count()).select_from(SoloGameRow)) == 0
