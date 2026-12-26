import asyncio
from datetime import UTC, datetime

import pytest

from app.config import Settings, settings
from app.db import SessionLocal
from app.tournaments import service
from tests.tournaments.conftest import add_puzzles


@pytest.fixture(autouse=True)
def daily(monkeypatch):
    monkeypatch.setattr(settings, "tournament_daily_time", "18:00")


async def public_rows(sql):
    return await sql(
        "SELECT public_date::text, starts_at, ends_at FROM tournaments ORDER BY starts_at"
    )


async def test_one_a_day_however_often_the_server_starts(bank, frozen_clock, sql):
    made = await asyncio.gather(*(service.ensure_public(SessionLocal) for _ in range(2)))
    assert sum(made) == 3
    rows = await public_rows(sql)
    assert [r[0] for r in rows] == ["2026-12-26", "2026-12-27", "2026-12-28"]
    assert rows[0][1:] == (
        datetime(2026, 12, 26, 18, tzinfo=UTC),
        datetime(2026, 12, 26, 19, tzinfo=UTC),
    )
    assert await service.ensure_public(SessionLocal) == 0
    frozen_clock.advance(days=1)
    assert await service.ensure_public(SessionLocal) == 1
    assert len(await public_rows(sql)) == 4


async def test_a_missed_day_is_not_made_up(bank, frozen_clock, sql):
    frozen_clock.advance(hours=6)  # 18:00 exactly: it would have to have started
    assert await service.ensure_public(SessionLocal) == 2
    assert (await public_rows(sql))[0][0] == "2026-12-27"


async def test_the_time_can_be_set_and_switched_off(bank, sql, monkeypatch):
    monkeypatch.setattr(settings, "tournament_daily_time", "")
    assert await service.ensure_public(SessionLocal) == 0
    monkeypatch.setattr(settings, "tournament_daily_time", "09:30")
    assert await service.ensure_public(SessionLocal) == 2
    assert (await public_rows(sql))[0][1] == datetime(2026, 12, 27, 9, 30, tzinfo=UTC)
    with pytest.raises(ValueError):
        Settings(tournament_daily_time="half past nine")


async def test_no_puzzles_no_tournament(empty_bank, frozen_clock, sql):
    assert await service.ensure_public(SessionLocal) == 0
    await add_puzzles(60)
    assert await service.ensure_public(SessionLocal) == 3


async def test_guests_watch_but_accounts_play(public, make_player):
    _, tournament = await public(1)
    guest = await make_player(account=False)
    path = f"/{tournament['tournament_id']}"
    assert (await guest.get(path))["join_code"] is None
    assert (await guest.standings(tournament))["you"] is None
    refused = await guest.join(tournament, status=403, code="AAAAAA")
    assert refused["error"]["code"] == "forbidden"
    await guest.post(path + "/start", status=403)
    await guest.post(path + "/cancel", status=403)
    await guest.get(path + "/play", status=404)
    refused = await guest.move(tournament, 1, 0, 1, status=403)
    assert refused["error"]["code"] == "forbidden"
