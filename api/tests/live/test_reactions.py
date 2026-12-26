"""Quick reactions: who gets them, what is refused, and how many."""

from app.identity import ratelimit as limits
from tests.live.games import open_room, start


def react(socket, reaction: str, cell: int | None = None) -> None:
    socket.send("react", reaction=reaction, cell=cell)


async def test_the_other_gets_it_and_the_sender_nothing(pair, frozen_clock):
    game = await open_room(*pair)
    react(game.sa, "good_luck")
    assert await game.sb.expect("reaction") == {
        "type": "reaction",
        "player_id": "p1",
        "reaction": "good_luck",
        "cell": None,
    }
    await game.sa.nothing()


async def test_before_during_and_after_a_game(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    react(game.sb, "hurry_up")
    assert (await game.sa.expect("reaction"))["reaction"] == "hurry_up"
    game.sa.send("give_up")
    for socket in (game.sa, game.sb):
        while (await socket.receive())["type"] != "finished":
            pass
    react(game.sa, "well_played")
    assert (await game.sb.expect("reaction"))["reaction"] == "well_played"


async def test_alone_in_a_room_it_goes_nowhere(pair):
    a, _ = pair
    room = await a.create()
    socket = await a.join(room["game_id"])
    await socket.expect("joined")
    await socket.expect("state")
    react(socket, "wow")
    await socket.nothing()


async def test_only_the_fixed_ones(pair):
    game = await open_room(*pair)
    bad = [
        {"reaction": "you lose", "cell": None},
        {"reaction": "wow", "cell": None, "text": "hi"},
        {"reaction": "wow", "cell": 4},
        {"reaction": "look_here", "cell": None},
        {"reaction": "look_here", "cell": 81},
        {"reaction": "wow"},
    ]
    for fields in bad:
        game.sa.send("react", **fields)
        assert (await game.sa.expect("error"))["code"] == "validation_error"
    await game.sb.nothing()


async def test_look_here_is_for_coop(pair, frozen_clock):
    game = await start(*pair, frozen_clock, "coop")
    react(game.sa, "look_here", game.empty[0])
    assert (await game.sb.expect("reaction"))["cell"] == game.empty[0]


async def test_no_cell_passes_in_a_race(pair, frozen_clock):
    game = await start(*pair, frozen_clock)
    react(game.sa, "look_here", game.empty[0])
    assert (await game.sa.expect("error"))["code"] == "forbidden"
    await game.sb.nothing()


async def test_too_many_are_held_back(pair):
    game = await open_room(*pair)
    for _ in range(limits.REACTIONS_PER_USER.count):
        react(game.sa, "laugh")
        await game.sb.expect("reaction")
    react(game.sa, "laugh")
    refused = await game.sa.expect("reaction_refused")
    assert 0 < refused["retry_after_ms"] <= 10_000
    await game.sb.nothing()
    # The limit is the player's, not the connection's; the other has their own.
    again = await game.a.join(game.id)
    await again.expect("joined")
    await again.expect("state")
    react(again, "heart")
    await again.expect("reaction_refused")
    react(game.sb, "thanks")
    await again.expect("reaction")


async def test_not_before_join(pair):
    a, _ = pair
    room = await a.create()
    early = a.open(room["game_id"])
    react(early, "wow")
    assert (await early.expect("error"))["code"] == "not_joined"
