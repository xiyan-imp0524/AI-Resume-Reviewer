"""ARQ worker entrypoint.

Run:
  cd backend
  arq app.worker.WorkerSettings
"""

from __future__ import annotations

from uuid import UUID

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.services.analysis import execute_analysis_job


async def run_analysis_task(ctx: dict, analysis_id: str, user_id: str, job_id: str) -> str:
    await execute_analysis_job(
        UUID(analysis_id),
        UUID(user_id),
        background_job_id=UUID(job_id),
    )
    return "ok"


class WorkerSettings:
    functions = [run_analysis_task]
    max_jobs = 5
    job_timeout = 900  # 15 minutes for slow local LLMs

    @staticmethod
    def redis_settings() -> RedisSettings:
        settings = get_settings()
        return RedisSettings.from_dsn(settings.redis_url)
