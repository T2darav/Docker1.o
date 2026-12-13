from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.accounts.dependencies import CurrentAccount
from app.billing.models import Checkout
from app.billing.plans import PlanId, plans
from app.billing.providers import InvalidWebhook, PaymentProvider, configured_providers
from app.billing.service import active_subscription, apply_event
from app.deps import DbSession, SettingsDep

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

# Stripe requires a deferred first charge (trial_end) to be at least 48 hours away.
MIN_DEFERRED_START = timedelta(days=2)


def get_providers(settings: SettingsDep) -> dict[str, PaymentProvider]:
    return configured_providers(settings)


Providers = Annotated[dict[str, PaymentProvider], Depends(get_providers)]


class PaymentMethod(BaseModel):
    provider: str
    label: str


class PlanOut(BaseModel):
    id: PlanId
    name: str
    price_cents: int
    recurring: bool
    days: int
    payment_methods: list[PaymentMethod]


class PricingOut(BaseModel):
    currency: str
    agent_runs_per_day: dict[str, int]
    plans: list[PlanOut]
    # A subscription bought with more pass time left than this starts billing when the pass ends.
    deferred_start_min_days: int


class CheckoutRequest(BaseModel):
    plan: PlanId
    provider: str


class CheckoutOut(BaseModel):
    redirect_url: str


class SubscriptionOut(BaseModel):
    provider: str
    renews: bool


@router.get("/pricing")
async def pricing(settings: SettingsDep, providers: Providers) -> PricingOut:
    """Everything the pricing page shows comes from Settings, so copy can't drift from billing."""
    return PricingOut(
        currency="USD",
        agent_runs_per_day={
            "free": settings.agent_runs_per_day_free,
            "pro": settings.agent_runs_per_day_pro,
        },
        plans=[
            PlanOut(
                id=plan.id,
                name=plan.name,
                price_cents=plan.price_cents,
                recurring=plan.recurring,
                days=plan.days,
                payment_methods=[
                    PaymentMethod(provider=p.name, label=p.label(plan))
                    for p in providers.values()
                    if p.supports(plan)
                ],
            )
            for plan in plans(settings).values()
        ],
        deferred_start_min_days=MIN_DEFERRED_START.days,
    )


@router.post("/checkout")
async def start_checkout(
    body: CheckoutRequest,
    account: CurrentAccount,
    db: DbSession,
    settings: SettingsDep,
    providers: Providers,
) -> CheckoutOut:
    plan = plans(settings)[body.plan]
    provider = providers.get(body.provider)
    if provider is None or not provider.supports(plan):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment method not available.")
    if await active_subscription(db, account.id):
        # Prevents double billing, and a pass bought now would be absorbed by renewals.
        raise HTTPException(status.HTTP_409_CONFLICT, "Your subscription already includes Pro.")

    starts_at = None
    if plan.recurring and account.pro_until:
        if account.pro_until - datetime.now(UTC) > MIN_DEFERRED_START:
            starts_at = account.pro_until  # don't bill for days the pass already covers

    checkout = Checkout(account_id=account.id, plan=plan.id, provider=provider.name)
    db.add(checkout)
    await db.flush()
    started = await provider.start(checkout, plan, starts_at)
    checkout.provider_ref = started.provider_ref
    await db.commit()
    return CheckoutOut(redirect_url=started.redirect_url)


@router.get("/subscription")
async def get_subscription(account: CurrentAccount, db: DbSession) -> SubscriptionOut | None:
    checkout = await active_subscription(db, account.id)
    return SubscriptionOut(provider=checkout.provider, renews=True) if checkout else None


@router.post("/subscription/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_subscription(account: CurrentAccount, db: DbSession, providers: Providers) -> None:
    """One click, no retention maze. Pro stays on until the paid period ends."""
    checkout = await active_subscription(db, account.id)
    if checkout is None or checkout.subscription_ref is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active subscription.")
    provider = providers.get(checkout.provider)
    if provider is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Billing is unavailable.")
    await provider.cancel(checkout.subscription_ref)
    checkout.canceled_at = datetime.now(UTC)
    await db.commit()


@router.post("/webhooks/{provider_name}", status_code=status.HTTP_204_NO_CONTENT)
async def webhook(
    provider_name: str,
    request: Request,
    db: DbSession,
    settings: SettingsDep,
    providers: Providers,
) -> None:
    provider = providers.get(provider_name)
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        events = await provider.parse_webhook(await request.body(), request.headers)
    except InvalidWebhook:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature.") from None
    for event in events:
        await apply_event(db, settings, provider.name, event)
