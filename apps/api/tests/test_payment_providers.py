"""Stripe and PayPal adapters against signed/mocked provider traffic (no network)."""

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import stripe
from pydantic import SecretStr

from app.billing.models import Checkout
from app.billing.plans import plans
from app.billing.providers import (
    Ended,
    InvalidWebhook,
    Paid,
    PayPalProvider,
    StripeProvider,
    Subscribed,
    configured_providers,
)
from app.config import Settings, get_settings

WHSEC = "whsec_test"
CHECKOUT_ID = uuid.uuid4()
STARTS_AT = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)


def settings(**overrides: Any) -> Settings:
    return get_settings().model_copy(
        update={
            "stripe_secret_key": SecretStr("sk_test_123"),
            "stripe_webhook_secret": SecretStr(WHSEC),
            "paypal_client_id": "client",
            "paypal_client_secret": SecretStr("secret"),
            "paypal_webhook_id": "WH-1",
            "paypal_monthly_plan_id": "P-MONTHLY",
            **overrides,
        }
    )


def checkout(plan: str) -> Checkout:
    return Checkout(id=CHECKOUT_ID, account_id=uuid.uuid4(), plan=plan, provider="test")


def test_configured_providers() -> None:
    assert configured_providers(get_settings()) == {}  # no keys: no payment buttons
    assert set(configured_providers(settings())) == {"stripe", "paypal"}


# ---- Stripe ----------------------------------------------------------------------


def stripe_webhook(
    kind: str, obj: dict[str, Any], secret: str = WHSEC
) -> tuple[bytes, dict[str, str]]:
    event = {
        "id": "evt_1",
        "object": "event",
        "api_version": stripe.api_version,
        "type": kind,
        "data": {"object": obj},
    }
    payload = json.dumps(event).encode()
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"stripe-signature": f"t={ts},v1={sig}"}


def session(**fields: Any) -> dict[str, Any]:
    return {
        "id": "cs_1",
        "object": "checkout.session",
        "client_reference_id": str(CHECKOUT_ID),
        "amount_total": 2000,
        "currency": "usd",
        **fields,
    }


def invoice(amount: int) -> dict[str, Any]:
    return {
        "id": "in_1",
        "object": "invoice",
        "amount_paid": amount,
        "currency": "usd",
        "parent": {
            "type": "subscription_details",
            "subscription_details": {
                "metadata": {"checkout_id": str(CHECKOUT_ID)},
                "subscription": "sub_1",
            },
        },
    }


@pytest.mark.parametrize(
    ("kind", "obj", "expected"),
    [
        (
            "checkout.session.completed",
            session(mode="payment", payment_status="paid"),
            [Paid(checkout_id=CHECKOUT_ID, payment_ref="cs_1", amount_cents=2000, currency="USD")],
        ),
        # USDC settles later: nothing yet, then async_payment_succeeded.
        ("checkout.session.completed", session(mode="payment", payment_status="unpaid"), []),
        (
            "checkout.session.async_payment_succeeded",
            session(mode="payment", payment_status="paid"),
            [Paid(checkout_id=CHECKOUT_ID, payment_ref="cs_1", amount_cents=2000, currency="USD")],
        ),
        (
            "checkout.session.completed",
            session(mode="subscription", payment_status="paid", subscription="sub_1"),
            [Subscribed(checkout_id=CHECKOUT_ID, subscription_ref="sub_1")],
        ),
        (
            "invoice.paid",
            invoice(1500),
            [Paid(checkout_id=CHECKOUT_ID, payment_ref="in_1", amount_cents=1500, currency="USD")],
        ),
        ("invoice.paid", invoice(0), []),  # $0 invoice while a pass is still running
        (
            "customer.subscription.deleted",
            {
                "id": "sub_1",
                "object": "subscription",
                "metadata": {"checkout_id": str(CHECKOUT_ID)},
            },
            [Ended(checkout_id=CHECKOUT_ID)],
        ),
        ("customer.created", {"id": "cus_1", "object": "customer"}, []),
    ],
)
async def test_stripe_webhook_events(kind: str, obj: dict[str, Any], expected: list[Any]) -> None:
    body, headers = stripe_webhook(kind, obj)
    assert await StripeProvider(settings()).parse_webhook(body, headers) == expected


async def test_stripe_rejects_forged_webhook() -> None:
    body, headers = stripe_webhook("invoice.paid", invoice(1500), secret="whsec_attacker")
    with pytest.raises(InvalidWebhook):
        await StripeProvider(settings()).parse_webhook(body, headers)


async def test_stripe_checkout_params(monkeypatch: pytest.MonkeyPatch) -> None:
    s = settings()
    provider = StripeProvider(s)
    sent: list[dict[str, Any]] = []

    async def create_async(params: dict[str, Any]) -> SimpleNamespace:
        sent.append(params)
        return SimpleNamespace(id="cs_1", url="https://checkout.stripe.test/cs_1")

    monkeypatch.setattr(provider._client.v1.checkout.sessions, "create_async", create_async)
    available = plans(s)

    started = await provider.start(checkout("pass"), available["pass"], None)
    assert (started.provider_ref, started.redirect_url) == (
        "cs_1",
        "https://checkout.stripe.test/cs_1",
    )
    await provider.start(checkout("monthly"), available["monthly"], STARTS_AT)

    one_time, monthly = sent
    assert one_time["mode"] == "payment"
    assert one_time["client_reference_id"] == str(CHECKOUT_ID)
    assert one_time["line_items"][0]["price_data"]["unit_amount"] == s.pass_price_cents
    assert "subscription_data" not in one_time
    assert monthly["mode"] == "subscription"
    assert monthly["line_items"][0]["price_data"]["unit_amount"] == s.monthly_price_cents
    assert monthly["line_items"][0]["price_data"]["recurring"] == {"interval": "month"}
    assert monthly["subscription_data"] == {
        "metadata": {"checkout_id": str(CHECKOUT_ID)},
        "trial_end": int(STARTS_AT.timestamp()),
    }


async def test_stripe_cancel_keeps_paid_period(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = StripeProvider(settings())
    calls: list[tuple[str, dict[str, Any]]] = []

    async def update_async(sub_id: str, params: dict[str, Any]) -> None:
        calls.append((sub_id, params))

    monkeypatch.setattr(provider._client.v1.subscriptions, "update_async", update_async)
    await provider.cancel("sub_1")
    assert calls == [("sub_1", {"cancel_at_period_end": True})]


@pytest.mark.parametrize(
    ("crypto", "pass_label", "monthly_label"),
    [
        ("off", "Card", "Card"),
        ("pass", "Card or USDC", "Card"),
        ("all", "Card or USDC", "Card or USDC"),
    ],
)
def test_stripe_labels_match_enabled_crypto(
    crypto: str, pass_label: str, monthly_label: str
) -> None:
    s = settings(stripe_crypto=crypto)
    provider = StripeProvider(s)
    assert provider.label(plans(s)["pass"]) == pass_label
    assert provider.label(plans(s)["monthly"]) == monthly_label


# ---- PayPal ----------------------------------------------------------------------


class PayPalAPI:
    """Just enough of PayPal's REST API for the adapter."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.verification = "SUCCESS"
        self.capture_status = 201

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/oauth2/token":
            return httpx.Response(200, json={"access_token": "token"})
        assert request.headers["authorization"] == "Bearer token"
        self.calls.append((path, json.loads(request.content)))
        if path == "/v2/checkout/orders":
            links = [{"rel": "payer-action", "href": "https://paypal.test/pay"}]
            return httpx.Response(201, json={"id": "ORDER-1", "links": links})
        if path == "/v1/billing/subscriptions":
            links = [{"rel": "approve", "href": "https://paypal.test/approve"}]
            return httpx.Response(201, json={"id": "I-SUB1", "links": links})
        if path.endswith("/capture"):
            return httpx.Response(self.capture_status, json={})
        if path.endswith("/cancel"):
            return httpx.Response(204)
        if path == "/v1/notifications/verify-webhook-signature":
            return httpx.Response(200, json={"verification_status": self.verification})
        return httpx.Response(404)


@pytest.fixture
def paypal_api() -> PayPalAPI:
    return PayPalAPI()


def paypal(api: PayPalAPI, **overrides: Any) -> PayPalProvider:
    return PayPalProvider(settings(**overrides), transport=httpx.MockTransport(api))


def paypal_event(kind: str, resource: dict[str, Any]) -> bytes:
    return json.dumps({"id": "WH-EVT", "event_type": kind, "resource": resource}).encode()


async def test_paypal_pass_order(paypal_api: PayPalAPI) -> None:
    s = settings()
    started = await paypal(paypal_api).start(checkout("pass"), plans(s)["pass"], None)
    assert (started.provider_ref, started.redirect_url) == ("ORDER-1", "https://paypal.test/pay")
    [(path, body)] = paypal_api.calls
    assert path == "/v2/checkout/orders"
    unit = body["purchase_units"][0]
    assert unit["custom_id"] == str(CHECKOUT_ID)
    assert unit["amount"] == {"currency_code": "USD", "value": f"{s.pass_price_cents / 100:.2f}"}


async def test_paypal_monthly_subscription(paypal_api: PayPalAPI) -> None:
    s = settings()
    started = await paypal(paypal_api).start(checkout("monthly"), plans(s)["monthly"], STARTS_AT)
    assert (started.provider_ref, started.redirect_url) == ("I-SUB1", "https://paypal.test/approve")
    [(path, body)] = paypal_api.calls
    assert path == "/v1/billing/subscriptions"
    assert body["plan_id"] == "P-MONTHLY"
    assert body["custom_id"] == str(CHECKOUT_ID)
    assert body["start_time"] == STARTS_AT.isoformat()
    [cycle] = body["plan"]["billing_cycles"]
    assert cycle["pricing_scheme"]["fixed_price"]["value"] == f"{s.monthly_price_cents / 100:.2f}"


def test_paypal_monthly_needs_a_plan_id(paypal_api: PayPalAPI) -> None:
    s = settings(paypal_monthly_plan_id="")
    provider = paypal(paypal_api, paypal_monthly_plan_id="")
    assert provider.supports(plans(s)["pass"])
    assert not provider.supports(plans(s)["monthly"])


async def test_paypal_cancel(paypal_api: PayPalAPI) -> None:
    await paypal(paypal_api).cancel("I-SUB1")
    assert paypal_api.calls == [
        ("/v1/billing/subscriptions/I-SUB1/cancel", {"reason": "Canceled by the customer"})
    ]


@pytest.mark.parametrize(
    ("kind", "resource", "expected"),
    [
        (
            "PAYMENT.CAPTURE.COMPLETED",
            {
                "id": "CAP-1",
                "amount": {"value": "20.00", "currency_code": "USD"},
                "supplementary_data": {"related_ids": {"order_id": "ORDER-1"}},
            },
            [Paid(checkout_ref="ORDER-1", payment_ref="CAP-1", amount_cents=2000, currency="USD")],
        ),
        (
            "BILLING.SUBSCRIPTION.ACTIVATED",
            {"id": "I-SUB1"},
            [Subscribed(checkout_ref="I-SUB1", subscription_ref="I-SUB1")],
        ),
        (
            "PAYMENT.SALE.COMPLETED",
            {
                "id": "SALE-1",
                "billing_agreement_id": "I-SUB1",
                "amount": {"total": "15.00", "currency": "USD"},
            },
            [Paid(checkout_ref="I-SUB1", payment_ref="SALE-1", amount_cents=1500, currency="USD")],
        ),
        ("BILLING.SUBSCRIPTION.CANCELLED", {"id": "I-SUB1"}, [Ended(checkout_ref="I-SUB1")]),
        ("BILLING.SUBSCRIPTION.EXPIRED", {"id": "I-SUB1"}, [Ended(checkout_ref="I-SUB1")]),
        ("CUSTOMER.DISPUTE.CREATED", {"id": "PP-D-1"}, []),
    ],
)
async def test_paypal_webhook_events(
    paypal_api: PayPalAPI, kind: str, resource: dict[str, Any], expected: list[Any]
) -> None:
    events = await paypal(paypal_api).parse_webhook(paypal_event(kind, resource), {})
    assert events == expected
    assert paypal_api.calls[0][1]["webhook_id"] == "WH-1"


@pytest.mark.parametrize("capture_status", [201, 422])  # 422: already captured on a retry
async def test_paypal_approved_order_is_captured(
    paypal_api: PayPalAPI, capture_status: int
) -> None:
    paypal_api.capture_status = capture_status
    body = paypal_event("CHECKOUT.ORDER.APPROVED", {"id": "ORDER-1"})
    assert await paypal(paypal_api).parse_webhook(body, {}) == []
    assert paypal_api.calls[-1][0] == "/v2/checkout/orders/ORDER-1/capture"


async def test_paypal_rejects_unverified_webhook(paypal_api: PayPalAPI) -> None:
    paypal_api.verification = "FAILURE"
    with pytest.raises(InvalidWebhook):
        await paypal(paypal_api).parse_webhook(paypal_event("PAYMENT.SALE.COMPLETED", {}), {})
