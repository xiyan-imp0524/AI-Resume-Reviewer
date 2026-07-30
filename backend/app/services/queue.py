"""Queue helpers: Redis/ARQ with inline BackgroundTasks fallback."""

from __future__ import annotations

import logging
from uuid import UUID

from arq import create_pool
from arq.connections import RedisSettings

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def redis_settings(settings: Settings | None = None) -> RedisSettings:
    settings = settings or get_settings()
    return RedisSettings.from_dsn(settings.redis_url)


async def enqueue_analysis_job(
    *,
    analysis_id: UUID,
    user_id: UUID,
    job_id: UUID,
    settings: Settings | None = None,
) -> str | None:
    """
    Enqueue analysis on Redis/ARQ.
    Returns ARQ job id on success, or None to signal caller should run inline.
    """
    settings = settings or get_settings()
    if settings.queue_backend != "redis":
        return None

    try:
        redis = await create_pool(redis_settings(settings))
        try:
            job = await redis.enqueue_job(
                "run_analysis_task",
                str(analysis_id),
                str(user_id),
                str(job_id),
            )
            if job is None:
                logger.warning("ARQ enqueue returned None; falling back to inline")
                return None
            return job.job_id
        finally:
            await redis.close(close_connection_pool=True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue failed (%s); falling back to inline", exc)
        return None
