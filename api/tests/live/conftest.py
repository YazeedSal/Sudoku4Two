import pytest
import pytest_asyncio
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.game import clock
from app.live.matchmaker import matchmaker
from app.live.service import live
from app.puzzles.models import ROOM_POOL, Puzzle
from tests.game.conftest import Clock
from tests.game.puzzles import FIXED
from tests.live.sockets import Socket

SOLUTIONS = dict(FIXED)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    """Time stands still unless a test moves it."""
    fake = Clock()
    monkeypatch.setattr(clock, "now", fake)
    return fake


@pytest_asyncio.fixture(loop_scope="session")
async def empty_bank(database):
    async with engine.begin() as connection:
        # Also empties the live games, which point at puzzles.
        await connection.execute(text("TRUNCATE puzzles CASCADE"))
    live.reset()
    matchmaker.reset()


@pytest_asyncio.fixture(loop_scope="session")
async def bank(empty_bank):
    """Two easy room puzzles and one medium."""
    async with SessionLocal() as db, db.begin():
        for index, difficulty in enumerate(("easy", "easy", "medium")):
            clues, solution = FIXED[index]
            db.add(
                Puzzle(
                    clues=clues, solution=solution, difficulty=difficulty, score=40, pool=ROOM_POOL
                )
            )


class Player:
    """A guest with a session, and the sockets they open."""

    def __init__(self, client, user_id: str, name: str, sockets: list[Socket]) -> None:
        self.client = client
        self.user_id = user_id
        self.name = name
        self.sockets = sockets
        self.ip = "203.0.113.1"

    @property
    def cookie(self) -> str | None:
        return self.client.cookies.get("__Host-session")

    def open(self, game_id: str, **changes) -> Socket:
        options = {"cookie": self.cookie, "origin": "https://test", "ip": self.ip, **changes}
        socket = Socket(game_id, **options)
        self.sockets.append(socket)
        return socket

    async def join(self, game_id: str, last_seq: int | None = None) -> Socket:
        """Connected, with `joined` and `state` still to be read."""
        socket = self.open(game_id)
        socket.send("join", last_seq=last_seq)
        return socket

    async def create(self, mode: str = "race", difficulty: str = "easy") -> dict:
        response = await self.client.post(
            "/api/rooms", json={"mode": mode, "difficulty": difficulty}
        )
        assert response.status_code == 201, response.text
        return response.json()


@pytest_asyncio.fixture(loop_scope="session")
async def player(make_client, bank):
    sockets: list[Socket] = []

    async def make() -> Player:
        client = make_client()
        response = await client.post("/api/auth/guest")
        assert response.status_code == 201, response.text
        me = response.json()
        return Player(client, me["user_id"], me["display_name"], sockets)

    yield make
    for socket in sockets:
        await socket.kill()
    live.reset()
    matchmaker.reset()


@pytest_asyncio.fixture(loop_scope="session")
async def pair(player):
    return await player(), await player()
