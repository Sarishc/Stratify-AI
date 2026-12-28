"""Plans and entitlements: the single source for limits and list prices.

Prices are hypotheses (docs/market-readiness/PRICING_STRATEGY.md). Reaching a limit blocks
new uploads; it never creates a surprise charge.
"""
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Organization, UsageRecord

TRIAL_DAYS = 14


@dataclass(frozen=True)
class Plan:
    id: str
    name: str
    monthly_usd: int | None
    annual_usd: int | None
    documents: int
    seats: int
    integrations: bool  # REST API keys, webhooks and accounting connections


PLANS = {p.id: p for p in (
    Plan("free", "Free", 0, 0, 25, 2, False),
    Plan("starter", "Starter", 59, 590, 200, 3, False),
    Plan("growth", "Growth", 199, 1990, 1000, 10, True),
    Plan("business", "Business", 599, 5990, 5000, 50, True),
)}
TRIAL = Plan("trial", "Growth trial", 0, 0, 100, 10, True)


def effective_plan(org: Organization, now: datetime | None = None) -> Plan:
    now = now or datetime.now(UTC)
    # past_due keeps access while Stripe retries the card; Stripe then moves it to unpaid or canceled.
    if org.subscription_status in ("active", "trialing", "past_due"):
        return PLANS.get(org.plan, PLANS["free"])
    if org.trial_ends_at and org.trial_ends_at > now:
        return TRIAL
    return PLANS["free"]


def month_start(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def documents_used(db: Session, org: Organization) -> int:
    """Documents accepted this calendar month (UTC). Deleting a document does not give it back."""
    return db.scalar(select(func.count()).select_from(UsageRecord).where(
        UsageRecord.org_id == org.id, UsageRecord.created_at >= month_start())) or 0


def price_ids() -> dict[str, tuple[str, str]]:
    """Configured Stripe price id -> (plan, interval)."""
    s = get_settings()
    return {price: (plan, interval)
            for plan in ("starter", "growth", "business") for interval in ("monthly", "annual")
            if (price := getattr(s, f"stripe_price_{plan}_{interval}"))}
