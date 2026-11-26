from __future__ import annotations

from app.core.config import get_settings


def _ping_redis(url: str) -> None:
    import redis

    client = redis.Redis.from_url(url, socket_connect_timeout=1)
    try:
        client.ping()
    finally:
        client.close()


async def queue_health() -> dict:
    settings = get_settings()
    info: dict = {"backend": settings.queue_backend, "name": settings.queue_name}
    if settings.queue_backend != "bullmq":
        return info
    try:
        _ping_redis(settings.redis_url)
        info["redis"] = "ok"
    except Exception as exc:
        info["redis"] = "down"
        info["error"] = str(exc)
        return info
    try:
        from app.queue.enqueue import job_counts

        info["counts"] = await job_counts()
    except Exception as exc:
        info["counts_error"] = str(exc)
    return info
