import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy import select, update

from stash import scope, spotify
from stash.card import Card, Upload
from stash.db import Session
from stash.jobs import JobQueue
from stash.models import Item, Job, StoredFile
from stash.pipeline import build, web

log = logging.getLogger("stash.worker")

MAX_ATTEMPTS = 4
JOB_DEADLINE = timedelta(minutes=5)
STALE_AFTER = timedelta(minutes=15)
IDLE_SECONDS = 2.0
STALE_CHECK_SECONDS = 60.0

Builder = Callable[[str, Upload | None], Awaitable[Card]]


async def run_once(builder: Builder = build) -> bool:
    with scope.every_user():
        async with Session() as s, s.begin():
            job = await JobQueue(s).claim()
    if job is None:
        return False
    with scope.as_user(job.user_id):
        try:
            await asyncio.wait_for(_process(job, builder), JOB_DEADLINE.total_seconds())
        except Exception as e:
            log.exception("job %s failed", job.id)
            await _record_failure(job, f"{type(e).__name__}: {e}"[:2000])
    return True


async def _process(job: Job, builder: Builder) -> None:
    async with Session() as s:
        item = await s.get_one(Item, job.item_id)
        stored = (await s.scalars(select(StoredFile).where(
            StoredFile.item_id == item.id, StoredFile.name == "original"))).one_or_none()
    card = await builder(item.url, Upload(item.title or "", stored.media_type, stored.body) if stored else None)
    image_url = card.image_url
    async with Session() as s, s.begin():
        if card.thumbnail:
            s.add(StoredFile(item_id=item.id, name="thumbnail", media_type=card.thumbnail.media_type,
                             body=card.thumbnail.body))
            image_url = f"/api/files/{item.id}/thumbnail"
        elif card.kind == "screenshot":
            image_url = f"/api/files/{item.id}/original"
        await s.execute(update(Item).where(Item.id == item.id).values(
            status="ready", kind=card.kind, title=card.title, image_url=image_url, data=card.data, body=card.text,
            embedding=card.embedding))
        await JobQueue(s).done(job.id)
    await _add_songs(card)


async def _add_songs(card: Card) -> None:
    if not card.data.get("songs"):
        return
    try:
        async with web() as http, Session() as s:
            await spotify.add_to_playlist(http, s, card.data["songs"])
    except Exception:
        log.exception("adding songs to the playlist failed")


async def _record_failure(job: Job, error: str) -> None:
    attempts = job.attempts + 1
    async with Session() as s, s.begin():
        if attempts < MAX_ATTEMPTS:
            await JobQueue(s).retry_later(job.id, attempts, error, timedelta(minutes=2**attempts))
            return
        await JobQueue(s).give_up(job.id, attempts, error)
        await s.execute(update(Item).where(Item.id == job.item_id).values(status="failed"))


async def requeue_stale() -> None:
    with scope.every_user():
        async with Session() as s, s.begin():
            await JobQueue(s).requeue_stale(STALE_AFTER)


async def run_forever() -> None:
    log.info("worker started")
    clock = asyncio.get_running_loop().time
    next_check = 0.0
    while True:
        try:
            if clock() >= next_check:
                await requeue_stale()
                next_check = clock() + STALE_CHECK_SECONDS
            if await run_once():
                continue
        except Exception:
            log.exception("worker loop error")
        await asyncio.sleep(IDLE_SECONDS)
