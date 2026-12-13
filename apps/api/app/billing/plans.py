from dataclasses import dataclass
from typing import Literal

from app.config import Settings

PlanId = Literal["pass", "monthly"]


@dataclass(frozen=True)
class Plan:
    id: PlanId
    name: str
    price_cents: int
    recurring: bool
    days: int  # Pro time granted per payment


def plans(settings: Settings) -> dict[PlanId, Plan]:
    return {
        # 31 days per monthly payment covers the longest month; renewals don't stack.
        "monthly": Plan("monthly", "Pro monthly", settings.monthly_price_cents, True, 31),
        "pass": Plan("pass", "Pro 30-day pass", settings.pass_price_cents, False, 30),
    }
