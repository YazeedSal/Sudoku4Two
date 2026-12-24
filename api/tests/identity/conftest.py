import pytest
from sqlalchemy import text

from app.db import engine
from app.identity.mail import get_mailer
from app.main import app


class Outbox:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    async def send_password_reset(self, to, link):
        self.sent.append((to, link))

    @property
    def token(self) -> str:
        """The token of the latest link."""
        return self.sent[-1][1].split("#token=")[1]


@pytest.fixture
def outbox():
    box = Outbox()
    app.dependency_overrides[get_mailer] = lambda: box
    yield box
    del app.dependency_overrides[get_mailer]


@pytest.fixture
def sql():
    """Runs SQL directly, to look at or change what the server stored."""

    async def run(statement: str, **values):
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), values)
            return result.all() if result.returns_rows else None

    return run
