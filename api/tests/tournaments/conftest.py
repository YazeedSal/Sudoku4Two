import itertools
import random
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal, engine
from app.game import clock
from app.puzzles.models import ROOM_POOL, Puzzle
from app.tournaments import service, standings, worker
from tests.game.conftest import Clock
from tests.game.puzzles import FIXED
from tests.identity.conftest import sql  # noqa: F401  (a fixture)
from tests.identity.helpers import sign_up

DIFFICULTIES = ("easy", "medium", "hard", "expert")


def relabelled(index: int) -> tuple[str, str]:
    """A different puzzle with one solution for every index: the digits of a fixed one renamed."""
    clues, solution = FIXED[index % len(FIXED)]
    digits = list("123456789")
    random.Random(index).shuffle(digits)
    table = str.maketrans("123456789", "".join(digits))
    return clues.translate(table), solution.translate(table)


SOLUTIONS = dict(relabelled(i) for i in range(240))


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    """Time stands still unless a test moves it."""
    fake = Clock()
    monkeypatch.setattr(clock, "now", fake)
    standings.reset()
    return fake


@pytest.fixture(autouse=True)
def no_daily_tournaments(monkeypatch):
    """Only the tests of the public ones ask for them."""
    monkeypatch.setattr(settings, "tournament_daily_time", "")


async def add_puzzles(per_difficulty: int) -> None:
    index = itertools.count()
    async with SessionLocal() as db, db.begin():
        for difficulty in DIFFICULTIES:
            for _ in range(per_difficulty):
                clues, solution = relabelled(next(index))
                db.add(
                    Puzzle(
                        clues=clues,
                        solution=solution,
                        difficulty=difficulty,
                        score=40,
                        pool=ROOM_POOL,
                    )
                )


@pytest_asyncio.fixture(loop_scope="session")
async def empty_bank(database):
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE puzzles, tournaments CASCADE"))


@pytest_asyncio.fixture(loop_scope="session")
async def bank(empty_bank):
    """Sixty room puzzles of each difficulty."""
    await add_puzzles(60)


async def tick() -> None:
    await worker.tick()


class Player:
    def __init__(self, client, me: dict, clock: Clock) -> None:
        self.client = client
        self.id = me["user_id"]
        self.name = me["display_name"]
        self.clock = clock
        self._moves = 0

    async def get(self, path: str, status: int = 200) -> dict:
        response = await self.client.get(f"/api/tournaments{path}")
        assert response.status_code == status, response.text
        return response.json()

    async def post(self, path: str, body: dict | None = None, status: int = 200) -> dict:
        response = await self.client.post(f"/api/tournaments{path}", json=body)
        assert response.status_code == status, response.text
        return response.json()

    async def create(self, **changes) -> dict:
        body = {
            "name": "Friday",
            "difficulty": "easy",
            "length_minutes": 60,
            "starts_at": None,
            **changes,
        }
        return await self.post("", body, status=201)

    async def join(self, tournament: dict, status: int = 200, code: str | None = None) -> dict:
        return await self.post(
            f"/{tournament['tournament_id']}/join",
            {"join_code": code or tournament["join_code"]},
            status,
        )

    async def play(self, tournament: dict) -> dict:
        return await self.get(f"/{tournament['tournament_id']}/play")

    async def standings(self, tournament: dict) -> dict:
        return await self.get(f"/{tournament['tournament_id']}/standings")

    async def move(
        self,
        tournament: dict,
        number: int,
        cell: int,
        digit: int | None = None,
        *,
        move_id: str | None = None,
        kind: str = "set",
        status: int = 200,
    ) -> dict:
        self._moves += 1
        action = {"kind": kind, "cell": cell}
        if kind != "clear":
            action["digit"] = digit
        body = {
            "move_id": move_id or f"move-{self._moves:06d}",
            "puzzle_number": number,
            "action": action,
        }
        return await self.post(f"/{tournament['tournament_id']}/moves", body, status)

    async def skip(self, tournament: dict, number: int, status: int = 200) -> dict:
        return await self.post(
            f"/{tournament['tournament_id']}/skip", {"puzzle_number": number}, status
        )

    async def solve(self, tournament: dict, seconds: float = 90, gaps=None) -> dict:
        """Solves the current puzzle by moves, taking this long. Returns the last answer."""
        play = await self.play(tournament)
        puzzle = play["puzzle"]
        board = puzzle["board"]
        solution = SOLUTIONS[board["puzzle"]]
        cells = [i for i in range(81) if board["grid"][i] != solution[i]]
        if gaps is None:
            # Uneven, as people are.
            uneven = random.Random(len(cells))
            weights = [uneven.expovariate(1) + 0.05 for _ in cells]
            gaps = [seconds * w / sum(weights) for w in weights]
        for cell, gap in zip(cells, gaps, strict=False):
            self.clock.time += timedelta(seconds=gap)
            answer = await self.move(tournament, puzzle["number"], cell, int(solution[cell]))
        return answer


@pytest_asyncio.fixture(loop_scope="session")
async def make_player(make_client, bank, frozen_clock):
    numbers = itertools.count(1)
    seen: list[str] = []

    async def look(response):
        await response.aread()
        seen.append(response.text)

    async def make(account: bool = True) -> Player:
        number = next(numbers)
        client = make_client(ip=f"203.0.113.{number}")
        client.event_hooks["response"].append(look)
        if account:
            me = await sign_up(client, username=f"player_{number}", email=f"p{number}@example.com")
        else:
            response = await client.post("/api/auth/guest")
            assert response.status_code == 201, response.text
            me = response.json()
        return Player(client, me, frozen_clock)

    yield make
    # No response of any test may carry a solution.
    assert not [s for s in SOLUTIONS.values() for body in seen if s in body]


@pytest_asyncio.fixture(loop_scope="session")
async def private(make_player, frozen_clock):
    """A running private tournament with its host and one guest."""
    host = await make_player()
    guest = await make_player(account=False)
    tournament = await host.create()
    await guest.join(tournament)
    frozen_clock.advance(minutes=15)
    return host, guest, tournament


@pytest_asyncio.fixture(loop_scope="session")
async def public(make_player, frozen_clock, monkeypatch):
    """make(n): today's public tournament, running, with n joined accounts."""

    async def make(count: int = 1):
        players = [await make_player() for _ in range(count)]
        monkeypatch.setattr(settings, "tournament_daily_time", "18:00")
        await service.ensure_public(SessionLocal)
        frozen_clock.advance(hours=6)
        listed = (await players[0].get(""))["items"]
        tournament = listed[0]
        for player in players:
            await player.join(tournament)
        return players, tournament

    return make
