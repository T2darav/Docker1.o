"""agent runs and billing

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12

Expand-only: new tables and a nullable column, so the release before this one keeps
working against the migrated schema during a canary.
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _created_at() -> sa.Column[datetime]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.add_column("accounts", sa.Column("pro_until", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("output", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        _created_at(),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_runs_account_id", "agent_runs", ["account_id"])

    op.create_table(
        "checkouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("plan", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_ref", sa.String(length=255), nullable=True),
        sa.Column("subscription_ref", sa.String(length=255), nullable=True),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        sa.UniqueConstraint("provider", "provider_ref"),
    )
    op.create_index("ix_checkouts_account_id", "checkouts", ["account_id"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("checkout_id", sa.Uuid(), sa.ForeignKey("checkouts.id"), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("payment_ref", sa.String(length=255), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        _created_at(),
        sa.UniqueConstraint("provider", "payment_ref"),
    )
    op.create_index("ix_payments_checkout_id", "payments", ["checkout_id"])


def downgrade() -> None:
    op.drop_table("payments")
    op.drop_table("checkouts")
    op.drop_table("agent_runs")
    op.drop_column("accounts", "pro_until")
