"""Server restarts and deleted accounts."""

from app.live.service import live
from tests.live.games import count_down, fill, open_room, start


async def restart(game, clock, seconds: float = 0):
    """The process dies, stays down, and starts again."""
    for socket in (game.sa, game.sb):
        await socket.kill()
    live.reset()
    clock.advance(seconds=seconds)
    await live.recover()


async def rejoin(game, person):
    socket = await person.join(game.id)
    await socket.expect("joined")
    return socket, await socket.expect("state")


async def test_a_race_survives_a_restart(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    first, second, *rest = game.empty
    await fill(game, game.sa, [first])
    game.move(game.sb, second, game.wrong(second))
    until = None
    while until is None:
        message = await game.sb.receive()
        until = message.get("locked_until")
    await restart(game, frozen_clock, seconds=5)

    game.sa, state = await rejoin(game, game.a)
    assert state["status"] == "active" and state["board"]["grid"][first] != "0"
    game.sb, state = await rejoin(game, game.b)
    assert state["locked_until"] == until and state["mistakes"] == 1
    await game.sa.expect("player_reconnected")
    await fill(game, game.sa, [second, *rest])
    finished = await game.sa.expect("finished")
    assert finished["results"][0]["duration_ms"] == 5_000


async def test_the_time_limit_survives_a_restart_with_a_grace(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await game.sb.drop()
    await game.sa.expect("player_left")
    # Down for longer than the limit: that alone does not decide the race.
    await restart(game, frozen_clock, seconds=600)
    game.sa, state = await rejoin(game, game.a)
    assert state["status"] == "active"
    frozen_clock.advance(seconds=29)
    await live.sweep()
    await game.sa.nothing()
    frozen_clock.advance(seconds=1)
    await live.sweep()
    finished = await game.sa.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["won", "abandoned"]


async def test_a_countdown_survives_a_restart(pair, frozen_clock):
    game = await open_room(*pair)
    await count_down(game)
    await restart(game, frozen_clock, seconds=1)
    game.sa, state = await rejoin(game, game.a)
    assert state["status"] == "countdown"
    frozen_clock.advance(seconds=3)
    await live.sweep()
    assert (await game.sa.expect("state"))["status"] == "active"


async def test_a_shutdown_does_not_cancel_the_countdown(pair, frozen_clock):
    game = await open_room(*pair)
    await count_down(game)
    await game.sa.drop(1012)
    await game.sb.drop(1012)
    frozen_clock.advance(seconds=4)
    await live.sweep()
    game.sa, state = await rejoin(game, game.a)
    assert state["status"] == "active"


async def test_after_a_restart_a_finished_game_shows_nobody_stale(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    game.sa.send("give_up")
    await game.sa.expect("finished")
    await restart(game, frozen_clock)
    game.sa, state = await rejoin(game, game.a)
    assert [p["connected"] for p in state["players"]] == [True, False]
    # Nothing from before the join reaches the connection.
    assert [m["type"] for m in game.sa.log] == ["joined", "state"]


async def test_cleanups_survive_a_restart(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    await restart(game, frozen_clock)
    frozen_clock.advance(hours=24)
    await live.sweep()
    game.sa, state = await rejoin(game, game.a)
    assert state["status"] == "abandoned"


async def delete(person):
    response = await person.client.post("/api/auth/delete", json={"password": None})
    assert response.status_code == 200, response.text


async def test_deleting_an_account_during_a_race(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await delete(game.b)
    await live.sweep()
    await game.sa.expect("player_quit")
    finished = await game.sa.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["won", "abandoned"]
    assert await game.sb.closed() == 4401
    # The other keeps the game and the result, without the name.
    await game.sa.drop()
    game.sa, state = await rejoin(game, game.a)
    assert state["results"] == finished["results"]
    assert [p["display_name"] for p in state["players"]] == [game.a.name, "Deleted player"]
    game.sa.send("rematch")
    assert (await game.sa.expect("error"))["code"] == "game_not_active"


async def test_deleting_an_account_during_coop(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    await fill(game, game.sb, game.empty[:1])
    await game.sa.flush()
    await delete(game.b)
    await live.sweep()
    await game.sa.expect("player_quit")
    await fill(game, game.sa, game.empty[1:])
    finished = await game.sa.expect("finished")
    assert finished["results"][0]["outcome"] == "solved"


async def test_deleting_the_creator_of_a_waiting_room(pair):
    game = await open_room(*pair)
    await delete(game.a)
    await live.sweep()
    assert (await game.sb.expect("player_quit"))["player_id"] == "p1"
    assert await game.sa.closed() == 4401
    await game.sb.nothing()


async def test_both_deleting_leaves_nothing_broken(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await delete(game.a)
    await delete(game.b)
    await live.sweep()
    await live.sweep()
    assert await live.due_games() == []
