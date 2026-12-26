from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.game import clock
from tests.game.puzzles import rows


@pytest_asyncio.fixture(loop_scope="session")
async def empty_bank(database):
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE puzzles CASCADE"))


@pytest_asyncio.fixture(loop_scope="session")
async def bank(empty_bank):
    """The fixed puzzles: easy 1, easy 2, medium 1 and a room puzzle."""
    puzzles = rows()
    async with SessionLocal() as db, db.begin():
        db.add_all(puzzles)
    return puzzles


class Clock:
    def __init__(self) -> None:
        self.time = datetime(2026, 12, 26, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.time

    def advance(self, **kwargs: float) -> None:
        self.time += timedelta(**kwargs)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    """Time stands still unless a test moves it."""
    fake = Clock()
    monkeypatch.setattr(clock, "now", fake)
    return fake
