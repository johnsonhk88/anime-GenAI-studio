from __future__ import annotations

import asyncio
import signal
import sys
import time

from app.core.config import get_settings
from app.db.models import Job
from app.db.session import init_db
from app.db import session as db_session
from app.workflow.jobs import run_job


def _load_job(db, job_id: str, attempts: int = 5) -> Job:
    for index in range(attempts):
        job = db.get(Job, job_id)
        if job is not None:
            return job
        db.expire_all()
        if index < attempts - 1:
            time.sleep(0.15)
    raise RuntimeError(f"job {job_id} not in database")


def execute_queued_job(job_id: str) -> dict:
    if db_session.SessionLocal is None:
        init_db()
    db = db_session.SessionLocal()
    try:
        job = _load_job(db, job_id)
        if job.status == "done":
            return {"status": "done", "skipped": True}
        run_job(db, job)
        status = job.status
        error = job.error
        result = job.result
        db.commit()
        if status == "failed":
            raise RuntimeError(error or "job failed")
        return {"status": status, "result": result}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


async def process(job, _token=None):
    data = job.data or {}
    job_id = data.get("job_id")
    if not job_id:
        raise RuntimeError("BullMQ payload missing job_id")
    return await asyncio.to_thread(execute_queued_job, job_id)


async def run_worker() -> None:
    from bullmq import Worker

    settings = get_settings()
    init_db()
    if settings.queue_backend != "bullmq":
        print(
            f"QUEUE_BACKEND={settings.queue_backend} (worker still listens on '{settings.queue_name}').",
            file=sys.stderr,
        )

    shutdown_event = asyncio.Event()

    def _stop(*_args):
        shutdown_event.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    worker = Worker(
        settings.queue_name,
        process,
        {
            "connection": settings.redis_connection_url(),
            "concurrency": settings.queue_concurrency,
            "lockDuration": 600000,
        },
    )
    print(
        f"Worker listening on queue '{settings.queue_name}' "
        f"(concurrency={settings.queue_concurrency})",
        flush=True,
    )
    await shutdown_event.wait()
    print("Worker shutting down…", flush=True)
    await worker.close()


def main() -> None:
    asyncio.run(run_worker())
