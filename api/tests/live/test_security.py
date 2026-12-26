"""Who may connect, for how long, and what a hostile or broken client can do."""

import asyncio

from app.live import hub, socket
from app.live.service import live
from tests.live.games import open_room, start


async def test_bad_origin_and_no_session(pair):
    a, _ = pair
    room = await a.create()
    for origin in (None, "https://evil.example", "null"):
        refused = a.open(room["game_id"], origin=origin)
        assert await refused.closed() == 1008
        assert not refused.accepted and refused.log == []
    for cookie in (None, "not-a-session"):
        refused = a.open(room["game_id"], cookie=cookie)
        assert (await refused.expect("error"))["code"] == "unauthorized"
        assert await refused.closed() == 4401


async def test_signing_out_closes_the_connection(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await live.check_sessions()
    await game.sa.nothing()
    assert (await game.a.client.post("/api/auth/sign-out")).status_code == 200
    await live.check_sessions()
    assert await game.sa.closed() == 4401
    assert (await game.sb.expect("player_left"))["player_id"] == "p1"


async def test_an_ended_session_cannot_move_before_the_check(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    assert (await game.a.client.post("/api/auth/sign-out")).status_code == 200
    game.move(game.sa, game.empty[0])
    assert await game.sa.closed() == 4401
    assert [m["type"] for m in game.sa.log].count("move_accepted") == 0
    await game.sb.expect("player_left")
    await game.sb.nothing()


async def test_malformed_messages_are_answered_then_closed(pair):
    game = await open_room(*pair)
    bad = [
        "secret-value",
        "[1]",
        '{"type": "secret-value"}',
        '{"type": "ready", "ready": "secret-value"}',
        '{"type": "ready", "ready": true, "secret-value": 1}',
    ]
    for text in bad:
        game.sa.send_text(text)
        error = await game.sa.expect("error")
        assert error["code"] == "validation_error" and "secret" not in error["message"]
    game.sa.send_bytes(b"secret-value")
    await game.sa.expect("error")
    game.sa.send("join", last_seq=None)
    await game.sa.expect("error")
    # Still usable.
    await game.sa.nothing()
    for _ in range(socket.MAX_INVALID):
        game.sa.send_text("{")
    assert await game.sa.closed() == 4400
    await game.sb.expect("player_left")


async def test_messages_before_join(pair):
    a, _ = pair
    room = await a.create()
    early = a.open(room["game_id"])
    early.send("ping", ping_id=1)
    assert (await early.expect("error"))["code"] == "not_joined"
    early.send("join", last_seq=None)
    await early.expect("joined")


async def test_join_must_come_in_time(pair, monkeypatch):
    a, _ = pair
    room = await a.create()
    monkeypatch.setattr(socket, "JOIN_TIMEOUT", 0.05)
    silent = a.open(room["game_id"])
    assert await silent.closed() == 4408


async def test_unknown_games(pair):
    a, _ = pair
    for game_id in ("nope", "22222222-2222-2222-2222-222222222222"):
        refused = await a.join(game_id)
        assert (await refused.expect("error"))["code"] == "not_found"
        assert await refused.closed() == 4404


async def test_a_long_message_closes(pair):
    game = await open_room(*pair)
    game.sa.send_text(" " * (socket.MAX_MESSAGE_CHARS + 1))
    assert await game.sa.closed() == 1009


async def test_too_many_messages(pair, monkeypatch):
    game = await open_room(*pair)
    monkeypatch.setattr(socket, "PER_SECOND", 0.0)
    # The bucket holds BURST, one of which the join took.
    for number in range(socket.BURST - 1):
        game.sa.send("ping", ping_id=number)
        await game.sa.expect("pong")
    game.sa.send("ping", ping_id=1)
    assert (await game.sa.expect("error"))["code"] == "rate_limited"
    game.sa.send("move", move_id="move-limited", action={"kind": "clear", "cell": 0})
    assert (await game.sa.expect("move_rejected"))["reason"] == "rate_limited"
    for number in range(socket.MAX_OVER_RATE):
        game.sa.send("ping", ping_id=number)
    assert await game.sa.closed() == 4429


async def test_connections_per_user(pair):
    a, _ = pair
    room = await a.create()
    opened = [a.open(room["game_id"]) for _ in range(socket.MAX_CONNECTIONS_PER_USER)]
    for connection in opened:
        connection.send("ping", ping_id=0)
        await connection.expect("error")
    extra = a.open(room["game_id"])
    assert (await extra.expect("error"))["code"] == "rate_limited"
    assert await extra.closed() == 4429


async def test_a_slow_receiver_is_dropped_and_holds_nobody_up(pair, frozen_clock, monkeypatch):
    monkeypatch.setattr(hub, "QUEUE_SIZE", 5)
    game = await start(*pair, frozen_clock, "coop")
    game.sb.reading.clear()
    cell = game.empty[0]
    for number in range(12):
        game.move(game.sa, cell, number % 9 + 1)
        assert (await game.sa.receive())["type"] in ("move_accepted", "player_left")
    await asyncio.wait_for(asyncio.shield(game.sb.task), 5)
    assert game.sb.close_code == 4008
    assert len(game.sb.log) < 8
    await game.sa.flush()
    assert live.hub.seat(next(iter(live.hub.all())).game_id, 2) is None
