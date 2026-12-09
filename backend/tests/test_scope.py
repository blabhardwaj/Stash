import asyncio
import contextvars

import pytest
from sqlalchemy import select, update

from stash import scope
from stash.db import Session
from stash.models import Item
from stash.scoping import WrongUser
from tests.conftest import new_user


async def add(url):
    async with Session() as s, s.begin():
        s.add(Item(url=url))


async def urls():
    async with Session() as s:
        return list(await s.scalars(select(Item.url)))


async def test_each_user_sees_only_their_own_rows(owner):
    other, _ = await new_user("other")
    await add("https://example.com/mine")
    with scope.as_user(other):
        await add("https://example.com/theirs")
        assert await urls() == ["https://example.com/theirs"]
    assert await urls() == ["https://example.com/mine"]


async def test_an_update_with_no_filter_stays_inside_the_user(owner):
    other, _ = await new_user("other")
    await add("https://example.com/mine")
    with scope.as_user(other):
        await add("https://example.com/theirs")
        async with Session() as s, s.begin():
            await s.execute(update(Item).values(title="changed"))
    async with Session() as s:
        assert (await s.scalars(select(Item.title))).one() is None


async def test_a_query_without_a_user_is_refused(db):
    with pytest.raises(scope.NoUser):
        await asyncio.create_task(urls(), context=contextvars.Context())


async def test_writing_to_another_users_row_is_refused(owner):
    other, _ = await new_user("other")
    await add("https://example.com/mine")
    async with Session() as s:
        item = (await s.scalars(select(Item))).one()
        with scope.as_user(other):
            item.title = "taken"
            with pytest.raises(WrongUser):
                await s.flush()
