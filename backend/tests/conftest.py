import os

os.environ["POSTGRES_DB"] = "stash_test"
os.environ["GITHUB_TOKEN"] = ""

import asyncpg
import httpx
import pytest
from sqlalchemy import text

from stash import scope
from stash.auth import add_user
from stash.config import get_settings
from stash.db import Session, create_tables, engine
from stash.models import User


async def new_user(name: str):
    async with Session() as s:
        key = await add_user(s, name)
        return await s.scalar(text("select id from users where name = :n"), {"n": name}), key


@pytest.fixture(scope="session")
async def test_database():
    url = get_settings().database_url
    conn = await asyncpg.connect(user=url.username, password=url.password, host=url.host, database="stash")
    if not await conn.fetchval("select 1 from pg_database where datname = 'stash_test'"):
        await conn.execute("create database stash_test")
    await conn.close()
    await create_tables()
    yield
    await engine.dispose()


@pytest.fixture
async def db(test_database):
    async with engine.begin() as conn:
        await conn.execute(text(f"truncate {User.__tablename__} cascade"))


@pytest.fixture
async def owner(db):
    user_id, _ = await new_user("owner")
    with scope.as_user(user_id):
        yield user_id


@pytest.fixture
async def browser(db):
    from stash.api import app

    def open_browser():
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    return open_browser
