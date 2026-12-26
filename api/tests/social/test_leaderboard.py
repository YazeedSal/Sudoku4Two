"""The leaderboard: weeks, ties and one's own place."""

import uuid
from datetime import UTC, datetime, timedelta

from app.db import SessionLocal
from app.xp import rules, service
from tests.identity.helpers import error


async def earn(player, amount: int, at: datetime) -> None:
    async with SessionLocal() as db, db.begin():
        await service.award(
            db,
            user_id=uuid.UUID(str(player.user_id)),
            source_kind="solo",
            source_id=uuid.uuid4(),
            reason="solved",
            parts=[rules.Part("solved", amount)],
            earned_at=at,
        )


async def board(player, **params) -> dict:
    response = await player.client.get("/api/leaderboard", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def listed(answer) -> list[tuple[int, str, int]]:
    return [(i["rank"], i["player"]["username"], i["xp"]) for i in answer["items"]]


def test_a_week_starts_on_monday_at_midnight_utc():
    monday = datetime(2026, 12, 21, tzinfo=UTC)
    for moment in (monday, monday + timedelta(days=6, hours=23, minutes=59, seconds=59)):
        assert rules.week_of(moment) == monday.date()
    before = monday - timedelta(microseconds=1)
    assert rules.week_of(before) == (monday - timedelta(days=7)).date()


async def test_ties_share_a_rank_and_your_own_is_always_told(member, frozen_clock):
    players = [await member(f"p{n}xx") for n in range(5)]
    for player, amount in zip(players, (50, 80, 80, 20, 0), strict=True):
        if amount:
            await earn(player, amount, frozen_clock.time)
    answer = await board(players[3], period="all")
    assert [(rank, xp) for rank, _, xp in listed(answer)] == [(1, 80), (1, 80), (3, 50), (4, 20)]
    assert answer["you"] == {"rank": 4, "xp": 20, "listed": True}
    assert [i["is_you"] for i in answer["items"]] == [False, False, False, True]
    assert answer["week_starts_at"] is None
    # Outside the list.
    short = await board(players[3], period="all", limit=1)
    assert len(short["items"]) == 1 and short["you"]["rank"] == 4
    assert (await board(players[0], period="all", limit=1))["you"]["rank"] == 3
    assert (await board(players[4]))["you"] == {"rank": None, "xp": 0, "listed": False}
    assert error(await players[0].client.get("/api/leaderboard?limit=101"))[0] == 422


async def test_the_week(friends, frozen_clock):
    a, b, _ = friends
    frozen_clock.time = datetime(2026, 12, 27, 23, 59, 59, tzinfo=UTC)  # a Sunday
    await earn(a, 10, frozen_clock.time)
    await earn(b, 300, datetime(2026, 12, 20, 23, 59, 59, tzinfo=UTC))  # the week before
    await earn(b, 5, datetime(2026, 12, 21, tzinfo=UTC))
    week = await board(a)
    assert week["week_starts_at"] == "2026-12-21T00:00:00Z"
    assert listed(week) == [(1, "ada", 10), (2, "bob", 5)]
    assert listed(await board(a, period="all")) == [(1, "bob", 305), (2, "ada", 10)]
    frozen_clock.advance(seconds=1)
    assert listed(await board(a)) == [] and (await board(a))["you"]["rank"] is None
    await earn(a, 7, frozen_clock.time)
    assert listed(await board(a)) == [(1, "ada", 7)]


async def test_friends_only(friends, frozen_clock):
    a, b, c = friends
    for player, amount in ((a, 10), (b, 20), (c, 30)):
        await earn(player, amount, frozen_clock.time)
    for period in ("week", "all"):
        answer = await board(a, period=period, scope="friends")
        assert listed(answer) == [(1, "bob", 20), (2, "ada", 10)]
        assert answer["you"]["rank"] == 2
        assert listed(await board(c, period=period, scope="friends")) == [(1, "cyd", 30)]


async def test_guests_see_where_they_would_be_and_are_never_listed(
    member, make_client, frozen_clock
):
    a, b = await member("ada"), await member("bob")
    await earn(a, 100, frozen_clock.time)
    await earn(b, 10, frozen_clock.time)
    client = make_client()
    me = (await client.post("/api/auth/guest")).json()

    class Guest:
        user_id = me["user_id"]

    guest = Guest()
    guest.client = client
    await earn(guest, 50, frozen_clock.time)
    for period in ("week", "all"):
        answer = await board(guest, period=period)
        assert answer["you"] == {"rank": 2, "xp": 50, "listed": False}
        assert listed(answer) == [(1, "ada", 100), (2, "bob", 10)]
        assert listed(await board(b, period=period)) == listed(answer)
        response = await client.get("/api/leaderboard", params={"scope": "friends"})
        assert error(response) == (403, "forbidden")
    assert me["display_name"] not in str(await board(a))
    assert (await make_client().get("/api/leaderboard")).status_code == 401


async def test_nothing_private_on_the_leaderboard(friends, frozen_clock):
    a, b, _ = friends
    await earn(a, 10, frozen_clock.time)
    text = str(await board(b))
    assert "@" not in text and a.user_id not in text
    assert set((await board(b))["items"][0]["player"]) == {
        "public_id",
        "username",
        "display_name",
        "level",
    }
