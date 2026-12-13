import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Checkout(Base):
    """A purchase started with one provider: a 30-day pass or a monthly subscription."""

    __tablename__ = "checkouts"
    __table_args__ = (UniqueConstraint("provider", "provider_ref"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    plan: Mapped[str] = mapped_column(String(20))  # pass | monthly
    provider: Mapped[str] = mapped_column(String(20))
    # Stripe Checkout Session id, or PayPal order id (pass) / subscription id (monthly).
    provider_ref: Mapped[str | None] = mapped_column(String(255))
    # Monthly only. Set once the buyer completes checkout; renews until canceled_at is set.
    subscription_ref: Mapped[str | None] = mapped_column(String(255))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Payment(Base):
    """Money received: one row per provider payment, so webhook retries and
    renewals each count exactly once."""

    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "payment_ref"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    checkout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("checkouts.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    payment_ref: Mapped[str] = mapped_column(String(255))
    amount_cents: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
