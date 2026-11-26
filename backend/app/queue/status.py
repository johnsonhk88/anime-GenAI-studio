from __future__ import annotations

from app.core.config import get_settings


def _ping_redis() -> None:
    import redis

    settings = get_settings()
    kwargs = settings.redis_kwargs()
    if settings.redis_cluster_mode:
        cluster_kwargs = {k: v for k, v in kwargs.items() if k != "db"}
        client = redis.RedisCluster(**cluster_kwargs)
    else:
        client = redis.Redis(**kwargs)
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
        _ping_redis()
        info["redis"] = "ok"
    except Exception as exc:
        info["redis"] = "down"
        info["error"] = str(exc)
        return info
    try:
        from app.queue.enqueue import job_counts

        info["counts"] = await job_counts()
    except Exception as extra:
        info["counts_error"] = str(extra)
    return info
