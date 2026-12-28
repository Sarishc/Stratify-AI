"""What an organization may spend on AI in a calendar month. The operator sets a ceiling; the organization can set less."""
import uuid
from decimal import Decimal

from sqlalchemy import case, func, update

from app.core.config import get_settings
from app.core.db import tenant_session
from app.models import Organization
from app.services.plans import month_start


def limit(org: Organization) -> Decimal:
    ceiling = Decimal(str(get_settings().ai_monthly_limit_usd))
    return ceiling if org.ai_monthly_limit_usd is None else min(ceiling, org.ai_monthly_limit_usd)


def spent(org: Organization) -> Decimal:
    return org.ai_spent_usd if org.ai_spent_month == month_start().date() else Decimal(0)


class Allowance:
    """Each step is one statement of its own, so parallel workers cannot both take the last dollar. It is kept on the
    organization, so deleting documents does not give it back. A worker that dies leaves its share set aside: too
    little is spent then, never too much."""

    def __init__(self, org_id: uuid.UUID):
        self.org_id = org_id

    def reserve(self, usd: float) -> bool:
        return self._add(Decimal(str(round(usd, 6))), within_limit=True)

    def settle(self, reserved: float, actual: float) -> None:
        self._add(Decimal(str(round(actual, 6))) - Decimal(str(round(reserved, 6))), within_limit=False)

    def _add(self, usd: Decimal, *, within_limit: bool) -> bool:
        month = month_start().date()
        total = case((Organization.ai_spent_month == month, Organization.ai_spent_usd), else_=Decimal(0)) + usd
        ceiling = Decimal(str(get_settings().ai_monthly_limit_usd))
        change = update(Organization).where(Organization.id == self.org_id)
        if within_limit:
            change = change.where(total <= func.least(ceiling, func.coalesce(Organization.ai_monthly_limit_usd, ceiling)))
        with tenant_session(self.org_id) as db:
            done = db.execute(change.values(ai_spent_usd=func.greatest(total, 0), ai_spent_month=month).returning(Organization.id)).first()
            db.commit()
        return done is not None
