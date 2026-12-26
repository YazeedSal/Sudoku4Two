from app.live.service import live
from tests.live.games import count_down, start


async def finish(game):
    game.sa.send("give_up")
    await game.sa.expect("finished")
    await game.sb.expect("finished")


async def test_rematch(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    game.sa.send("rematch")
    assert (await game.sa.expect("error"))["code"] == "game_not_active"
    await finish(game)
    game.sa.send("rematch")
    assert (await game.sb.expect("rematch_requested"))["player_id"] == "p1"
    game.sa.send("rematch")
    await game.sa.nothing()
    await game.sb.nothing()

    # An open request survives a reconnect.
    await game.sb.drop()
    await game.sa.expect("player_left")
    game.sb = await game.b.join(game.id)
    await game.sb.expect("joined")
    await game.sb.expect("state")
    await game.sb.expect("rematch_requested")
    await game.sa.expect("player_reconnected")

    game.sb.send("rematch")
    ready = await game.sa.expect("rematch_ready")
    assert await game.sb.expect("rematch_ready") == ready
    assert ready["game_id"] != game.id and ready["join_code"] != game.code
    game.sb.send("rematch")
    assert await game.sb.expect("rematch_ready") == ready

    first_puzzle = game.puzzle
    again = {"game_id": ready["game_id"], "join_code": ready["join_code"]}
    old_a, old_b = game.sa, game.sb
    sa = await game.a.join(again["game_id"])
    joined = await sa.expect("joined")
    assert joined["mode"] == "race" and joined["difficulty"] == "easy" and joined["you"] == "p1"
    assert len(joined["players"]) == 2
    await sa.expect("state")
    sb = await game.b.join(again["game_id"])
    await sb.expect("joined")
    await sb.expect("state")
    await sa.expect("player_joined")
    game.sa, game.sb = sa, sb
    await count_down(game)
    frozen_clock.advance(seconds=4)
    await live.sweep()
    # A different puzzle.
    assert (await sa.expect("state"))["board"]["puzzle"] != first_puzzle
    await old_a.nothing()
    await old_b.nothing()


async def test_no_rematch_with_someone_who_left(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    await finish(game)
    game.sb.send("leave")
    await game.sa.expect("player_quit")
    game.sa.send("rematch")
    assert (await game.sa.expect("error"))["code"] == "game_not_active"
