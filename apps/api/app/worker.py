"""Background worker (arq on Redis). Run with: arq app.worker.WorkerSettings

Slow or retryable work (LLM calls, email, file processing) goes here so API
requests stay fast. Jobs must be idempotent: arq retries on failure.
"""

import logging
import time
from typing import Any

from anthropic import AsyncAnthropic
from arq import cron
from arq.connections import RedisSettings
from arq.constants import default_queue_name

from app.accounts.jobs import send_welcome_email
from app.agents.jobs import run_store_buildout
from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.logging import configure_logging

log = logging.getLogger("app.worker")
settings = get_settings()


async def report_queue_depth(ctx: dict[str, Any]) -> None:
    """Emit queue depth as a CloudWatch metric (Embedded Metric Format log line).
    Terraform scales worker tasks on it; see infra/terraform/app/ecs.tf."""
    depth = await ctx["redis"].zcard(default_queue_name)
    emf = {
        "Timestamp": int(time.time() * 1000),
        "CloudWatchMetrics": [
            {
                "Namespace": settings.metrics_namespace,
                "Dimensions": [["Environment"]],
                "Metrics": [{"Name": "QueueDepth", "Unit": "Count"}],
            }
        ],
    }
    log.info(
        "queue depth",
        extra={"fields": {"_aws": emf, "Environment": settings.app_env, "QueueDepth": depth}},
    )


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging(settings.log_level)
    ctx["engine"] = make_engine(settings)
    ctx["sessionmaker"] = make_sessionmaker(ctx["engine"])
    if settings.agent_backend == "anthropic":
        ctx["anthropic"] = AsyncAnthropic(max_retries=3)


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["engine"].dispose()
    if "anthropic" in ctx:
        await ctx["anthropic"].close()


class WorkerSettings:
    functions = [send_welcome_email, run_store_buildout]  # noqa: RUF012 (arq reads class attrs)
    cron_jobs = [cron(report_queue_depth, second=0)]  # noqa: RUF012
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = settings.worker_max_jobs
    job_timeout = 600  # an LLM call at high effort can take minutes
    max_tries = 3
