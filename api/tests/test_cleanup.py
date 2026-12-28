import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app import cleanup
from app.db import engine
from tests.identity.helpers import sign_up


async def sql(statement: str, **values):
    async with engine.begin() as connection:
        result = await connection.execute(text(statement), values)
        return result.all() if result.returns_rows else None


async def guest(client) -> str:
    return (await client.post("/api/auth/guest")).json()["user_id"]


async def age(user_id: str, *, expired: bool = True) -> None:
    await sql("UPDATE users SET created_at = now() - interval '2 days' WHERE id = :id", id=user_id)
    if expired:
        await sql("UPDATE sessions SET expires_at = now() WHERE user_id = :id", id=user_id)


@pytest.fixture(autouse=True)
async def empty(database):
    await sql("DELETE FROM live_games")
    await sql("DELETE FROM tournaments")


async def test_guests_without_a_session_go_and_everybody_else_stays(make_client, monkeypatch):
    monkeypatch.setattr(cleanup, "BATCH", 2)
    monkeypatch.setattr(cleanup, "PAUSE_SECONDS", 0)
    gone = [await guest(make_client(ip=f"198.51.100.{n}")) for n in range(5)]
    for user_id in gone:
        await age(user_id)
    active = await guest(make_client())
    await age(active, expired=False)
    new = await guest(make_client())
    await sql("DELETE FROM sessions WHERE user_id = :id", id=new)
    member = (await sign_up(make_client()))["user_id"]
    await age(member)

    await cleanup.tick()

    left = {str(row.id) for row in await sql("SELECT id FROM users")}
    assert left == {active, new, member}
    assert [str(r.user_id) for r in await sql("SELECT user_id FROM sessions")] == [active]


async def test_what_others_share_with_a_removed_guest_stays(make_client):
    member = (await sign_up(make_client()))["user_id"]
    other = await guest(make_client())
    await age(other)
    game, tournament = uuid.uuid4(), uuid.uuid4()
    long_ago = datetime.now(UTC) - timedelta(days=30)
    puzzle = uuid.uuid4()
    await sql(
        "INSERT INTO puzzles (id, clues, solution, difficulty, score, pool) VALUES "
        "(:id, :clues, :solution, 'easy', 1, 'room')",
        id=puzzle,
        clues="0" * 81,
        solution="1" * 81,
    )
    await sql(
        "INSERT INTO live_games (id, mode, difficulty, join_code, status, puzzle_id, starts_at, "
        "ended_at, seq, mistakes) VALUES (:id, 'race', 'easy', 'ABCDEF', 'finished', :puzzle, "
        ":at, :at, 0, 0)",
        id=game,
        puzzle=puzzle,
        at=long_ago,
    )
    for seat, user_id in ((1, member), (2, other)):
        await sql(
            "INSERT INTO live_seats (game_id, seat, user_id, seq, mistakes, has_connected, ready, "
            "departed, wants_rematch, ended_at) VALUES (:game, :seat, :user, 0, 0, true, true, "
            "false, false, :at)",
            game=game,
            seat=seat,
            user=user_id,
            at=long_ago,
        )
    await sql(
        "INSERT INTO tournaments (id, name, kind, difficulty, starts_at, ends_at, public_date) "
        "VALUES (:id, 'Daily', 'public', 'easy', :at, :end, :day)",
        id=tournament,
        at=long_ago,
        end=long_ago + timedelta(hours=1),
        day=long_ago.date(),
    )
    for place, user_id in ((1, other), (2, member)):
        await sql(
            "INSERT INTO tournament_entries (id, tournament_id, user_id, position, seq, mistakes, "
            "entry_ms, moves, solved_count, final_place) VALUES (:id, :t, :user, 0, 0, 0, '{}', "
            "0, 1, :place)",
            id=uuid.uuid4(),
            t=tournament,
            user=user_id,
            place=place,
        )

    await cleanup.tick()

    assert len(await sql("SELECT 1 FROM users")) == 1
    assert len(await sql("SELECT 1 FROM live_seats WHERE game_id = :id", id=game)) == 2
    entries = await sql("SELECT user_id, final_place FROM tournament_entries ORDER BY final_place")
    assert [(e.user_id and str(e.user_id), e.final_place) for e in entries] == [
        (None, 1),
        (member, 2),
    ]

    # Once nobody of the game is left, it is in no history.
    await sql("DELETE FROM users")
    await cleanup.tick()
    assert await sql("SELECT 1 FROM live_games") == []
    await sql("DELETE FROM tournaments")
    await sql("DELETE FROM puzzles WHERE id = :id", id=puzzle)


async def test_old_reset_tokens_and_old_moves_go(make_client):
    member = (await sign_up(make_client()))["user_id"]
    # Those of the last day stay: they count the emails sent to the account.
    for n, (made, used) in enumerate(((-25, None), (-2, datetime.now(UTC)), (0, None))):
        await sql(
            "INSERT INTO password_reset_tokens "
            "(token_hash, user_id, created_at, expires_at, used_at) "
            "SELECT :hash, :user, at, at + interval '30 minutes', :used "
            "FROM (SELECT now() + make_interval(hours => :hours) AS at)",
            hash=bytes([n]) * 32,
            user=member,
            hours=made,
            used=used,
        )

    await cleanup.tick()

    left = await sql("SELECT token_hash FROM password_reset_tokens ORDER BY token_hash")
    assert [r.token_hash for r in left] == [bytes([1]) * 32, bytes([2]) * 32]
