"""Races, and above all what each player is told."""

import json

from sqlalchemy import select

from app.db import SessionLocal
from app.live import hooks, rooms
from app.live.models import LiveMove
from app.live.service import live
from tests.live.conftest import SOLUTIONS
from tests.live.games import count_down, fill, open_room, start

PROGRESS_KEYS = {"type", "player_id", "filled_cells", "mistakes"}


async def test_a_whole_race_leaks_nothing(pair, frozen_clock):
    a, b = pair
    game = await open_room(a, b)
    await count_down(game)
    for socket in (game.sa, game.sb):
        assert all(m.get("board") is None for m in socket.log)
        assert not any(puzzle in json.dumps(socket.log) for puzzle in SOLUTIONS)
    frozen_clock.advance(seconds=4)
    await live.sweep()
    start_a = await game.sa.expect("state")
    await game.sb.expect("state")
    game.puzzle = start_a["board"]["puzzle"]
    assert start_a["elapsed_ms"] == 0

    first, second, *rest = game.empty
    # Notes: nothing for the opponent, and no cursor exists in a race.
    game.move(game.sa, first, 3, "toggle_note")
    await game.sa.expect("move_accepted")
    await game.sb.nothing()
    game.sa.send("cursor", cell=first)
    assert (await game.sa.expect("error"))["code"] == "forbidden"
    await game.sb.nothing()
    # A digit: two counts.
    game.move(game.sa, first)
    await game.sa.expect("move_accepted")
    assert await game.sb.flush() == [
        {"type": "opponent_progress", "player_id": "p1", "filled_cells": 1, "mistakes": 0}
    ]
    # The same digit again, or a move that leaves the counts alone: silence.
    game.move(game.sa, first)
    assert (await game.sa.expect("move_accepted"))["changes"] == []
    await game.sb.nothing()
    # A wrong digit counts; after the penalty, replacing it by another changes no count but one.
    game.move(game.sa, second, game.wrong(second))
    accepted = await game.sa.expect("move_accepted")
    assert accepted["changes"][0]["wrong"] and accepted["mistakes"] == 1
    assert await game.sb.flush() == [
        {"type": "opponent_progress", "player_id": "p1", "filled_cells": 2, "mistakes": 1}
    ]
    frozen_clock.advance(seconds=10)
    game.move(game.sa, second)
    await game.sa.expect("move_accepted")
    await game.sb.nothing()

    # The other player plays too, reconnects, and A finishes.
    game.move(game.sb, rest[0])
    await game.sb.expect("move_accepted")
    await game.sa.expect("opponent_progress")
    await game.sb.drop()
    await game.sa.expect("player_left")
    sb = await b.join(game.id, last_seq=1)
    await sb.expect("joined")
    state = await sb.expect("state")
    assert state["board"]["grid"][first] == "0" and state["board"]["grid"][second] == "0"
    assert state["entered_by"] is None
    await game.sa.expect("player_reconnected")

    await fill(game, game.sa, rest)
    finished = await game.sa.receive()
    assert finished["type"] == "finished" and finished["status"] == "finished"
    assert {r["player_id"]: r["outcome"] for r in finished["results"]} == {
        "p1": "won",
        "p2": "lost",
    }
    assert [r["duration_ms"] for r in finished["results"]] == [10_000, None]

    for socket, me, other in ((game.sa, "p1", "p2"), (game.sb, "p2", "p1"), (sb, "p2", "p1")):
        if socket is not game.sb:
            await socket.flush()
        for message in socket.log:
            text = json.dumps(message)
            assert "solution" not in text
            assert not any(solution in text for solution in SOLUTIONS.values())
            assert message["type"] not in ("partner_cursor", "player_quit")
            if message["type"] == "move_accepted":
                assert message["player_id"] == me
            if message["type"] == "opponent_progress":
                assert set(message) == PROGRESS_KEYS and message["player_id"] == other
            if message["type"] == "state":
                assert message["entered_by"] is None
                for opponent in message["opponents"]:
                    assert set(opponent) == PROGRESS_KEYS - {"type"}
    # B never got a changed cell of A's, only B's own move.
    changed = [
        change["cell"]
        for message in game.sb.log + sb.log
        if message["type"] == "move_accepted"
        for change in message["changes"]
    ]
    assert first not in changed and second not in changed


async def test_a_wrong_digit_freezes_only_its_player(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    first, second, third, *_ = game.empty
    game.move(game.sa, first)
    ok = await game.sa.expect("move_accepted")
    assert ok["locked_until"] is None
    await game.sb.expect("opponent_progress")

    wrong_id = game.move(game.sa, second, game.wrong(second))
    wrong = await game.sa.expect("move_accepted")
    until = wrong["locked_until"]
    assert until == "2026-12-26T12:00:14Z"
    await game.sb.expect("opponent_progress")

    for kind, digit in (("set", game.right(third)), ("toggle_note", 1), ("clear", None)):
        game.move(game.sa, third, digit, kind)
        assert (await game.sa.expect("move_rejected"))["reason"] == "penalty"
    # A resend of an accepted move is answered during the freeze, with its seq.
    game.sa.send(
        "move",
        move_id=wrong_id,
        action={"kind": "set", "cell": second, "digit": game.wrong(second)},
    )
    again = await game.sa.expect("move_accepted")
    assert again == wrong
    game.sa.send("move", move_id=wrong_id, action={"kind": "clear", "cell": second})
    assert (await game.sa.expect("move_rejected"))["reason"] == "move_id_reused"
    await game.sb.nothing()

    # The opponent is not frozen.
    game.move(game.sb, first)
    assert (await game.sb.expect("move_accepted"))["locked_until"] is None
    await game.sa.expect("opponent_progress")

    # Reconnecting does not lift it.
    await game.sa.drop()
    await game.sb.expect("player_left")
    game.sa = await game.a.join(game.id, last_seq=2)
    await game.sa.expect("joined")
    state = await game.sa.expect("state")
    assert state["locked_until"] == until and state["seq"] == 2 and state["mistakes"] == 1
    assert state["board"]["wrong_cells"] == [second]
    await game.sb.expect("player_reconnected")

    frozen_clock.advance(seconds=9.999)
    game.move(game.sa, third)
    assert (await game.sa.expect("move_rejected"))["reason"] == "penalty"
    frozen_clock.advance(seconds=0.001)
    game.move(game.sa, third)
    assert (await game.sa.expect("move_accepted"))["seq"] == 3


async def test_mistakes_have_no_limit_in_a_race(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    for number, cell in enumerate(game.empty[:5], start=1):
        game.move(game.sa, cell, game.wrong(cell))
        assert (await game.sa.expect("move_accepted"))["mistakes"] == number
        frozen_clock.advance(seconds=10)


async def test_two_finishing_at_once_give_one_winner(pair, frozen_clock, monkeypatch):
    ended = []

    async def record(db, game, seats):
        ended.append([seat.outcome for seat in seats])

    monkeypatch.setattr(hooks, "live_game_over", record)
    game = await start(*pair, frozen_clock)
    *most, last = game.empty
    await fill(game, game.sa, most)
    await fill(game, game.sb, most)
    await game.sa.flush()
    await game.sb.flush()

    move_a = game.move(game.sa, last)
    move_b = game.move(game.sb, last)
    seen_a, seen_b = await game.sa.flush(), await game.sb.flush()
    seen_a += await game.sa.flush()
    finished_a = [m for m in seen_a if m["type"] == "finished"]
    finished_b = [m for m in seen_b if m["type"] == "finished"]
    assert len(finished_a) == 1 and finished_a == finished_b
    outcomes = [r["outcome"] for r in finished_a[0]["results"]]
    assert sorted(outcomes) == ["lost", "won"]
    answers = {m["move_id"]: m["type"] for m in seen_a + seen_b if "move_id" in m}
    assert sorted(answers[m] for m in (move_a, move_b)) == ["move_accepted", "move_rejected"]
    assert ended == [outcomes]

    # Over: no more moves, but the accepted one is still answered.
    winner, move_id = (game.sa, move_a) if outcomes[0] == "won" else (game.sb, move_b)
    winner.send(
        "move", move_id=move_id, action={"kind": "set", "cell": last, "digit": game.right(last)}
    )
    assert (await winner.expect("move_accepted"))["move_id"] == move_id
    game.move(winner, last, kind="clear")
    assert (await winner.expect("move_rejected"))["reason"] == "game_not_active"


async def test_give_up_and_leave_give_the_win_to_the_other(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    game.sa.send("give_up")
    for socket in (game.sa, game.sb):
        finished = await socket.expect("finished")
        assert [r["outcome"] for r in finished["results"]] == ["gave_up", "won"]
        assert [r["duration_ms"] for r in finished["results"]] == [None, None]

    game = await start(*pair, frozen_clock)
    game.sb.send("leave")
    assert (await game.sa.expect("player_quit"))["player_id"] == "p2"
    finished = await game.sa.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["won", "gave_up"]
    await game.sb.expect("finished")
    assert await game.sb.closed() == 1000
    await game.sa.nothing()


async def test_an_absent_player_loses_after_two_minutes(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await game.sb.drop()
    await game.sa.expect("player_left")
    frozen_clock.advance(seconds=119)
    await live.sweep()
    await game.sa.nothing()

    # Back in time, then away again: the two minutes start over.
    game.sb = await game.b.join(game.id)
    await game.sb.expect("joined")
    assert (await game.sb.expect("state"))["elapsed_ms"] == 119_000
    await game.sa.expect("player_reconnected")
    await game.sb.drop()
    await game.sa.expect("player_left")
    frozen_clock.advance(minutes=2)
    await live.sweep()
    finished = await game.sa.expect("finished")
    assert finished["status"] == "finished"
    assert [r["outcome"] for r in finished["results"]] == ["won", "abandoned"]


async def test_a_race_both_left_is_abandoned(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await game.sa.drop()
    frozen_clock.advance(seconds=60)
    await game.sb.drop()
    frozen_clock.advance(seconds=120)
    await live.sweep()
    back = await game.a.join(game.id)
    await back.expect("joined")
    state = await back.expect("state")
    assert state["status"] == "abandoned"
    assert [r["outcome"] for r in state["results"]] == ["abandoned", "abandoned"]


async def test_a_short_absence_does_not_cost_the_win(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await game.sa.drop()
    frozen_clock.advance(seconds=119)
    await game.sb.drop()
    frozen_clock.advance(seconds=5)
    await live.sweep()
    back = await game.b.join(game.id)
    await back.expect("joined")
    assert (await back.expect("state"))["status"] == "active"
    await live.sweep()
    finished = await back.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["abandoned", "won"]


async def test_only_the_latest_moves_are_remembered(pair, frozen_clock, monkeypatch):
    monkeypatch.setattr(rooms, "MOVES_KEPT", 3)
    monkeypatch.setattr(rooms, "PRUNE_EVERY", 5)
    game = await start(*pair, frozen_clock)
    kept = []
    for _ in range(6):
        game.move(game.sa, game.empty[0], 1, "toggle_note")
        await game.sa.expect("move_accepted")
        async with SessionLocal() as db:
            kept.append(sorted(await db.scalars(select(LiveMove.seq))))
    assert kept[3:] == [[1, 2, 3, 4], [3, 4, 5], [3, 4, 5, 6]]


async def test_a_reconnect_continues_and_resends_are_safe(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    first, second, *_ = game.empty
    move_id = game.move(game.sa, first)
    accepted = await game.sa.expect("move_accepted")
    await game.sa.drop()
    game.sa = await game.a.join(game.id, last_seq=0)
    await game.sa.expect("joined")
    state = await game.sa.expect("state")
    assert state["seq"] == 1 and state["board"]["grid"][first] == str(game.right(first))
    game.sa.send(
        "move", move_id=move_id, action={"kind": "set", "cell": first, "digit": game.right(first)}
    )
    assert await game.sa.expect("move_accepted") == accepted
    game.move(game.sa, second)
    assert (await game.sa.expect("move_accepted"))["seq"] == 2
