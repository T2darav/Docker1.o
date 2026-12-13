from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.deps import DbSession, Redis, SettingsDep

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/live")
async def live(settings: SettingsDep) -> dict[str, str]:
    """Load balancer health check: process is up. Reports the deployed version."""
    return {"status": "ok", "version": settings.app_version}


@router.get("/ready")
async def ready(db: DbSession, redis: Redis, response: Response) -> dict[str, str]:
    """Dependencies reachable. Used by smoke tests after each deploy."""
    checks = {"database": "ok", "redis": "ok"}
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        checks["database"] = "unavailable"
    try:
        await redis.ping()
    except Exception:
        checks["redis"] = "unavailable"
    if "unavailable" in checks.values():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return checks
