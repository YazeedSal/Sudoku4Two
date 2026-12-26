from app.live.service import live
from tests.live.games import fill, start


async def test_both_see_every_move_and_who_made_it(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    first, second, *_ = game.empty
    game.move(game.sa, first)
    mine = await game.sa.expect("move_accepted")
    assert await game.sb.expect("move_accepted") == mine
    assert mine["player_id"] == "p1" and mine["seq"] == 1
    # A wrong digit: marked and counted for the team, and no freeze.
    game.move(game.sb, second, game.wrong(second))
    wrong = await game.sa.expect("move_accepted")
    assert wrong["mistakes"] == 1 and wrong["locked_until"] is None
    assert wrong["changes"][0]["wrong"]
    await game.sb.expect("move_accepted")
    game.move(game.sb, second, game.wrong(second) % 9 + 1)
    assert (await game.sb.expect("move_accepted"))["mistakes"] in (1, 2)
    await game.sa.expect("move_accepted")

    await game.sa.drop()
    await game.sb.expect("player_left")
    game.sa = await game.a.join(game.id, last_seq=1)
    await game.sa.expect("joined")
    state = await game.sa.expect("state")
    assert state["seq"] == 3 and state["opponents"] == []
    assert state["entered_by"][first] == "p1" and state["entered_by"][second] == "p2"
    assert sum(author is not None for author in state["entered_by"]) == 2
    await game.sb.expect("player_reconnected")

    game.move(game.sa, second, kind="clear")
    await game.sa.expect("move_accepted")
    await game.sa.drop()
    game.sa = await game.a.join(game.id)
    await game.sa.expect("joined")
    assert (await game.sa.expect("state"))["entered_by"][second] is None


async def test_cursor(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    game.sa.send("cursor", cell=40)
    assert await game.sb.expect("partner_cursor") == {
        "type": "partner_cursor",
        "player_id": "p1",
        "cell": 40,
    }
    game.sa.send("cursor", cell=None)
    assert (await game.sb.expect("partner_cursor"))["cell"] is None
    await game.sa.nothing()


async def test_simultaneous_edits_of_one_cell_converge(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    cell = game.empty[0]
    for round in range(10):
        game.move(game.sa, cell, round % 9 + 1)
        game.move(game.sb, cell, (round + 3) % 9 + 1)
    seen = {game.sa: [], game.sb: []}
    for socket, messages in seen.items():
        while len(messages) < 20:
            messages.append(await socket.expect("move_accepted"))
    assert seen[game.sa] == seen[game.sb]
    assert [m["seq"] for m in seen[game.sa]] == list(range(1, 21))
    last = [c for m in seen[game.sa] for c in m["changes"] if c["cell"] == cell][-1]
    for socket, person in ((game.sa, game.a), (game.sb, game.b)):
        await socket.drop()
        fresh = await person.join(game.id)
        await fresh.expect("joined")
        state = await fresh.expect("state")
        assert state["board"]["grid"][cell] == str(last["digit"])


async def test_solving_together(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    half = len(game.empty) // 2
    await fill(game, game.sa, game.empty[:half])
    await game.sb.flush()
    frozen_clock.advance(seconds=90)
    await fill(game, game.sb, game.empty[half:])
    finished = await game.sb.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["solved", "solved"]
    assert [r["duration_ms"] for r in finished["results"]] == [90_000, 90_000]
    assert (await game.sa.flush())[-1] == finished


async def test_the_partner_of_a_leaver_goes_on_alone(pair, frozen_clock, player):
    game = await start(*pair, frozen_clock, "coop")
    game.sb.send("leave")
    assert (await game.sa.expect("player_quit"))["player_id"] == "p2"
    assert await game.sb.closed() == 1000
    # The seat is not free for someone else.
    third = await (await player()).join(game.id)
    assert (await third.expect("error"))["code"] == "room_full"
    await fill(game, game.sa, game.empty)
    finished = await game.sa.expect("finished")
    assert [r["outcome"] for r in finished["results"]] == ["solved", "gave_up"]


async def test_a_leaver_may_come_back_and_two_leavers_end_it(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    game.sb.send("give_up")
    await game.sa.expect("player_quit")
    await game.sb.closed()
    game.sb = await game.b.join(game.id)
    await game.sb.expect("joined")
    await game.sb.expect("state")
    await game.sa.expect("player_reconnected")
    game.sb.send("leave")
    await game.sa.expect("player_quit")
    game.sa.send("leave")
    finished = await game.sa.expect("finished")
    assert finished["status"] == "abandoned"
    assert [r["outcome"] for r in finished["results"]] == ["gave_up", "gave_up"]


async def test_coop_waits_a_day(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    await game.sa.drop()
    frozen_clock.advance(hours=5)
    await live.sweep()
    await game.sb.drop()
    frozen_clock.advance(hours=23, minutes=59)
    await live.sweep()
    game.sa = await game.a.join(game.id)
    await game.sa.expect("joined")
    assert (await game.sa.expect("state"))["status"] == "active"
    await game.sa.drop()
    frozen_clock.advance(hours=24)
    await live.sweep()
    game.sa = await game.a.join(game.id)
    await game.sa.expect("joined")
    state = await game.sa.expect("state")
    assert state["status"] == "abandoned"
    assert [r["outcome"] for r in state["results"]] == ["abandoned", "abandoned"]
