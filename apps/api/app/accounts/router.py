from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.accounts.dependencies import CurrentAccount, SessionCookie
from app.accounts.models import Account
from app.accounts.schemas import AccountCreate, AccountOut, Credentials
from app.accounts.security import (
    SESSION_COOKIE,
    create_session,
    destroy_session,
    hash_password,
    verify_password,
)
from app.deps import ClientIp, DbSession, Redis, SettingsDep
from app.ratelimit import enforce_rate_limit

router = APIRouter(prefix="/api/v1", tags=["accounts"])


def _set_session_cookie(response: Response, token: str, settings: SettingsDep) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
async def create_account(
    body: AccountCreate,
    response: Response,
    db: DbSession,
    redis: Redis,
    ip: ClientIp,
    settings: SettingsDep,
) -> AccountOut:
    """Create Account: validate -> hash -> insert -> queue welcome email -> sign in."""
    await enforce_rate_limit(
        redis, action="auth", key=ip, limit=settings.auth_rate_limit_per_minute
    )
    account = Account(
        email=body.email,
        display_name=body.display_name,
        password_hash=await hash_password(body.password),
    )
    db.add(account)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with this email already exists."
        ) from None

    await redis.enqueue_job("send_welcome_email", str(account.id))
    token = await create_session(redis, account.id, settings.session_ttl_seconds)
    _set_session_cookie(response, token, settings)
    return AccountOut.model_validate(account)


@router.post("/sessions", status_code=status.HTTP_204_NO_CONTENT)
async def sign_in(
    body: Credentials,
    response: Response,
    db: DbSession,
    redis: Redis,
    ip: ClientIp,
    settings: SettingsDep,
) -> None:
    await enforce_rate_limit(
        redis, action="auth", key=ip, limit=settings.auth_rate_limit_per_minute
    )
    account = await db.scalar(select(Account).where(Account.email == body.email))
    if not await verify_password(account.password_hash if account else None, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect.")
    assert account is not None  # verify_password never succeeds against the dummy hash
    token = await create_session(redis, account.id, settings.session_ttl_seconds)
    _set_session_cookie(response, token, settings)


@router.delete("/sessions/current", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(response: Response, redis: Redis, session: SessionCookie = None) -> None:
    if session:
        await destroy_session(redis, session)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/accounts/me")
async def me(account: CurrentAccount) -> AccountOut:
    return AccountOut.model_validate(account)
