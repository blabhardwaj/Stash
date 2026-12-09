import hashlib
import secrets
from datetime import timedelta

from fastapi import Cookie, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stash import scope
from stash.db import Db
from stash.models import LoginSession, User

COOKIE = "stash_session"
SESSION_DAYS = 30


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


async def add_user(s: AsyncSession, name: str) -> str:
    key = secrets.token_urlsafe(32)
    s.add(User(name=name, key_hash=digest(key)))
    await s.commit()
    return key


async def start_session(s: AsyncSession, key: str) -> str:
    user = await s.scalar(select(User).where(User.key_hash == digest(key)))
    if user is None:
        raise HTTPException(401, "That key doesn't work")
    token = secrets.token_urlsafe(32)
    s.add(LoginSession(token_hash=digest(token), user_id=user.id))
    await s.commit()
    return token


async def end_session(s: AsyncSession, token: str) -> None:
    await s.execute(delete(LoginSession).where(LoginSession.token_hash == digest(token)))
    await s.commit()


async def signed_in(s: Db, stash_session: str = Cookie(default="")) -> None:
    user_id = await s.scalar(select(LoginSession.user_id).where(
        LoginSession.token_hash == digest(stash_session),
        LoginSession.created_at > func.now() - timedelta(days=SESSION_DAYS)))
    if user_id is None:
        raise HTTPException(401, "Sign in first")
    scope.set_user(user_id)
