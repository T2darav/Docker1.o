import time

from arq.connections import ArqRedis
from fastapi import HTTPException, status


async def enforce_rate_limit(
    redis: ArqRedis,
    *,
    action: str,
    key: str,
    limit: int,
    window_seconds: int = 60,
    detail: str = "Too many attempts. Try again in a minute.",
) -> None:
    """Fixed-window counter shared by every API instance (state lives in Redis)."""
    if limit <= 0:
        return
    window = int(time.time() // window_seconds)
    redis_key = f"ratelimit:{action}:{key}:{window}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(redis_key)
        pipe.expire(redis_key, window_seconds)
        count, _ = await pipe.execute()
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers={"Retry-After": str(window_seconds - int(time.time()) % window_seconds)},
        )
