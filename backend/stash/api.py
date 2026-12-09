import hashlib
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from stash import auth, scope, search, spotify
from stash.card import media_type
from stash.config import get_settings
from stash.db import Db, create_tables
from stash.jobs import JobQueue
from stash.models import Item, SpotifyAccount, StoredFile, User
from stash.pipeline import web

MAX_UPLOAD_BYTES = 10_000_000
MAX_SAVES = 5000
STATE_COOKIE = "stash_spotify"


class Login(BaseModel):
    key: str


class NewSave(BaseModel):
    url: HttpUrl


class Change(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=5000)
    opened: bool = False


class Save(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    status: str
    kind: str
    title: str | None
    note: str | None
    image_url: str | None
    data: dict[str, Any]
    created_at: datetime
    opened_at: datetime | None


class FullSave(Save):
    body: str | None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await create_tables()
    yield


app = FastAPI(title="Stash", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
public = APIRouter(prefix="/api")
private = APIRouter(prefix="/api", dependencies=[Depends(auth.signed_in)])


@public.post("/login")
async def login(body: Login, request: Request, response: Response, s: Db):
    token = await auth.start_session(s, body.key.strip())
    response.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return {"signed_in": True}


@public.post("/logout")
async def logout(response: Response, s: Db, stash_session: str = Cookie(default="")):
    await auth.end_session(s, stash_session)
    response.delete_cookie(auth.COOKIE)
    return {"signed_in": False}


async def _store(s: AsyncSession, url: str, title: str | None = None, file: StoredFile | None = None) -> Save:
    new = insert(Item).values(url=url, title=title, user_id=scope.user_id()).on_conflict_do_nothing().returning(Item.id)
    if item_id := await s.scalar(new):
        if file:
            file.item_id = item_id
            s.add(file)
        JobQueue(s).enqueue(item_id)
    item = (await s.scalars(select(Item).where(Item.url == url))).one()
    await s.commit()
    return Save.model_validate(item)


@private.get("/me")
async def me(s: Db):
    user = await s.get_one(User, scope.user_id())
    return {"name": user.name, "since": user.created_at}


@private.post("/saves")
async def save(body: NewSave, s: Db) -> Save:
    return await _store(s, str(body.url))


@private.post("/uploads")
async def upload(name: str, request: Request, s: Db) -> Save:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Files can be up to 10 MB")
    kind = media_type(bytes(body[:16]))
    if kind is None:
        raise HTTPException(415, "Upload a PDF, PNG, JPEG or WebP")
    file = StoredFile(name="original", media_type=kind, body=bytes(body))
    return await _store(s, f"file:{hashlib.sha256(body).hexdigest()}", name[:200], file)


@private.get("/saves")
async def saves(s: Db) -> list[Save]:
    rows = await s.scalars(select(Item).order_by(Item.created_at.desc()).limit(MAX_SAVES))
    return [Save.model_validate(r) for r in rows]


@private.get("/saves/{item_id}")
async def one(item_id: uuid.UUID, s: Db) -> FullSave:
    item = (await s.scalars(select(Item).where(Item.id == item_id).options(undefer(Item.body)))).one_or_none()
    if item is None:
        raise HTTPException(404, "No such save")
    return FullSave.model_validate(item)


@private.get("/search")
async def find(q: str, s: Db) -> list[uuid.UUID]:
    return await search.search(s, q[:200]) if q.strip() else []


@private.get("/files/{item_id}/{name}")
async def stored_file(item_id: uuid.UUID, name: str, s: Db) -> Response:
    found = (await s.scalars(select(StoredFile).where(
        StoredFile.item_id == item_id, StoredFile.name == name))).one_or_none()
    if found is None:
        raise HTTPException(404, "No such file")
    return Response(found.body, media_type=found.media_type,
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"})


@private.get("/spotify")
async def spotify_status(s: Db):
    mine = await spotify.account(s)
    return {"available": spotify.can_connect(), "connected": mine is not None,
            "playlist_url": f"https://open.spotify.com/playlist/{mine.playlist_id}" if mine and mine.playlist_id else None}


@private.get("/spotify/connect")
async def spotify_connect(request: Request):
    if not spotify.can_connect():
        raise HTTPException(404, "Spotify isn't set up on this server")
    state = secrets.token_urlsafe(24)
    response = RedirectResponse(spotify.connect_url(state))
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return response


@private.get("/spotify/callback")
async def spotify_callback(s: Db, state: str = "", code: str = "", stash_spotify: str = Cookie(default="")):
    if not stash_spotify or not secrets.compare_digest(state.encode(), stash_spotify.encode()):
        raise HTTPException(400, "This Spotify link expired. Connect again")
    if code:
        async with web() as http:
            await spotify.connect(http, s, code)
    response = RedirectResponse("/")
    response.delete_cookie(STATE_COOKIE)
    return response


@private.delete("/spotify")
async def spotify_disconnect(s: Db):
    await s.execute(delete(SpotifyAccount))
    await s.commit()
    return {"connected": False}


@private.patch("/saves/{item_id}")
async def change(item_id: uuid.UUID, body: Change, s: Db) -> Save:
    item = (await s.scalars(select(Item).where(Item.id == item_id))).one_or_none()
    if item is None:
        raise HTTPException(404, "No such save")
    if body.title and body.title.strip():
        item.title = body.title.strip()
    if body.note is not None:
        item.note = body.note.strip() or None
    if body.opened and item.opened_at is None:
        item.opened_at = datetime.now(UTC)
    await s.commit()
    return Save.model_validate(item)


@private.delete("/saves/{item_id}")
async def remove(item_id: uuid.UUID, s: Db):
    item = (await s.scalars(select(Item).where(Item.id == item_id))).one_or_none()
    if item is None:
        raise HTTPException(404, "No such save")
    await s.delete(item)
    await s.commit()
    return {"deleted": str(item_id)}


app.include_router(public)
app.include_router(private)
if get_settings().web_dir:
    app.mount("/", StaticFiles(directory=get_settings().web_dir, html=True))
