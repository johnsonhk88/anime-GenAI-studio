from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Job


class QueueUnavailable(Exception):
    pass


def _queue_opts() -> dict:
    settings = get_settings()
    return {"connection": settings.redis_connection_url()}


async def enqueue_jobs(jobs: list[Job]) -> None:
    if not jobs:
        return
    from bullmq import Queue

    settings = get_settings()
    queue = Queue(settings.queue_name, _queue_opts())
    try:
        attempts = settings.queue_attempts
        for job in jobs:
            await queue.add(
                job.type,
                {"job_id": job.id, "project_id": job.project_id, "type": job.type},
                {
                    "jobId": job.id,
                    "attempts": attempts,
                    "backoff": {"type": "exponential", "delay": 2000},
                },
            )
    except Exception as exc:
        raise QueueUnavailable(f"Redis/BullMQ unavailable: {exc}") from exc
    finally:
        await queue.close()


async def job_counts() -> dict[str, int]:
    from bullmq import Queue

    settings = get_settings()
    queue = Queue(settings.queue_name, _queue_opts())
    try:
        return await queue.getJobCounts("wait", "active", "delayed", "failed", "completed")
    finally:
        await queue.close()


async def dispatch_jobs(db: Session, jobs: list[Job]) -> None:
    if not jobs:
        return
    settings = get_settings()
    if settings.queue_backend == "inline":
        from app.workflow.jobs import run_jobs

        run_jobs(db, jobs)
        return

    db.commit()
    try:
        await enqueue_jobs(jobs)
    except Exception as exc:
        msg = str(exc)
        for job in jobs:
            row = db.get(Job, job.id)
            if row is not None and row.status == "queued":
                row.status = "failed"
                row.error = f"queue unavailable: {msg}"
        db.commit()
        if isinstance(exc, QueueUnavailable):
            raise
        raise QueueUnavailable(f"Redis/BullMQ unavailable: {msg}") from exc
