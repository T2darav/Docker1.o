import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.accounts.dependencies import CurrentAccount
from app.agents.models import AgentRun
from app.agents.schemas import AgentRunCreate, AgentRunOut
from app.deps import DbSession, Redis, SettingsDep
from app.ratelimit import enforce_rate_limit

router = APIRouter(prefix="/api/v1/agent-runs", tags=["agents"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def start_run(
    body: AgentRunCreate,
    account: CurrentAccount,
    db: DbSession,
    redis: Redis,
    settings: SettingsDep,
) -> AgentRunOut:
    """Queue a store build-out. The worker calls the model; the API returns at once."""
    per_day = (
        settings.agent_runs_per_day_pro
        if account.plan == "pro"
        else settings.agent_runs_per_day_free
    )
    await enforce_rate_limit(
        redis,
        action="agent-runs",
        key=str(account.id),
        limit=per_day,
        window_seconds=24 * 60 * 60,
        detail=f"Your plan allows {per_day} build-outs per day. Upgrade for more.",
    )
    run = AgentRun(account_id=account.id, kind="store_buildout", brief=body.brief)
    db.add(run)
    await db.commit()
    await redis.enqueue_job("run_store_buildout", str(run.id))
    return AgentRunOut.model_validate(run)


@router.get("")
async def list_runs(account: CurrentAccount, db: DbSession) -> list[AgentRunOut]:
    runs = await db.scalars(
        select(AgentRun)
        .where(AgentRun.account_id == account.id)
        .order_by(AgentRun.created_at.desc())
        .limit(20)
    )
    return [AgentRunOut.model_validate(r) for r in runs]


@router.get("/{run_id}")
async def get_run(run_id: uuid.UUID, account: CurrentAccount, db: DbSession) -> AgentRunOut:
    run = await db.get(AgentRun, run_id)
    if run is None or run.account_id != account.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found.")
    return AgentRunOut.model_validate(run)
