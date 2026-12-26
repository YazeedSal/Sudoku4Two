"""Steps that many live tests share."""

from app.live.service import live
from tests.live.conftest import SOLUTIONS


class Game:
    def __init__(self, room: dict, a, b, sa, sb) -> None:
        self.id = room["game_id"]
        self.code = room["join_code"]
        self.a, self.b = a, b
        self.sa, self.sb = sa, sb
        self.puzzle = ""
        self._moves = 0

    @property
    def solution(self) -> str:
        return SOLUTIONS[self.puzzle]

    @property
    def empty(self) -> list[int]:
        return [i for i, digit in enumerate(self.puzzle) if digit == "0"]

    def right(self, cell: int) -> int:
        return int(self.solution[cell])

    def wrong(self, cell: int) -> int:
        return self.right(cell) % 9 + 1

    def move(self, socket, cell: int, digit: int | None = None, kind: str = "set") -> str:
        self._moves += 1
        move_id = f"move-{self._moves:06d}"
        action = {"kind": kind, "cell": cell}
        if kind != "clear":
            action["digit"] = self.right(cell) if digit is None else digit
        socket.send("move", move_id=move_id, action=action)
        return move_id


async def open_room(a, b, mode: str = "race", difficulty: str = "easy") -> Game:
    """Both connected and joined, not ready."""
    room = await a.create(mode, difficulty)
    sa = await a.join(room["game_id"])
    await sa.expect("joined")
    await sa.expect("state")
    sb = await b.join(room["game_id"])
    await sb.expect("joined")
    await sb.expect("state")
    await sa.expect("player_joined")
    return Game(room, a, b, sa, sb)


async def count_down(game: Game) -> None:
    game.sa.send("ready", ready=True)
    await game.sb.expect("player_ready")
    game.sb.send("ready", ready=True)
    await game.sa.expect("player_ready")
    await game.sa.expect("countdown")
    await game.sb.expect("countdown")


async def start(a, b, clock, mode: str = "race") -> Game:
    game = await open_room(a, b, mode)
    await count_down(game)
    clock.advance(seconds=4)
    await live.sweep()
    state = await game.sa.expect("state")
    await game.sb.expect("state")
    game.puzzle = state["board"]["puzzle"]
    return game


async def fill(game: Game, socket, cells: list[int]) -> None:
    """Enters the right digits, reading the mover's answers."""
    for cell in cells:
        move_id = game.move(socket, cell)
        while (await socket.receive()).get("move_id") != move_id:
            pass
