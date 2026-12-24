import pytest
from sqlalchemy.exc import IntegrityError

from app.db import engine
from tests.conftest import alembic


async def test_migrations_go_up_and_down_and_match_the_models(database):
    await engine.dispose()
    alembic("downgrade", "base")
    alembic("upgrade", "head")
    assert "No new upgrade operations detected" in alembic("check")
    alembic("downgrade", "base")
    alembic("upgrade", "head")


@pytest.mark.parametrize(
    "values",
    [
        "('a', NULL, NULL), ('A', NULL, NULL)",
        "(NULL, 'a@b.c', NULL)",
    ],
)
async def test_an_account_is_all_or_nothing(database, sql, values):
    with pytest.raises(IntegrityError):
        await sql(
            "INSERT INTO users (id, display_name, username, email, password_hash) "
            "SELECT gen_random_uuid(), 'x', v.* "
            f"FROM (VALUES {values}) AS v(username, email, password_hash)"
        )


@pytest.mark.parametrize(
    ("username", "email"), [("ADA", "other@example.com"), ("bob", "ADA@example.com")]
)
async def test_the_database_refuses_duplicates_ignoring_case(database, sql, username, email):
    insert = (
        "INSERT INTO users (id, display_name, username, email, password_hash) "
        "VALUES (gen_random_uuid(), 'x', :username, :email, 'h')"
    )
    await sql(insert, username="ada", email="ada@example.com")
    with pytest.raises(IntegrityError):
        await sql(insert, username=username, email=email)
