import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.models import Account
from app.billing.models import Checkout, Payment
from app.billing.plans import plans
from app.billing.providers import Ended, Event, Paid, Subscribed
from app.config import Settings

log = logging.getLogger("app.billing")


async def active_subscription(db: AsyncSession, account_id: uuid.UUID) -> Checkout | None:
    return await db.scalar(
        select(Checkout).where(
            Checkout.account_id == account_id,
            Checkout.subscription_ref.is_not(None),
            Checkout.canceled_at.is_(None),
        )
    )


async def apply_event(db: AsyncSession, settings: Settings, provider: str, event: Event) -> None:
    """Apply one verified webhook event. Safe to call again with the same event."""
    if event.checkout_id:
        checkout = await db.get(Checkout, event.checkout_id)
    else:
        checkout = await db.scalar(
            select(Checkout).where(
                Checkout.provider == provider, Checkout.provider_ref == event.checkout_ref
            )
        )
    if checkout is None or checkout.provider != provider:
        log.warning("webhook for unknown checkout", extra={"fields": {"event": repr(event)}})
        return

    match event:
        case Subscribed():
            checkout.subscription_ref = event.subscription_ref
        case Ended():
            checkout.canceled_at = checkout.canceled_at or datetime.now(UTC)
        case Paid():
            await _grant_pro(db, settings, checkout, event)
    await db.commit()


async def _grant_pro(db: AsyncSession, settings: Settings, checkout: Checkout, paid: Paid) -> None:
    inserted = await db.scalar(
        insert(Payment)
        .values(
            checkout_id=checkout.id,
            provider=checkout.provider,
            payment_ref=paid.payment_ref,
            amount_cents=paid.amount_cents,
            currency=paid.currency,
        )
        .on_conflict_do_nothing(index_elements=["provider", "payment_ref"])
        .returning(Payment.id)
    )
    if inserted is None:  # a webhook retry: this payment was already counted
        return

    plan = plans(settings)[checkout.plan]  # type: ignore[index]
    account = await db.scalar(
        select(Account).where(Account.id == checkout.account_id).with_for_update()
    )
    assert account is not None
    now = datetime.now(UTC)
    remaining = account.pro_until if account.pro_until and account.pro_until > now else now
    # A pass adds its days on top of any time left. A subscription charge keeps access
    # paid through the next renewal (subscriptions start after a running pass ends).
    account.pro_until = (
        max(remaining, now + timedelta(days=plan.days))
        if plan.recurring
        else remaining + timedelta(days=plan.days)
    )
