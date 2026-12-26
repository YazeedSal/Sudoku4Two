"""Playing whole races and co-op games."""

from app.identity import ratelimit
from tests.live.games import Game, start


async def until(socket, kind: str) -> dict:
    while (message := await socket.receive())["type"] != kind:
        pass
    return message


async def enter(game: Game, socket, cells: list[int]) -> None:
    for cell in cells:
        move_id = game.move(socket, cell)
        while (await socket.receive()).get("move_id") != move_id:
            pass


async def finished(game: Game) -> tuple[dict, dict]:
    """Both players' `finished` messages."""
    return await until(game.sa, "finished"), await until(game.sb, "finished")


async def race(a, b, clock, winner: int = 0, loser: int = 0) -> tuple[dict, dict]:
    """A wins by completing the grid, after B entered this share (in percent) of it."""
    ratelimit.rate_limiter.reset()
    game = await start(a, b, clock)
    empties = game.empty
    await enter(game, game.sb, empties[: len(empties) * loser // 100])
    await enter(game, game.sa, empties)
    return await over(game)


async def over(game: Game) -> tuple[dict, dict]:
    """The `finished` messages, then both go: a player may only be connected a few times."""
    messages = await finished(game)
    await game.sa.drop()
    await game.sb.drop()
    return messages


async def coop(a, b, clock, first: int) -> tuple[dict, dict]:
    """A enters `first` of the empty cells, B the rest."""
    ratelimit.rate_limiter.reset()
    game = await start(a, b, clock, "coop")
    await enter(game, game.sa, game.empty[:first])
    await enter(game, game.sb, game.empty[first:])
    return await over(game)


def parts(message: dict) -> dict[str, int]:
    return {p["kind"]: p["xp"] for p in message["xp"]["parts"]} if message["xp"] else {}
