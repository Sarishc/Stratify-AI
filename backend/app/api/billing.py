"""Plans, Stripe checkout and portal, and the Stripe webhook."""
import json
from datetime import datetime
from typing import Annotated, Literal

import stripe
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import Db, Owner, Viewer
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import log
from app.core.redis import rate_limit
from app.models import BillingEvent, Organization
from app.services.billing import LIVE, apply_subscription, client, refresh
from app.services.billing import call as _call
from app.services.ledgers import PROVIDERS
from app.services.plans import PLANS, TRIAL_DAYS, documents_used, effective_plan, price_ids

router = APIRouter(tags=["Billing"])


class PlanInfo(BaseModel):
    id: str
    name: str
    monthly_usd: int
    annual_usd: int
    documents: int
    seats: int
    integrations: bool


class PlansOut(BaseModel):
    plans: list[PlanInfo]
    trial_days: int
    accounting: list[str]  # connections this installation really offers


class BillingOut(BaseModel):
    configured: bool
    test_mode: bool
    plan: str
    plan_name: str
    subscription_status: str
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    has_customer: bool
    documents_used: int
    documents_limit: int


class CheckoutIn(BaseModel):
    plan: Literal["starter", "growth", "business"]
    interval: Literal["monthly", "annual"]


class Redirect(BaseModel):
    url: str


@router.get("/plans")
def plans() -> PlansOut:
    return PlansOut(plans=[PlanInfo.model_validate(p, from_attributes=True) for p in PLANS.values()], trial_days=TRIAL_DAYS,
                    accounting=[p.label for p in PROVIDERS.values() if p.credentials])


@router.get("/billing")
def billing(p: Viewer, db: Db) -> BillingOut:
    s, org, plan = get_settings(), p.org, effective_plan(p.org)
    return BillingOut(
        configured=bool(s.stripe_secret_key), test_mode=bool(s.stripe_secret_key) and not s.stripe_allow_live,
        plan=plan.id, plan_name=plan.name, subscription_status=org.subscription_status, trial_ends_at=org.trial_ends_at,
        current_period_end=org.current_period_end, cancel_at_period_end=org.cancel_at_period_end,
        has_customer=bool(org.stripe_customer_id), documents_used=documents_used(db, org), documents_limit=plan.documents)


@router.post("/billing/checkout")
def checkout(body: CheckoutIn, p: Owner, db: Db) -> Redirect:
    """Start a subscription. The plan changes only when Stripe confirms payment by webhook."""
    c = client()
    price = next((k for k, v in price_ids().items() if v == (body.plan, body.interval)), None)
    if price is None:
        raise AppError(503, "billing_unavailable", "This plan cannot be bought online yet. Contact us.")
    org = db.scalar(select(Organization).where(Organization.id == p.org.id).with_for_update())
    if org.subscription_status in LIVE:
        raise AppError(409, "already_subscribed", "You already have a subscription. Choose “Manage subscription” to change it.")
    if not org.stripe_customer_id:
        customer = _call(c.v1.customers.create, params={"email": p.user.email, "name": org.name, "metadata": {"org_id": str(org.id)}},
                         options={"idempotency_key": f"customer-{org.id}"})
        org.stripe_customer_id = customer.id
        db.commit()
    else:
        # A confirmation may be late or lost, and an older checkout may still be open in another tab. Either way,
        # nobody should end up paying for two subscriptions.
        refresh(db, org, c)
        db.commit()
        if org.subscription_status in LIVE:
            raise AppError(409, "already_subscribed", "You already have a subscription. Choose “Manage subscription” to change it.")
        for old in _call(c.v1.checkout.sessions.list, params={"customer": org.stripe_customer_id, "status": "open", "limit": 20}).data:
            _call(c.v1.checkout.sessions.expire, old.id)
    base = get_settings().app_url.rstrip("/")
    session = _call(c.v1.checkout.sessions.create, params={
        "mode": "subscription", "customer": org.stripe_customer_id, "client_reference_id": str(org.id),
        "line_items": [{"price": price, "quantity": 1}], "subscription_data": {"metadata": {"org_id": str(org.id)}},
        "success_url": f"{base}/app/settings/billing?checkout=success", "cancel_url": f"{base}/app/settings/billing?checkout=cancelled"})
    p.audit(db, "billing.checkout_started", plan=body.plan, interval=body.interval)
    db.commit()
    return Redirect(url=session.url)


@router.post("/billing/portal")
def portal(p: Owner) -> Redirect:
    """Stripe's page for upgrades, downgrades, cancellation, cards and invoices."""
    if not p.org.stripe_customer_id:
        raise AppError(409, "no_customer", "There is no subscription to manage yet.")
    params = {"customer": p.org.stripe_customer_id, "return_url": f"{get_settings().app_url.rstrip('/')}/app/settings/billing"}
    if get_settings().stripe_portal_configuration:
        params["configuration"] = get_settings().stripe_portal_configuration
    session = _call(client().v1.billing_portal.sessions.create, params=params)
    return Redirect(url=session.url)


@router.post("/billing/refresh", status_code=204)
def refresh_subscription(p: Owner, db: Db) -> None:
    """Ask Stripe for the current subscription, for the moment after paying when its message has not arrived yet."""
    if p.org.stripe_customer_id:
        rate_limit("billing_refresh", str(p.org.id), 10, 60)
        refresh(db, db.get(Organization, p.org.id, with_for_update=True), client())
        db.commit()


async def raw_body(request: Request) -> bytes:
    return await request.body()  # the signature covers the exact bytes


@router.post("/billing/webhook", include_in_schema=False)
def webhook(request: Request, body: Annotated[bytes, Depends(raw_body)], db: Db) -> dict:
    secret = get_settings().stripe_webhook_secret
    if not secret:
        raise AppError(503, "billing_unavailable", "Billing is not configured.")
    try:
        stripe.Webhook.construct_event(body, request.headers.get("stripe-signature", ""), secret.get_secret_value())
        event = json.loads(body)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise AppError(400, "invalid_signature", "Invalid signature.") from exc
    if event["livemode"] and not get_settings().stripe_allow_live:
        raise AppError(400, "live_event", "Live events are refused in test mode.")
    # Recording the id and applying the change commit together, so a replay does nothing and a crash is retried.
    fresh = db.scalar(insert(BillingEvent).values(stripe_event_id=event["id"], type=event["type"])
                      .on_conflict_do_nothing().returning(BillingEvent.stripe_event_id)) is not None
    if fresh and event["type"].startswith("customer.subscription."):
        apply_subscription(db, event["type"], event["data"]["object"], event["created"])
    db.commit()
    log.info("stripe_event", type=event["type"], duplicate=not fresh)
    return {"received": True}
