"""Billing flow through the API with a fake provider; adapters are tested in
test_payment_providers.py."""

import uuid
from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime, timedelta

import pytest
from factories import signup
from httpx import AsyncClient
from sqlalchemy import select

from app.billing.models import Checkout
from app.billing.plans import Plan
from app.billing.providers import (
    Ended,
    Event,
    InvalidWebhook,
    Paid,
    PaymentProvider,
    Started,
    Subscribed,
)
from app.billing.router import get_providers
from app.config import get_settings
from app.main import app


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self.started: list[tuple[str, datetime | None]] = []
        self.canceled: list[str] = []
        self.events: list[Event] = []

    def label(self, plan: Plan) -> str:
        return "Fake pay"

    def supports(self, plan: Plan) -> bool:
        return True

    async def start(self, checkout: Checkout, plan: Plan, starts_at: datetime | None) -> Started:
        self.started.append((plan.id, starts_at))
        return Started(f"ref-{checkout.id}", "https://pay.test/checkout")

    async def cancel(self, subscription_ref: str) -> None:
        self.canceled.append(subscription_ref)

    async def parse_webhook(self, body: bytes, headers: Mapping[str, str]) -> list[Event]:
        if headers.get("x-signature") != "valid":
            raise InvalidWebhook
        return self.events


@pytest.fixture
async def fake() -> AsyncIterator[FakeProvider]:
    provider = FakeProvider()
    app.dependency_overrides[get_providers] = lambda: {"fake": provider}
    yield provider
    app.dependency_overrides.pop(get_providers)


async def buy(client: AsyncClient, plan: str) -> uuid.UUID:
    r = await client.post("/api/v1/billing/checkout", json={"plan": plan, "provider": "fake"})
    assert r.status_code == 200, r.text
    assert r.json() == {"redirect_url": "https://pay.test/checkout"}
    async with app.state.sessionmaker() as db:
        checkout: Checkout | None = await db.scalar(
            select(Checkout).order_by(Checkout.created_at.desc())
        )
    assert checkout is not None
    return checkout.id


async def deliver(client: AsyncClient, fake: FakeProvider, *events: Event) -> None:
    fake.events = list(events)
    r = await client.post("/api/v1/billing/webhooks/fake", headers={"x-signature": "valid"})
    assert r.status_code == 204, r.text


def paid(checkout_id: uuid.UUID, ref: str, cents: int = 2000) -> Paid:
    return Paid(checkout_id=checkout_id, payment_ref=ref, amount_cents=cents, currency="USD")


async def pro_days_left(client: AsyncClient) -> float:
    me = (await client.get("/api/v1/accounts/me")).json()
    if me["plan"] == "free":
        return 0
    until = datetime.fromisoformat(me["pro_until"])
    return (until - datetime.now(UTC)) / timedelta(days=1)


async def test_pricing_comes_from_settings(client: AsyncClient, fake: FakeProvider) -> None:
    settings = get_settings()
    pricing = (await client.get("/api/v1/billing/pricing")).json()
    plans = {p["id"]: p for p in pricing["plans"]}
    assert plans["monthly"]["price_cents"] == settings.monthly_price_cents
    assert plans["pass"]["price_cents"] == settings.pass_price_cents
    assert plans["monthly"]["price_cents"] < plans["pass"]["price_cents"]  # the nudge is real
    assert plans["pass"]["payment_methods"] == [{"provider": "fake", "label": "Fake pay"}]
    assert pricing["deferred_start_min_days"] == 2
    assert pricing["agent_runs_per_day"] == {
        "free": settings.agent_runs_per_day_free,
        "pro": settings.agent_runs_per_day_pro,
    }


async def test_no_providers_configured(client: AsyncClient) -> None:
    await signup(client)
    pricing = (await client.get("/api/v1/billing/pricing")).json()
    assert all(p["payment_methods"] == [] for p in pricing["plans"])
    r = await client.post("/api/v1/billing/checkout", json={"plan": "pass", "provider": "stripe"})
    assert r.status_code == 404


async def test_checkout_requires_session(client: AsyncClient, fake: FakeProvider) -> None:
    r = await client.post("/api/v1/billing/checkout", json={"plan": "pass", "provider": "fake"})
    assert r.status_code == 401


async def test_passes_stack_and_webhook_retries_count_once(
    client: AsyncClient, fake: FakeProvider
) -> None:
    await signup(client)
    first = await buy(client, "pass")
    assert await pro_days_left(client) == 0  # nothing until the payment is confirmed

    await deliver(client, fake, paid(first, "pay_1"))
    await deliver(client, fake, paid(first, "pay_1"))  # provider retried the webhook
    assert await pro_days_left(client) == pytest.approx(30, abs=0.01)

    second = await buy(client, "pass")
    await deliver(client, fake, paid(second, "pay_2"))
    assert await pro_days_left(client) == pytest.approx(60, abs=0.01)


async def test_subscription_lifecycle(client: AsyncClient, fake: FakeProvider) -> None:
    await signup(client)
    checkout = await buy(client, "monthly")
    assert fake.started == [("monthly", None)]

    await deliver(
        client,
        fake,
        Subscribed(checkout_id=checkout, subscription_ref="sub_1"),
        paid(checkout, "inv_1", 1500),
    )
    assert (await client.get("/api/v1/billing/subscription")).json() == {
        "provider": "fake",
        "renews": True,
    }
    assert await pro_days_left(client) == pytest.approx(31, abs=0.01)

    await deliver(client, fake, paid(checkout, "inv_2", 1500))  # renewal
    assert await pro_days_left(client) == pytest.approx(31, abs=0.01)  # renewals don't stack

    for plan in ("monthly", "pass"):  # no double billing
        r = await client.post("/api/v1/billing/checkout", json={"plan": plan, "provider": "fake"})
        assert r.status_code == 409

    assert (await client.post("/api/v1/billing/subscription/cancel")).status_code == 204
    assert fake.canceled == ["sub_1"]
    assert (await client.get("/api/v1/billing/subscription")).json() is None
    assert await pro_days_left(client) == pytest.approx(31, abs=0.01)  # paid time is kept
    assert (await client.post("/api/v1/billing/subscription/cancel")).status_code == 404


async def test_subscription_canceled_at_provider(client: AsyncClient, fake: FakeProvider) -> None:
    await signup(client)
    checkout = await buy(client, "monthly")
    await deliver(client, fake, Subscribed(checkout_id=checkout, subscription_ref="sub_1"))
    await deliver(client, fake, Ended(checkout_id=checkout))
    assert (await client.get("/api/v1/billing/subscription")).json() is None


async def test_subscription_bills_after_running_pass(
    client: AsyncClient, fake: FakeProvider
) -> None:
    await signup(client)
    await deliver(client, fake, paid(await buy(client, "pass"), "pay_1"))
    await buy(client, "monthly")
    pro_until = (await client.get("/api/v1/accounts/me")).json()["pro_until"]
    assert fake.started[-1] == ("monthly", datetime.fromisoformat(pro_until))


async def test_webhook_checks(client: AsyncClient, fake: FakeProvider) -> None:
    r = await client.post("/api/v1/billing/webhooks/fake", headers={"x-signature": "forged"})
    assert r.status_code == 400
    assert (await client.post("/api/v1/billing/webhooks/nope")).status_code == 404
    await deliver(client, fake, paid(uuid.uuid4(), "pay_x"))  # unknown checkout: ignored


async def test_events_only_apply_to_their_own_provider(
    client: AsyncClient, fake: FakeProvider
) -> None:
    await signup(client)
    checkout = await buy(client, "pass")
    async with app.state.sessionmaker() as db:
        row = await db.get(Checkout, checkout)
        assert row is not None
        row.provider = "other"
        await db.commit()
    await deliver(client, fake, paid(checkout, "pay_1"))
    assert await pro_days_left(client) == 0


def test_fake_matches_protocol() -> None:
    provider: PaymentProvider = FakeProvider()  # mypy fails here if the fake drifts
    assert provider.name == "fake"
