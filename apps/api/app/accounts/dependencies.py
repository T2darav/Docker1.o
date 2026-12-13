from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status

from app.accounts.models import Account
from app.accounts.security import SESSION_COOKIE, resolve_session
from app.deps import DbSession, Redis

SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


async def get_current_account(
    db: DbSession, redis: Redis, session: SessionCookie = None
) -> Account:
    account_id = await resolve_session(redis, session) if session else None
    account = await db.get(Account, account_id) if account_id else None
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in.")
    return account


CurrentAccount = Annotated[Account, Depends(get_current_account)]
