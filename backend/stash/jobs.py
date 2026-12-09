from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from stash.models import Job


class JobQueue:
    def __init__(self, session: AsyncSession):
        self.s = session

    def enqueue(self, item_id) -> Job:
        job = Job(item_id=item_id)
        self.s.add(job)
        return job

    async def claim(self) -> Job | None:
        next_id = (
            select(Job.id)
            .where(Job.status == "queued", Job.run_after <= func.now())
            .order_by(Job.id)
            .with_for_update(skip_locked=True)
            .limit(1)
            .scalar_subquery()
        )
        claimed = update(Job).where(Job.id == next_id).values(status="running", started_at=func.now()).returning(Job)
        return (await self.s.scalars(claimed)).first()

    async def done(self, job_id: int) -> None:
        await self._set(job_id, status="done", error=None)

    async def retry_later(self, job_id: int, attempts: int, error: str, wait: timedelta) -> None:
        await self._set(job_id, status="queued", attempts=attempts, error=error, run_after=func.now() + wait)

    async def give_up(self, job_id: int, attempts: int, error: str) -> None:
        await self._set(job_id, status="failed", attempts=attempts, error=error)

    async def requeue_stale(self, older_than: timedelta) -> None:
        await self.s.execute(
            update(Job).where(Job.status == "running", Job.started_at < func.now() - older_than).values(status="queued")
        )

    async def _set(self, job_id: int, **values) -> None:
        await self.s.execute(update(Job).where(Job.id == job_id).values(**values))
