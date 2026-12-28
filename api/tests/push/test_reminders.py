"""Who hears that a tournament is about to start."""

import asyncio

from app.notifications import dispatch
from tests.tournaments.conftest import (  # noqa: F401  (fixtures)
    bank,
    empty_bank,
    frozen_clock,
    make_player,
    no_daily_tournaments,
)

# The clock of the tournament tests starts at 2026-12-26 12:00 UTC.
LATER = "2026-12-26T13:00:00Z"


async def with_device(make_player, browser, name: str):
    player = await make_player()
    device = browser(name)
    await device.subscribe(player.client)
    return player, device


async def bodies(device) -> list[str]:
    return [message["body"] for message in await device.received()]


async def test_ten_minutes_before_once_also_after_a_restart(make_player, browser, frozen_clock):
    host, at_host = await with_device(make_player, browser, "host")
    other, at_other = await with_device(make_player, browser, "other")
    stranger, at_stranger = await with_device(make_player, browser, "stranger")
    tournament = await host.create(starts_at=LATER)
    await other.join(tournament)
    frozen_clock.advance(minutes=49)
    await dispatch.tick()
    assert await bodies(at_other) == []
    frozen_clock.advance(minutes=1)
    await dispatch.tick()
    await dispatch.tick()
    (got,) = await at_other.received()
    assert got == {
        "title": "Tournament",
        "body": "Friday starts in 10 minutes.",
        "path": f"/tournaments/{tournament['tournament_id']}",
    }
    assert len(await at_host.received()) == 1 and await at_stranger.received() == []
    assert 600 <= int(at_other.requests()[0].headers["ttl"]) <= 660
    # A restart forgets what is in memory, not who was told.
    await dispatch.dispatcher.close()
    frozen_clock.advance(minutes=5)
    await dispatch.tick()
    assert len(await at_other.received()) == 1


async def test_a_reminder_missed_while_down_still_goes_out(make_player, browser, frozen_clock):
    host, device = await with_device(make_player, browser, "host")
    await host.create(starts_at=LATER)
    frozen_clock.advance(minutes=57)
    await dispatch.tick()
    assert await bodies(device) == ["Friday starts in 3 minutes."]


async def test_not_after_the_start(make_player, browser, frozen_clock):
    host, device = await with_device(make_player, browser, "host")
    await host.create(starts_at=LATER)
    frozen_clock.advance(minutes=60)
    await dispatch.tick()
    assert await bodies(device) == []


async def test_not_for_whoever_joined_late(make_player, browser, frozen_clock):
    host, at_host = await with_device(make_player, browser, "host")
    late, at_late = await with_device(make_player, browser, "late")
    tournament = await host.create(starts_at=LATER)
    frozen_clock.advance(minutes=52)
    await late.join(tournament)
    await dispatch.tick()
    assert len(await at_host.received()) == 1 and await at_late.received() == []


async def test_not_when_cancelled_or_switched_off(make_player, browser, frozen_clock):
    host, at_host = await with_device(make_player, browser, "host")
    other, at_other = await with_device(make_player, browser, "other")
    cancelled = await host.create(starts_at=LATER)
    await other.join(cancelled)
    await host.post(f"/{cancelled['tournament_id']}/cancel")
    await other.client.patch(
        "/api/notifications/settings", json={"invites": True, "tournaments": False}
    )
    kept = await host.create(starts_at=LATER)
    await other.join(kept)
    frozen_clock.advance(minutes=55)
    await dispatch.tick()
    assert len(await at_host.received()) == 1 and await at_other.received() == []


async def test_an_early_start_tells_the_others(make_player, browser, frozen_clock):
    host, at_host = await with_device(make_player, browser, "host")
    early, at_early = await with_device(make_player, browser, "early")
    late, at_late = await with_device(make_player, browser, "late")
    tournament = await host.create(starts_at=LATER)
    await early.join(tournament)
    frozen_clock.advance(minutes=20)
    await late.join(tournament)
    await host.post(f"/{tournament['tournament_id']}/start")
    assert await bodies(at_early) == ["Friday is starting now."]
    assert await bodies(at_late) == ["Friday is starting now."]
    await dispatch.tick()
    await host.post(f"/{tournament['tournament_id']}/start")
    assert len(await at_early.received()) == 1 and await at_host.received() == []


async def test_an_early_start_after_the_reminder_says_nothing_more(
    make_player, browser, frozen_clock
):
    host, _ = await with_device(make_player, browser, "host")
    other, device = await with_device(make_player, browser, "other")
    tournament = await host.create(starts_at=LATER)
    await other.join(tournament)
    frozen_clock.advance(minutes=52)
    await dispatch.tick()
    await host.post(f"/{tournament['tournament_id']}/start")
    assert len(await device.received()) == 1


async def test_nothing_is_recorded_without_keys(make_player, frozen_clock, sql):
    host = await make_player()
    await host.create(starts_at=LATER)
    frozen_clock.advance(minutes=55)
    await dispatch.tick()
    assert await sql("SELECT 1 FROM tournament_reminders") == []


async def test_waiting_ends_when_a_task_is_done_but_not_yet_removed():
    dispatcher = dispatch.Dispatcher()
    task = asyncio.create_task(asyncio.sleep(0))
    await task
    dispatcher._tasks.add(task)
    await dispatcher.drain()
    assert not dispatcher._tasks
