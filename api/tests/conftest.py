import os
import subprocess
import sys
from pathlib import Path

# Must be set before app modules are imported: tests never use the development database,
# and do not depend on what a local .env says.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://sudoku@localhost:5433/sudoku4two_test"
)
os.environ.update(
    APP_ENV="production",
    PUBLIC_URL="https://test",
    ALLOWED_ORIGINS="https://test",
    COOKIE_SECURE="true",
    SESSION_DAYS="30",
    GUEST_SESSION_DAYS="180",
    RESET_TOKEN_MINUTES="30",
    VAPID_PRIVATE_KEY="",
    RESEND_API_KEY="",
    MAIL_FROM="",
    VAPID_SUBJECT="",
    # Cheap hashing, for tests only.
    ARGON2_TIME_COST="1",
    ARGON2_MEMORY_KIB="8",
    ARGON2_PARALLELISM="1",
)

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import make_url, text

from app.db import engine
from app.identity.ratelimit import rate_limiter
from app.main import app

API_DIR = Path(__file__).parents[1]


def alembic(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=API_DIR, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@pytest.fixture(scope="session")
def schema():
    """Brings the test database up to date. Nothing here runs for tests without a database."""
    name = make_url(os.environ["DATABASE_URL"]).database
    if not name or not name.endswith("_test"):
        pytest.exit(f"Refusing to run tests against {name!r}: the name must end in _test", 1)
    alembic("upgrade", "head")


@pytest_asyncio.fixture(loop_scope="session")
async def database(schema):
    """An empty database for one test."""
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE users CASCADE"))
    rate_limiter.reset()


@pytest_asyncio.fixture(loop_scope="session")
async def make_client(database):
    """Makes independent visitors, each with their own cookies."""
    clients = []

    def make(ip: str = "203.0.113.1", origin: str | None = "https://test", **transport):
        client = AsyncClient(
            transport=ASGITransport(app=app, client=(ip, 1234), **transport),
            base_url="https://test",
            headers={"origin": origin} if origin else {},
        )
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def client(make_client):
    return make_client()
