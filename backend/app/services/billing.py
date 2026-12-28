"""Subscriptions as Stripe reports them. Stripe is the record; the columns on Organization are a copy.

The copy is kept by signed messages from Stripe (the webhook), and corrected by asking Stripe directly: after
checkout, before a new checkout, and several times a day in case a message was lost.
"""
import uuid
from datetime import UTC, datetime

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal, set_tenant
from app.core.errors import AppError
from app.core.logging import log
from app.models import Organization
from app.services import audit
from app.services.plans import PLANS, price_ids

LIVE = ("active", "trialing", "past_due", "unpaid", "incomplete")


def client() -> stripe.StripeClient:
    s = get_settings()
    if not s.stripe_secret_key:
        raise AppError(503, "billing_unavailable", "Online payment is not set up on this installation. Contact us to change plan.")
    return stripe.StripeClient(s.stripe_secret_key.get_secret_value(), max_network_retries=2,
                               base_addresses={"api": s.stripe_api_url} if s.stripe_api_url else None)


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except stripe.StripeError as exc:
        log.error("stripe_error", error_type=type(exc).__name__, request_id=exc.request_id, code=exc.code)
        raise AppError(502, "billing_error", "The payment provider could not complete this. Nothing was charged. "
                       "Please try again.") from exc


def apply_subscription(db: Session, kind: str, sub: dict, created: int) -> None:
    """Take over the state in one webhook message."""
    org = db.scalar(select(Organization).where(Organization.stripe_customer_id == sub["customer"]).with_for_update())
    if org is None:
        try:
            org = db.get(Organization, uuid.UUID((sub.get("metadata") or {})["org_id"]), with_for_update=True)
        except (KeyError, ValueError):
            org = None
        if org is None or org.stripe_customer_id:  # never move an organization to another customer
            log.error("stripe_unknown_customer", subscription=sub["id"])
            return
        org.stripe_customer_id = sub["customer"]
    if org.stripe_subscription_id not in (None, sub["id"]) and org.subscription_status in LIVE and \
            (kind.endswith("deleted") or sub["status"] not in LIVE):
        return  # an old subscription ending must not switch off the current one
    if org.stripe_event_at and created < org.stripe_event_at and org.stripe_subscription_id == sub["id"]:
        return  # Stripe does not guarantee order
    _copy(db, org, sub, "canceled" if kind.endswith("deleted") else sub["status"])
    org.stripe_event_at = created


def refresh(db: Session, org: Organization, c: stripe.StripeClient) -> None:
    """Take over what Stripe says now. The caller holds the lock on the organization and commits."""
    subs = [s.to_dict() for s in call(c.v1.subscriptions.list, params={
        "customer": org.stripe_customer_id, "status": "all", "limit": 20}).data]
    live = [s for s in subs if s["status"] in LIVE]
    if len(live) > 1:
        # Someone may be paying twice. A person has to look, because the fix can be a refund.
        log.error("stripe_two_subscriptions", org_id=str(org.id), subscriptions=[s["id"] for s in live])
    # The one that gives access wins, then the newest.
    best = min(live or subs, key=lambda s: (LIVE.index(s["status"]) if s["status"] in LIVE else 9, -s["created"]), default=None)
    if best:
        _copy(db, org, best, best["status"])


def _copy(db: Session, org: Organization, sub: dict, status: str) -> None:
    item = sub["items"]["data"][0]
    known = price_ids().get(item["price"]["id"])
    if known is None:
        # Fail loudly: Stripe retries, so fixing the configuration also fixes the customer.
        log.error("stripe_unknown_price", subscription=sub["id"], price=item["price"]["id"])
        raise AppError(500, "unknown_price", "Unknown price.")
    before = (org.plan, org.subscription_status)
    org.plan, org.subscription_status, org.stripe_subscription_id = known[0], status, sub["id"]
    end = item.get("current_period_end") or sub.get("current_period_end")
    org.current_period_end = datetime.fromtimestamp(end, UTC) if end else None
    org.cancel_at_period_end = bool(sub.get("cancel_at_period_end") or sub.get("cancel_at"))
    if before != (org.plan, org.subscription_status):
        set_tenant(db, org.id)
        audit.record(db, org.id, "billing.subscription_changed", actor_label="Stripe", plan=org.plan,
                     status=org.subscription_status, previous_plan=before[0], previous_status=before[1])


def refresh_all() -> None:
    if not get_settings().stripe_secret_key:
        return
    c = client()
    with SessionLocal() as db:
        ids = list(db.scalars(select(Organization.id).where(Organization.stripe_customer_id.is_not(None))))
    for org_id in ids:
        with SessionLocal() as db:
            try:
                org = db.get(Organization, org_id, with_for_update=True)
                if org is None:
                    continue
                before = (org.plan, org.subscription_status)
                refresh(db, org, c)
                changed = before != (org.plan, org.subscription_status)
                db.commit()
                if changed:  # a message from Stripe was lost
                    log.error("subscription_corrected", org_id=str(org_id))
            except AppError:
                log.error("subscription_check_failed", org_id=str(org_id))


def set_up(c: stripe.StripeClient) -> dict[str, str]:
    """Create the products, prices and customer portal for our plans, once. Returns the settings to put in .env."""
    out, listed = {}, []
    have = {p.lookup_key: p for p in call(c.v1.prices.list, params={"lookup_keys": [
        f"stratify_{plan}_{every}" for plan in PLANS for every in ("monthly", "annual")], "limit": 100}).data}
    for plan in PLANS.values():
        if not plan.monthly_usd:
            continue
        product, ids = None, []
        for every, interval, usd in (("monthly", "month", plan.monthly_usd), ("annual", "year", plan.annual_usd)):
            key = f"stratify_{plan.id}_{every}"
            price = have.get(key)
            if price and (price.unit_amount, price.currency) != (usd * 100, "usd"):
                raise SystemExit(f"{key} already exists in Stripe with another amount. Existing customers may be paying it, "
                                 "so change it there by hand.")
            if price is None:
                product = product or call(c.v1.products.create, params={"name": f"Stratify AI {plan.name}", "metadata": {"plan": plan.id}},
                                          options={"idempotency_key": f"product-{plan.id}"}).id
                price = call(c.v1.prices.create, params={"product": product, "currency": "usd", "unit_amount": usd * 100,
                                                         "recurring": {"interval": interval}, "lookup_key": key})
            product = price.product
            ids.append(price.id)
            out[f"STRIPE_PRICE_{plan.id}_{every}".upper()] = price.id
        listed.append({"product": product, "prices": ids})
    portal = next((p for p in call(c.v1.billing_portal.configurations.list, params={"active": True, "limit": 100}).data
                   if (p.metadata or {}).get("app") == "stratify"), None)
    if portal is None:
        portal = call(c.v1.billing_portal.configurations.create, params={
            "metadata": {"app": "stratify"}, "business_profile": {"headline": "Your Stratify AI subscription"},
            "features": {
                "invoice_history": {"enabled": True}, "payment_method_update": {"enabled": True},
                "customer_update": {"enabled": True, "allowed_updates": ["email", "address", "tax_id"]},
                "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
                # A larger plan starts, and is paid, at once. A smaller one starts when the paid period ends.
                "subscription_update": {
                    "enabled": True, "default_allowed_updates": ["price"], "products": listed, "proration_behavior": "always_invoice",
                    "schedule_at_period_end": {"conditions": [{"type": "decreasing_item_amount"}, {"type": "shortening_interval"}]}}}})
    out["STRIPE_PORTAL_CONFIGURATION"] = portal.id
    return out
