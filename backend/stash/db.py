from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from stash.config import get_settings
from stash.models import Base
from stash.scoping import ScopedSession

engine = create_async_engine(get_settings().database_url, pool_size=5, max_overflow=2)
Session = async_sessionmaker(engine, sync_session_class=ScopedSession, expire_on_commit=False)


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.execute(text("select pg_advisory_xact_lock(1)"))
        await conn.execute(text("create extension if not exists vector"))
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with Session() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_session)]
