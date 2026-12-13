"""Integration tests run against real Postgres and Redis (docker compose locally,
service containers in CI) using a separate database so dev data is untouched."""

import os

os.environ.update(
    APP_ENV="test",
    POSTGRES_DB=os.environ.get("TEST_POSTGRES_DB", "app_test"),
    REDIS_URL=os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15"),
    AUTH_RATE_LIMIT_PER_MINUTE="5",
    AGENT_BACKEND="stub",
)

from collections.abc import AsyncIterator

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from arq.connections import ArqRedis
from factories import new_client
from httpx import AsyncClient
from sqlalchemy import text

from app.config import get_settings
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    s = get_settings()
    admin = (
        f"host={s.postgres_host} port={s.postgres_port} dbname=postgres "
        f"user={s.postgres_user} password={s.postgres_password.get_secret_value()}"
    )
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{s.postgres_db}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{s.postgres_db}"')
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(scope="session")
async def running_app() -> AsyncIterator[None]:
    async with app.router.lifespan_context(app):
        yield


@pytest.fixture
async def redis(running_app: None) -> AsyncIterator[ArqRedis]:
    r: ArqRedis = app.state.redis
    await r.flushdb()
    yield r


@pytest.fixture
async def client(running_app: None, redis: ArqRedis) -> AsyncIterator[AsyncClient]:
    async with app.state.sessionmaker() as db:
        await db.execute(text("TRUNCATE accounts CASCADE"))
        await db.commit()
    async with new_client() as c:
        yield c
