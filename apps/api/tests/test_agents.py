from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest
from anthropic import AsyncAnthropic
from arq.connections import ArqRedis
from factories import new_client, signup
from httpx import AsyncClient
from pydantic import SecretStr

from app.agents.jobs import run_store_buildout
from app.agents.llm import generate_store_buildout
from app.agents.schemas import Product, StoreBuildout
from app.config import get_settings
from app.main import app
from app.notify import notify_slack

BRIEF = {"brief": "Handmade ceramic mugs for coffee lovers in Portland."}
PLAN = StoreBuildout(
    store_name="Mug Club",
    tagline="Small-batch mugs",
    target_customer="Portland coffee drinkers",
    products=[Product(name="Mug", description="12 oz stoneware", price_usd=32)],
    storefront_sections=["Home", "Shop"],
    launch_checklist=["Photograph mugs"],
)


class FakeAnthropic:
    """Stands in for AsyncAnthropic: records the request, returns a canned response."""

    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.request: dict[str, Any] = {}
        self._response, self._error = response, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    async def _parse(self, **kwargs: Any) -> Any:
        self.request = kwargs
        if self._error:
            raise self._error
        return self._response


def response(stop_reason: str = "end_turn", category: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=category) if category else None,
        parsed_output=None if stop_reason == "refusal" else PLAN,
        model="claude-opus-5-5",
        usage=SimpleNamespace(input_tokens=120, output_tokens=900),
    )


async def run_job(run_id: str, llm: FakeAnthropic | None = None) -> None:
    ctx: dict[str, Any] = {"sessionmaker": app.state.sessionmaker}
    if llm:
        ctx["anthropic"] = llm
    await run_store_buildout(ctx, run_id)


async def start(client: AsyncClient) -> dict[str, Any]:
    r = await client.post("/api/v1/agent-runs", json=BRIEF)
    assert r.status_code == 202, r.text
    body: dict[str, Any] = r.json()
    return body


async def test_requires_session(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/agent-runs", json=BRIEF)).status_code == 401


async def test_run_is_queued_then_completed_by_worker(client: AsyncClient, redis: ArqRedis) -> None:
    await signup(client)
    run = await start(client)
    assert run["status"] == "queued"
    assert ("run_store_buildout", (run["id"],)) in [
        (j.function, j.args) for j in await redis.queued_jobs()
    ]

    await run_job(run["id"])  # AGENT_BACKEND=stub in tests
    done = (await client.get(f"/api/v1/agent-runs/{run['id']}")).json()
    assert done["status"] == "succeeded"
    assert done["output"]["store_name"].startswith("Handmade ceramic mugs")
    assert [r["id"] for r in (await client.get("/api/v1/agent-runs")).json()] == [run["id"]]

    await run_job(run["id"])  # an arq retry must not redo finished work
    assert (await client.get(f"/api/v1/agent-runs/{run['id']}")).json() == done


async def test_runs_are_private(client: AsyncClient) -> None:
    await signup(client)
    run = await start(client)
    async with new_client() as other:
        await signup(other, email="bob@example.com")
        assert (await other.get(f"/api/v1/agent-runs/{run['id']}")).status_code == 404
        assert (await other.get("/api/v1/agent-runs")).json() == []


async def test_free_plan_daily_quota(client: AsyncClient) -> None:
    await signup(client)
    limit = get_settings().agent_runs_per_day_free
    statuses = [
        (await client.post("/api/v1/agent-runs", json=BRIEF)).status_code for _ in range(limit + 1)
    ]
    assert statuses == [202] * limit + [429]


async def test_model_request_uses_settings_and_fallbacks() -> None:
    settings = get_settings()
    llm = FakeAnthropic(response())
    result = await generate_store_buildout(cast(AsyncAnthropic, llm), settings, BRIEF["brief"])

    assert result.output == PLAN
    assert (result.input_tokens, result.output_tokens) == (120, 900)
    assert llm.request["model"] == settings.agent_model
    assert llm.request["output_config"] == {"effort": settings.agent_effort}
    assert llm.request["thinking"] == {"type": "adaptive"}
    assert llm.request["output_format"] is StoreBuildout
    assert llm.request["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in llm.request["betas"]


@pytest.mark.parametrize(
    ("llm", "error"),
    [
        (FakeAnthropic(response("refusal", "cyber")), "The model declined this brief."),
        (FakeAnthropic(error=RuntimeError("boom")), "The AI service is unavailable."),
    ],
)
async def test_failed_runs_say_why(client: AsyncClient, llm: FakeAnthropic, error: str) -> None:
    await signup(client)
    run = await start(client)
    await run_job(run["id"], llm)
    done = (await client.get(f"/api/v1/agent-runs/{run['id']}")).json()
    assert done["status"] == "failed"
    assert done["error"].startswith(error)


async def test_slack_notification_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[bytes] = []
    status = 200

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(status)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        "app.notify.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    settings = get_settings().model_copy(
        update={"slack_webhook_url": SecretStr("https://hooks.slack.test/T/B/X")}
    )
    await notify_slack(settings, "Store ready")
    assert sent == [b'{"text":"Store ready"}']

    status = 500
    await notify_slack(settings, "Still fine")  # logged, not raised
    assert len(sent) == 2
