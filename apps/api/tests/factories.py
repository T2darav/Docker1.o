from typing import Any

from httpx import ASGITransport, AsyncClient

from app.main import app

NEW = {"email": "ada@example.com", "password": "correct horse battery", "display_name": "Ada"}


async def signup(client: AsyncClient, **overrides: str) -> dict[str, Any]:
    response = await client.post("/api/v1/accounts", json={**NEW, **overrides})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def new_client() -> AsyncClient:
    """A second browser, for checks that one account can't see another's data."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
