"""Payment provider adapters. An adapter only starts a hosted checkout, cancels a
subscription, and turns a verified webhook into events. Checkouts, the payment
ledger and Pro access are shared (service.py), so a new provider is one class here.

  stripe: Visa, Mastercard and other cards, Apple/Google Pay, and USDC stablecoins
          (see Settings.stripe_crypto). Stripe Checkout shows the methods the
          account has enabled; nothing here lists them.
  paypal: PayPal wallet via Orders v2 (pass) and Subscriptions v1 (monthly). Stripe
          offers PayPal only to EU/UK/CH businesses, so it is integrated directly.
"""

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

import httpx
import stripe

from app.billing.models import Checkout
from app.billing.plans import Plan
from app.config import Settings

CURRENCY = "USD"


class InvalidWebhook(Exception):
    pass


@dataclass(frozen=True)
class Started:
    provider_ref: str
    redirect_url: str


@dataclass(frozen=True, kw_only=True)
class Event:
    """Names its checkout by our id or by the provider's reference (Checkout.provider_ref)."""

    checkout_id: uuid.UUID | None = None
    checkout_ref: str | None = None


@dataclass(frozen=True, kw_only=True)
class Subscribed(Event):
    subscription_ref: str


@dataclass(frozen=True, kw_only=True)
class Paid(Event):
    payment_ref: str
    amount_cents: int
    currency: str


@dataclass(frozen=True, kw_only=True)
class Ended(Event):
    """The subscription will not renew (canceled at the provider, or payments stopped)."""


class PaymentProvider(Protocol):
    name: str

    def label(self, plan: Plan) -> str: ...

    def supports(self, plan: Plan) -> bool: ...

    async def start(self, checkout: Checkout, plan: Plan, starts_at: datetime | None) -> Started:
        """starts_at defers the first subscription charge (used when a pass is still running)."""
        ...

    async def cancel(self, subscription_ref: str) -> None: ...

    async def parse_webhook(self, body: bytes, headers: Mapping[str, str]) -> list[Event]:
        """Verify the signature, then return what happened. Raises InvalidWebhook."""
        ...


def _return_urls(settings: Settings) -> tuple[str, str]:
    base = f"{settings.public_url}/account?checkout="
    return base + "success", base + "cancelled"


class StripeProvider:
    name = "stripe"

    def __init__(self, settings: Settings) -> None:
        self._client = stripe.StripeClient(
            settings.stripe_secret_key.get_secret_value(), http_client=stripe.HTTPXClient()
        )
        self._webhook_secret = settings.stripe_webhook_secret.get_secret_value()
        self._crypto = settings.stripe_crypto
        self._success_url, self._cancel_url = _return_urls(settings)

    def label(self, plan: Plan) -> str:
        crypto = self._crypto == "all" or (self._crypto == "pass" and not plan.recurring)
        return "Card or USDC" if crypto else "Card"

    def supports(self, plan: Plan) -> bool:
        return True

    async def start(self, checkout: Checkout, plan: Plan, starts_at: datetime | None) -> Started:
        price: dict[str, Any] = {
            "currency": CURRENCY.lower(),
            "unit_amount": plan.price_cents,
            "product_data": {"name": plan.name},
        }
        params: dict[str, Any] = {
            "mode": "payment",
            "client_reference_id": str(checkout.id),
            "success_url": self._success_url,
            "cancel_url": self._cancel_url,
        }
        if plan.recurring:
            price["recurring"] = {"interval": "month"}
            # Stored on the subscription and copied to each invoice; webhooks use it.
            subscription: dict[str, Any] = {"metadata": {"checkout_id": str(checkout.id)}}
            if starts_at:
                subscription["trial_end"] = int(starts_at.timestamp())
            params.update(mode="subscription", subscription_data=subscription)
        params["line_items"] = [{"quantity": 1, "price_data": price}]
        session = await self._client.v1.checkout.sessions.create_async(params=params)  # type: ignore[arg-type]
        assert session.url is not None
        return Started(session.id, session.url)

    async def cancel(self, subscription_ref: str) -> None:
        # Stops renewal; the period already paid for runs out normally.
        await self._client.v1.subscriptions.update_async(
            subscription_ref, params={"cancel_at_period_end": True}
        )

    async def parse_webhook(self, body: bytes, headers: Mapping[str, str]) -> list[Event]:
        try:
            event = self._client.construct_event(
                body, headers.get("stripe-signature"), self._webhook_secret
            )
        except (ValueError, stripe.SignatureVerificationError) as exc:
            raise InvalidWebhook from exc
        obj = event.data.object.to_dict()

        if event.type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            checkout_id = uuid.UUID(obj["client_reference_id"])
            if obj["mode"] == "subscription":
                return [Subscribed(checkout_id=checkout_id, subscription_ref=obj["subscription"])]
            # Cards pay at once; USDC and other delayed methods arrive as async_payment_succeeded.
            if obj["payment_status"] == "paid":
                return [
                    Paid(
                        checkout_id=checkout_id,
                        payment_ref=obj["id"],
                        amount_cents=obj["amount_total"],
                        currency=obj["currency"].upper(),
                    )
                ]
        elif event.type == "invoice.paid" and obj["amount_paid"] > 0:  # skips $0 trial invoices
            details = (obj.get("parent") or {}).get("subscription_details") or {}
            if ref := (details.get("metadata") or {}).get("checkout_id"):
                return [
                    Paid(
                        checkout_id=uuid.UUID(ref),
                        payment_ref=obj["id"],
                        amount_cents=obj["amount_paid"],
                        currency=obj["currency"].upper(),
                    )
                ]
        elif event.type == "customer.subscription.deleted":
            if ref := (obj.get("metadata") or {}).get("checkout_id"):
                return [Ended(checkout_id=uuid.UUID(ref))]
        return []


class PayPalProvider:
    """Every PayPal webhook names the checkout by provider_ref: the order id for a
    pass, the subscription id for monthly."""

    name = "paypal"

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=settings.paypal_api_base, timeout=20, transport=transport
        )
        self._auth = (settings.paypal_client_id, settings.paypal_client_secret.get_secret_value())
        self._webhook_id = settings.paypal_webhook_id
        self._monthly_plan_id = settings.paypal_monthly_plan_id
        self._success_url, self._cancel_url = _return_urls(settings)

    def label(self, plan: Plan) -> str:
        return "PayPal"

    def supports(self, plan: Plan) -> bool:
        return not plan.recurring or bool(self._monthly_plan_id)

    async def _call(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        token = await self._http.post(
            "/v1/oauth2/token", data={"grant_type": "client_credentials"}, auth=self._auth
        )
        token.raise_for_status()
        response = await self._http.post(
            path,
            json=body or {},
            headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json() if response.content else {}
        return result

    async def start(self, checkout: Checkout, plan: Plan, starts_at: datetime | None) -> Started:
        amount = {"currency_code": CURRENCY, "value": f"{plan.price_cents / 100:.2f}"}
        if plan.recurring:
            body: dict[str, Any] = {
                "plan_id": self._monthly_plan_id,
                "custom_id": str(checkout.id),
                # The plan's price is overridden here so the price lives only in Settings.
                "plan": {
                    "billing_cycles": [
                        {
                            "sequence": 1,
                            "total_cycles": 0,
                            "pricing_scheme": {"fixed_price": amount},
                        }
                    ]
                },
                "application_context": {
                    "return_url": self._success_url,
                    "cancel_url": self._cancel_url,
                    "user_action": "SUBSCRIBE_NOW",
                },
            }
            if starts_at:
                body["start_time"] = starts_at.isoformat()
            created, rel = await self._call("/v1/billing/subscriptions", body), "approve"
        else:
            created = await self._call(
                "/v2/checkout/orders",
                {
                    "intent": "CAPTURE",
                    "purchase_units": [
                        {"custom_id": str(checkout.id), "description": plan.name, "amount": amount}
                    ],
                    "payment_source": {
                        "paypal": {
                            "experience_context": {
                                "return_url": self._success_url,
                                "cancel_url": self._cancel_url,
                                "user_action": "PAY_NOW",
                            }
                        }
                    },
                },
            )
            rel = "payer-action"
        url = next(link["href"] for link in created["links"] if link["rel"] == rel)
        return Started(created["id"], url)

    async def cancel(self, subscription_ref: str) -> None:
        await self._call(
            f"/v1/billing/subscriptions/{subscription_ref}/cancel",
            {"reason": "Canceled by the customer"},
        )

    async def parse_webhook(self, body: bytes, headers: Mapping[str, str]) -> list[Event]:
        event = json.loads(body)
        verification = await self._call(
            "/v1/notifications/verify-webhook-signature",
            {
                "auth_algo": headers.get("paypal-auth-algo"),
                "cert_url": headers.get("paypal-cert-url"),
                "transmission_id": headers.get("paypal-transmission-id"),
                "transmission_sig": headers.get("paypal-transmission-sig"),
                "transmission_time": headers.get("paypal-transmission-time"),
                "webhook_id": self._webhook_id,
                "webhook_event": event,
            },
        )
        if verification.get("verification_status") != "SUCCESS":
            raise InvalidWebhook

        resource, kind = event["resource"], event["event_type"]
        match kind:
            case "CHECKOUT.ORDER.APPROVED":
                # Buyer approved the pass; take the money. PAYMENT.CAPTURE.COMPLETED follows.
                try:
                    await self._call(f"/v2/checkout/orders/{resource['id']}/capture")
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 422:  # 422 = already captured (a retry)
                        raise
            case "PAYMENT.CAPTURE.COMPLETED":  # pass paid
                order_id = resource["supplementary_data"]["related_ids"]["order_id"]
                return [
                    Paid(
                        checkout_ref=order_id,
                        payment_ref=resource["id"],
                        amount_cents=_cents(resource["amount"]["value"]),
                        currency=resource["amount"]["currency_code"],
                    )
                ]
            case "BILLING.SUBSCRIPTION.ACTIVATED":
                return [Subscribed(checkout_ref=resource["id"], subscription_ref=resource["id"])]
            case "PAYMENT.SALE.COMPLETED":  # a subscription charge, first or renewal
                return [
                    Paid(
                        checkout_ref=resource["billing_agreement_id"],
                        payment_ref=resource["id"],
                        amount_cents=_cents(resource["amount"]["total"]),
                        currency=resource["amount"]["currency"],
                    )
                ]
            case "BILLING.SUBSCRIPTION.CANCELLED" | "BILLING.SUBSCRIPTION.EXPIRED":
                return [Ended(checkout_ref=resource["id"])]
        return []


def _cents(value: str) -> int:
    return round(float(value) * 100)


def configured_providers(settings: Settings) -> dict[str, PaymentProvider]:
    providers: dict[str, PaymentProvider] = {}
    if settings.stripe_secret_key.get_secret_value():
        providers["stripe"] = StripeProvider(settings)
    if settings.paypal_client_id:
        providers["paypal"] = PayPalProvider(settings)
    return providers
