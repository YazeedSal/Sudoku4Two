"""Tournament puzzles and race and co-op rooms must not meet."""

from datetime import timedelta

from app.config import settings
from app.db import SessionLocal
from app.live import rooms
from app.tournaments import service


async def drawn(difficulty: str, times: int = 60) -> set[str]:
    async with SessionLocal() as db:
        return {str(await rooms.choose_puzzle(db, difficulty, [])) for _ in range(times)}


async def reserved(sql, kind: str) -> set[str]:
    rows = await sql(
        "SELECT puzzle_id::text FROM tournament_puzzles JOIN tournaments t "
        "ON t.id = tournament_id WHERE kind = :kind",
        kind=kind,
    )
    return {r[0] for r in rows}


async def test_rooms_never_get_a_puzzle_of_a_tournament_to_come(make_player, frozen_clock, sql):
    host = await make_player()
    tournament = await host.create()
    taken = await reserved(sql, "private")
    assert taken and not taken & await drawn("easy")
    frozen_clock.advance(minutes=75, microseconds=-1)  # still running
    assert not taken & await drawn("easy")
    frozen_clock.advance(microseconds=1)
    assert taken & await drawn("easy")
    assert tournament


async def test_cancelling_gives_them_back(make_player, sql):
    host = await make_player()
    tournament = await host.create()
    await host.post(f"/{tournament['tournament_id']}/cancel")
    assert await reserved(sql, "private") & await drawn("easy")


async def test_a_quarter_always_stays_for_rooms(make_player, sql):
    host = await make_player()
    for _ in range(3):
        await host.create()
    # Private ones share once they hold three fifths.
    assert len(await reserved(sql, "private")) == 36
    assert len(await drawn("easy", 250)) == 24
    response = await host.client.post("/api/rooms", json={"mode": "race", "difficulty": "easy"})
    assert response.status_code == 201


async def test_private_ones_never_get_the_public_puzzles(make_player, sql, monkeypatch):
    monkeypatch.setattr(settings, "tournament_daily_time", "18:00")
    host = await make_player()
    await service.ensure_public(SessionLocal)
    await host.create(difficulty="mix")
    await host.create(difficulty="easy", length_minutes=20)
    assert not await reserved(sql, "public") & await reserved(sql, "private")
    for difficulty in ("easy", "medium", "hard", "expert"):
        # A quarter is still free for the rooms.
        assert len(await drawn(difficulty, 120)) >= 15


async def test_public_ones_use_the_longest_unused_first(bank, sql, frozen_clock, monkeypatch):
    monkeypatch.setattr(settings, "tournament_daily_time", "18:00")
    await service.ensure_public(SessionLocal)
    first = await reserved(sql, "public")
    frozen_clock.time += timedelta(days=3)
    await service.ensure_public(SessionLocal)
    easy = await sql(
        "SELECT public_date::text, puzzle_id::text FROM tournament_puzzles "
        "JOIN tournaments t ON t.id = tournament_id "
        "JOIN puzzles p ON p.id = puzzle_id WHERE p.difficulty = 'easy' ORDER BY 1"
    )
    by_day: dict[str, set[str]] = {}
    for day, puzzle in easy:
        by_day.setdefault(day, set()).add(puzzle)
    # 60 easy puzzles, 6 a day: none twice within these days.
    days = [by_day[d] for d in sorted(by_day)]
    assert len(set().union(*days)) == 6 * len(days) and first
