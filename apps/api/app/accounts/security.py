"""Password hashing and server-side sessions.

Sessions are opaque random tokens; Redis maps sha256(token) -> account id, so every
API instance shares session state and logout/expiry take effect everywhere at once.
"""

import hashlib
import secrets
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from arq.connections import ArqRedis
from starlette.concurrency import run_in_threadpool

SESSION_COOKIE = "session"

_hasher = PasswordHasher()
# Verified when the email is unknown so response time doesn't reveal which emails exist.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


async def hash_password(password: str) -> str:
    # Argon2 is deliberately CPU-heavy; keep it off the event loop.
    return await run_in_threadpool(_hasher.hash, password)


async def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return await run_in_threadpool(_hasher.verify, password_hash or _DUMMY_HASH, password)
    except VerifyMismatchError:
        return False


def _session_key(token: str) -> str:
    return "session:" + hashlib.sha256(token.encode()).hexdigest()


async def create_session(redis: ArqRedis, account_id: uuid.UUID, ttl_seconds: int) -> str:
    token = secrets.token_urlsafe(32)
    await redis.set(_session_key(token), str(account_id), ex=ttl_seconds)
    return token


async def resolve_session(redis: ArqRedis, token: str) -> uuid.UUID | None:
    value = await redis.get(_session_key(token))
    return uuid.UUID(value.decode()) if value else None


async def destroy_session(redis: ArqRedis, token: str) -> None:
    await redis.delete(_session_key(token))
