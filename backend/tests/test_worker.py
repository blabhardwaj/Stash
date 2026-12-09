from datetime import timedelta

from sqlalchemy import func, select, update

from stash import scope
from stash.card import Card
from stash.db import Session
from stash.jobs import JobQueue
from stash.models import Item, Job
from stash.worker import MAX_ATTEMPTS, requeue_stale, run_once
from tests.conftest import new_user


async def save(url="https://example.com/a"):
    async with Session() as s, s.begin():
        item = Item(url=url)
        s.add(item)
        await s.flush()
        JobQueue(s).enqueue(item.id)


async def state():
    async with Session() as s:
        return (await s.scalars(select(Item))).one(), (await s.scalars(select(Job))).one()


async def broken(url, upload):
    raise TimeoutError("site is down")


async def test_a_saved_link_becomes_a_card(owner):
    await save()

    async def reader(url, upload):
        return Card("article", "A title", None, {"read_minutes": 3})

    assert await run_once(reader)
    item, job = await state()
    assert (item.status, item.kind, item.title, item.data) == ("ready", "article", "A title", {"read_minutes": 3})
    assert job.status == "done"
    assert not await run_once(reader)


async def test_two_workers_never_take_the_same_job(owner):
    await save()
    with scope.every_user():
        async with Session() as a, Session() as b:
            first, second = await JobQueue(a).claim(), await JobQueue(b).claim()
    assert first is not None
    assert second is None


async def test_a_failed_read_waits_then_retries(owner):
    await save()
    assert await run_once(broken)
    item, job = await state()
    assert (item.status, job.status, job.attempts) == ("processing", "queued", 1)
    assert "site is down" in job.error
    assert not await run_once(broken)


async def test_the_link_survives_the_last_failure(owner):
    await save()
    for _ in range(MAX_ATTEMPTS):
        async with Session() as s, s.begin():
            await s.execute(update(Job).values(run_after=func.now()))
        assert await run_once(broken)
    item, job = await state()
    assert (item.url, item.status, job.status) == ("https://example.com/a", "failed", "failed")


async def test_only_jobs_left_by_a_dead_worker_are_requeued(owner):
    await save()
    with scope.every_user():
        async with Session() as s, s.begin():
            await JobQueue(s).claim()
    await requeue_stale()
    assert (await state())[1].status == "running"
    async with Session() as s, s.begin():
        await s.execute(update(Job).values(started_at=func.now() - timedelta(hours=1)))
    await requeue_stale()
    assert (await state())[1].status == "queued"


async def test_a_job_runs_as_the_user_who_saved_it(owner):
    other, _ = await new_user("other")
    with scope.as_user(other):
        await save()
    seen = []

    async def reader(url, upload):
        seen.append(scope.user_id())
        return Card("link", "x")

    await run_once(reader)
    assert seen == [other]
