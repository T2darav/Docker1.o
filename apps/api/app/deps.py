"""Request-scoped dependencies. Shared resources live on app.state (created in lifespan)."""

from collections.abc import AsyncIterator
from typing import Annotated

from arq.connections import ArqRedis
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_redis(request: Request) -> ArqRedis:
    redis: ArqRedis = request.app.state.redis
    return redis


def client_ip(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> str:
    hops = settings.trusted_proxy_hops
    if hops:
        forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",")]
        if len(forwarded) >= hops:
            return forwarded[-hops]
    return request.client.host if request.client else "unknown"


DbSession = Annotated[AsyncSession, Depends(get_db)]
Redis = Annotated[ArqRedis, Depends(get_redis)]
ClientIp = Annotated[str, Depends(client_ip)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
