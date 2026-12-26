import uuid

import pytest_asyncio
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.live.service import live
from app.puzzles.models import ROOM_POOL, Puzzle
from tests.game.puzzles import FIXED
from tests.identity.conftest import sql  # noqa: F401
from tests.identity.helpers import PASSWORD
from tests.live.conftest import SOLUTIONS, Player, frozen_clock  # noqa: F401  (autouse)

SOCIAL = "/api/social"


def relabelled(count: int) -> list[tuple[str, str]]:
    """Different puzzles made from the fixed ones by renaming digits."""
    made = []
    for number in range(count):
        clues, solution = FIXED[number % len(FIXED)]
        shift = 1 + number // len(FIXED)
        table = str.maketrans("123456789", "".join(str((d + shift) % 9 + 1) for d in range(9)))
        made.append((clues.translate(table), solution.translate(table)))
    return made


@pytest_asyncio.fixture(loop_scope="session")
async def bank(database):
    """Twelve easy room puzzles."""
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE puzzles CASCADE"))
    live.reset()
    async with SessionLocal() as db, db.begin():
        for clues, solution in relabelled(12):
            SOLUTIONS[clues] = solution
            db.add(
                Puzzle(
                    id=uuid.uuid4(),
                    clues=clues,
                    solution=solution,
                    difficulty="easy",
                    score=40,
                    pool=ROOM_POOL,
                )
            )


class Member(Player):
    """A signed-up player."""

    username: str
    public_id: str | None = None

    async def post(self, path: str, body: dict | None = None):
        return await self.client.post(SOCIAL + path, json=body)

    async def get(self, path: str = "", **params) -> dict:
        response = await self.client.get(SOCIAL + path, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    async def ok(self, path: str, body: dict | None = None) -> dict:
        response = await self.post(path, body)
        assert response.status_code == 200, response.text
        return response.json()

    async def request(self, other: "Member") -> dict:
        result = await self.ok("/requests", {"username": other.username})
        other.public_id = result["player"]["public_id"]
        return result

    async def befriend(self, other: "Member") -> None:
        await self.request(other)
        assert (await other.request(self))["state"] == "friends"

    async def friends(self) -> list[str]:
        return [f["player"]["username"] for f in (await self.get())["friends"]]

    async def incoming(self) -> list[str]:
        return [f["player"]["username"] for f in (await self.get())["incoming"]]

    async def outgoing(self) -> list[str]:
        return [f["player"]["username"] for f in (await self.get())["outgoing"]]

    async def status_of(self, other: "Member") -> dict:
        found = [
            f["status"]
            for f in (await self.get())["friends"]
            if f["player"]["username"] == other.username
        ]
        assert found, "not a friend"
        return found[0]


@pytest_asyncio.fixture(loop_scope="session")
async def member(make_client, bank):
    sockets = []
    made = 0

    async def make(username: str | None = None) -> Member:
        nonlocal made
        made += 1
        username = username or f"player{made}"
        client = make_client(ip=f"198.51.100.{made}")
        response = await client.post(
            "/api/auth/sign-up",
            json={"username": username, "email": f"{username}@example.com", "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        me = response.json()
        player = Member(client, me["user_id"], me["display_name"], sockets)
        player.ip = f"198.51.100.{made}"
        player.username = username
        return player

    yield make
    for socket in sockets:
        await socket.kill()
    live.reset()


@pytest_asyncio.fixture(loop_scope="session")
async def trio(member):
    return await member("ada"), await member("bob"), await member("cyd")


@pytest_asyncio.fixture(loop_scope="session")
async def friends(trio):
    """Ada and Bob are friends; Cyd is a stranger."""
    ada, bob, cyd = trio
    await ada.befriend(bob)
    return ada, bob, cyd
