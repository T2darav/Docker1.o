import pytest
from arq.connections import ArqRedis
from factories import NEW, signup
from httpx import AsyncClient

from app.accounts.jobs import send_welcome_email


async def test_create_account_signs_in_and_hides_password(client: AsyncClient) -> None:
    body = await signup(client)
    assert body["email"] == NEW["email"]
    assert "password" not in str(body)
    assert "session" in client.cookies

    me = await client.get("/api/v1/accounts/me")
    assert me.status_code == 200
    assert me.json()["id"] == body["id"]


async def test_duplicate_email_is_case_insensitive(client: AsyncClient) -> None:
    await signup(client)
    response = await client.post("/api/v1/accounts", json={**NEW, "email": "ADA@example.com"})
    assert response.status_code == 409


async def test_invalid_payload_returns_422(client: AsyncClient) -> None:
    response = await client.post("/api/v1/accounts", json={**NEW, "password": "short"})
    assert response.status_code == 422


async def test_sign_in_sign_out(client: AsyncClient) -> None:
    await signup(client)
    client.cookies.clear()

    wrong = await client.post(
        "/api/v1/sessions", json={"email": NEW["email"], "password": "wrong password!"}
    )
    assert wrong.status_code == 401
    unknown = await client.post(
        "/api/v1/sessions", json={"email": "nobody@example.com", "password": "whatever"}
    )
    assert unknown.status_code == 401
    assert unknown.json() == wrong.json()

    ok = await client.post(
        "/api/v1/sessions", json={"email": "ADA@example.com", "password": NEW["password"]}
    )
    assert ok.status_code == 204
    assert (await client.get("/api/v1/accounts/me")).status_code == 200

    token = client.cookies["session"]
    assert (await client.delete("/api/v1/sessions/current")).status_code == 204
    # The server-side session is gone even if a client replays the old cookie.
    client.cookies.set("session", token)
    assert (await client.get("/api/v1/accounts/me")).status_code == 401


async def test_me_requires_session(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/accounts/me")).status_code == 401


async def test_auth_rate_limit(client: AsyncClient) -> None:
    creds = {"email": "nobody@example.com", "password": "whatever"}
    statuses = [(await client.post("/api/v1/sessions", json=creds)).status_code for _ in range(6)]
    assert statuses == [401] * 5 + [429]


async def test_signup_queues_welcome_email(client: AsyncClient, redis: ArqRedis) -> None:
    body = await signup(client)
    jobs = await redis.queued_jobs()
    assert [(j.function, j.args) for j in jobs] == [("send_welcome_email", (body["id"],))]

    from app.main import app

    await send_welcome_email({"sessionmaker": app.state.sessionmaker}, body["id"])


async def test_health(client: AsyncClient) -> None:
    live = await client.get("/api/health/live")
    assert live.json() == {"status": "ok", "version": "dev"}
    ready = await client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"database": "ok", "redis": "ok"}


async def test_ready_reports_unavailable_dependency(
    client: AsyncClient, redis: ArqRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down() -> None:
        raise ConnectionError

    monkeypatch.setattr(redis, "ping", down)
    ready = await client.get("/api/health/ready")
    assert ready.status_code == 503
    assert ready.json() == {"database": "ok", "redis": "unavailable"}
