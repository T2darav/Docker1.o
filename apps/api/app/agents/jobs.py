import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.agents.llm import AgentRefused, generate_store_buildout
from app.agents.models import AgentRun
from app.config import get_settings
from app.notify import notify_slack

log = logging.getLogger("app.agents")


async def run_store_buildout(ctx: dict[str, Any], run_id: str) -> None:
    settings = get_settings()
    async with ctx["sessionmaker"]() as db:
        run = await db.get(AgentRun, uuid.UUID(run_id))
        if run is None or run.status != "queued":
            return  # already handled (arq retry after a crash mid-run)
        run.status = "running"
        await db.commit()

        try:
            result = await generate_store_buildout(ctx.get("anthropic"), settings, run.brief)
        except AgentRefused as exc:
            run.status, run.error = "failed", "The model declined this brief. Try rewording it."
            log.info(
                "agent run refused", extra={"fields": {"run_id": run_id, "category": exc.category}}
            )
        except Exception:
            # The SDK already retried transient API errors (max_retries). Fail the run
            # visibly instead of letting arq retry a job that is no longer "queued".
            run.status, run.error = "failed", "The AI service is unavailable. Try again shortly."
            log.exception("agent run failed", extra={"fields": {"run_id": run_id}})
        else:
            run.status = "succeeded"
            run.output = result.output.model_dump()
            run.model = result.model
            run.input_tokens, run.output_tokens = result.input_tokens, result.output_tokens
            log.info(
                "agent run succeeded",
                extra={
                    "fields": {
                        "run_id": run_id,
                        "model": result.model,
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                    }
                },
            )
        run.finished_at = datetime.now(UTC)
        await db.commit()

    if run.status == "succeeded" and run.output:
        await notify_slack(settings, f"New store build-out ready: *{run.output['store_name']}*")
    else:
        await notify_slack(settings, f"Store build-out {run_id} failed: {run.error}")
