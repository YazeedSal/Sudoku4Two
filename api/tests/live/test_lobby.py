"""Before the start: ready, countdown, leaving, and rooms nobody is in."""

from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.live.models import LiveGame
from app.live.service import live
from tests.live.games import count_down, open_room


async def count_games() -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(LiveGame))


async def waiting_again(game, cause_socket, other_socket) -> None:
    assert (await other_socket.expect("player_ready"))["ready"] is False
    await other_socket.expect("countdown_cancelled")
    await cause_socket.expect("countdown_cancelled")


async def test_unready_cancels_the_countdown(pair, frozen_clock):
    game = await open_room(*pair)
    await count_down(game)
    game.sa.send("ready", ready=False)
    await waiting_again(game, game.sa, game.sb)
    frozen_clock.advance(seconds=10)
    await live.sweep()
    await game.sa.nothing()
    await game.sb.nothing()
    # The other one stayed ready.
    game.sa.send("ready", ready=True)
    await game.sb.expect("player_ready")
    await game.sa.expect("countdown")
    await game.sb.expect("countdown")


async def test_losing_a_player_cancels_the_countdown(pair, frozen_clock):
    game = await open_room(*pair)
    await count_down(game)
    await game.sb.drop()
    await game.sa.expect("player_left")
    assert (await game.sa.expect("player_ready"))["ready"] is False
    await game.sa.expect("countdown_cancelled")
    frozen_clock.advance(seconds=10)
    await live.sweep()
    await game.sa.nothing()
    sb = await game.b.join(game.id)
    await sb.expect("joined")
    state = await sb.expect("state")
    assert state["status"] == "waiting" and state["board"] is None and state["starts_at"] is None


async def test_reconnecting_during_the_countdown_by_a_second_tab_keeps_it(pair):
    game = await open_room(*pair)
    await count_down(game)
    second = await game.b.join(game.id)
    await second.expect("joined")
    state = await second.expect("state")
    assert state["status"] == "countdown" and state["starts_at"] == "2026-12-26T12:00:04Z"
    assert state["board"] is None
    assert await game.sb.closed() == 4409
    await game.sa.nothing()


async def test_a_move_at_the_start_counts_even_before_the_sweeper(pair, frozen_clock):
    game = await open_room(*pair)
    await count_down(game)
    frozen_clock.advance(seconds=3.9)
    game.sa.send("move", move_id="early-move", action={"kind": "clear", "cell": 0})
    assert (await game.sa.expect("move_rejected"))["reason"] == "game_not_active"
    frozen_clock.advance(seconds=0.1)
    game.sa.send("move", move_id="first-move", action={"kind": "clear", "cell": 0})
    # The start comes first, then the answer (this puzzle may have a given there).
    assert (await game.sa.expect("state"))["status"] == "active"
    await game.sa.receive()
    await game.sb.expect("state")


async def test_leaving_before_the_start_frees_the_seat(pair, player):
    a, b = pair
    game = await open_room(a, b)
    await count_down(game)
    game.sb.send("leave")
    assert (await game.sa.expect("player_ready"))["ready"] is False
    await game.sa.expect("countdown_cancelled")
    assert (await game.sa.expect("player_quit"))["player_id"] == "p2"
    assert await game.sb.closed() == 1000

    third = await (await player()).join(game.id)
    joined = await third.expect("joined")
    assert joined["you"] == "p2" and len(joined["players"]) == 2
    await third.expect("state")
    await game.sa.expect("player_joined")


async def test_a_room_both_left_is_gone(pair):
    game = await open_room(*pair)
    game.sb.send("leave")
    await game.sa.expect("player_quit")
    game.sa.send("leave")
    assert await game.sa.closed() == 1000
    assert await count_games() == 0
    assert (await game.a.client.get(f"/api/rooms/{game.code}")).status_code == 404


async def test_an_empty_waiting_room_is_removed_after_an_hour(pair, frozen_clock):
    a, b = pair
    unjoined = await a.create()
    game = await open_room(a, b)
    await game.sb.drop()
    await game.sa.expect("player_left")
    frozen_clock.advance(minutes=59)
    await live.sweep()
    assert await count_games() == 2
    frozen_clock.advance(minutes=1)
    await live.sweep()
    # The one with somebody in it stays.
    assert await count_games() == 1
    assert (await a.client.get(f"/api/rooms/{unjoined['join_code']}")).status_code == 404
    await game.sa.drop()
    frozen_clock.advance(hours=1)
    await live.sweep()
    assert await count_games() == 0


async def test_somebody_who_drops_is_no_longer_ready(pair):
    game = await open_room(*pair)
    game.sb.send("ready", ready=True)
    await game.sa.expect("player_ready")
    await game.sb.drop()
    await game.sa.expect("player_left")
    assert (await game.sa.expect("player_ready"))["ready"] is False
    game.sa.send("ready", ready=True)
    await game.sa.nothing()


async def test_an_empty_bank_at_the_start_is_a_clear_error(pair):
    game = await open_room(*pair)
    async with SessionLocal() as db, db.begin():
        await db.execute(text("DELETE FROM puzzles"))
    game.sa.send("ready", ready=True)
    await game.sb.expect("player_ready")
    game.sb.send("ready", ready=True)
    await game.sa.expect("player_ready")
    for socket in (game.sa, game.sb):
        assert (await socket.expect("error"))["code"] == "service_unavailable"
