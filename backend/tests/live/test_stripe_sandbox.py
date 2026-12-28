"""The whole life of a subscription, against Stripe itself in test mode. No money can move: a live key is refused.

    STRIPE_SANDBOX_KEY=sk_test_... pytest tests/live/test_stripe_sandbox.py -v

It makes the plans if they are missing, one test clock and one customer, and deletes the clock (and with it the customer)
at the end. Time is moved with Stripe's test clock, so renewals and failed payments really happen there.
Entering a card on Stripe's own page is the one part this cannot do; see docs/launch/STRIPE_SETUP.md.
"""
import os
import random
import time

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.services import billing
from tests.test_billing import SECRET, send, state

KEY = os.environ.get("STRIPE_SANDBOX_KEY", "")
pytestmark = pytest.mark.skipif(not KEY, reason="needs a Stripe test key, see docs/launch/STRIPE_SETUP.md")
DAY = 86400


def wait(check, seconds=120):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "Stripe did not get there in time"
        time.sleep(2)
    return found


@pytest.fixture
def world(owner, sql, monkeypatch):
    assert KEY.startswith(("sk_test_", "rk_test_")), "Only a test key may be used here."
    s = get_settings()
    monkeypatch.setattr(s, "stripe_secret_key", SecretStr(KEY))
    monkeypatch.setattr(s, "stripe_webhook_secret", SecretStr(SECRET))
    c = billing.client()
    for name, value in billing.set_up(c).items():
        monkeypatch.setattr(s, name.lower(), value)
    now = int(time.time())
    clock = c.v1.test_helpers.test_clocks.create(params={"frozen_time": now, "name": "Stratify automated test"})
    try:
        customer = c.v1.customers.create(params={"test_clock": clock.id, "email": "test@example.com", "metadata": {"org_id": owner.org}})
        sql(f"UPDATE organizations SET stripe_customer_id = '{customer.id}', trial_ends_at = now() - interval '1 day'")
        yield c, clock.id, customer.id, now
    finally:
        c.v1.test_helpers.test_clocks.delete(clock.id)


def card(c, customer, name):
    method = c.v1.payment_methods.attach(name, params={"customer": customer})
    c.v1.customers.update(customer, params={"invoice_settings": {"default_payment_method": method.id}})


def advance(c, clock, to):
    c.v1.test_helpers.test_clocks.advance(clock, params={"frozen_time": to})
    wait(lambda: c.v1.test_helpers.test_clocks.retrieve(clock).status == "ready")


def deliver(c, sub, since, shuffle=False):
    """Stripe's own messages for this subscription, signed and posted to our endpoint as Stripe would."""
    found = [e.to_dict() for e in c.v1.events.list(params={"limit": 100, "created": {"gte": since}, "types": [
        f"customer.subscription.{k}" for k in ("created", "updated", "deleted")]}).data]
    mine = sorted((e for e in found if e["data"]["object"]["id"] == sub), key=lambda e: e["created"])
    if shuffle:
        random.Random(1).shuffle(mine)
    for e in mine:
        assert send(e).status_code == 200
    return mine


def test_pages_open(world, owner):
    c, _, customer, _ = world
    card(c, customer, "pm_card_visa")
    assert owner.post("/billing/checkout", {"plan": "growth", "interval": "monthly"}).json()["url"].startswith("https://checkout.stripe.com/")
    assert owner.post("/billing/portal").json()["url"].startswith("https://billing.stripe.com/")


def test_life_of_a_subscription(world, owner):
    c, clock, customer, now = world
    s = get_settings()
    card(c, customer, "pm_card_visa")
    assert state(owner)[0] == "free"

    sub = c.v1.subscriptions.create(params={"customer": customer, "items": [{"price": s.stripe_price_starter_monthly}]})
    assert owner.post("/billing/refresh").status_code == 204
    assert state(owner) == ("starter", "active")                                   # paid and active
    assert owner.post("/api-keys", {"name": "k"}).status_code == 402               # not in this plan

    c.v1.subscriptions.update(sub.id, params={"items": [{"id": sub["items"].data[0].id, "price": s.stripe_price_growth_monthly}], "proration_behavior": "always_invoice"})
    assert wait(lambda: deliver(c, sub.id, now))                                   # our endpoint takes Stripe's real messages
    assert state(owner) == ("growth", "active") and owner.post("/api-keys", {"name": "k"}).status_code == 201

    advance(c, clock, now + 32 * DAY)                                              # a renewal
    owner.post("/billing/refresh")
    assert state(owner) == ("growth", "active")

    card(c, customer, "pm_card_chargeCustomerFail")                                # the next one is declined
    advance(c, clock, now + 63 * DAY)
    owner.post("/billing/refresh")
    assert state(owner)[1] in ("past_due", "unpaid", "canceled")
    card(c, customer, "pm_card_visa")                                              # the customer enters a good card and pays
    if state(owner)[1] == "past_due":
        for invoice in c.v1.invoices.list(params={"customer": customer, "status": "open"}).data:
            c.v1.invoices.pay(invoice.id)
        owner.post("/billing/refresh")
        assert state(owner) == ("growth", "active")

        c.v1.subscriptions.update(sub.id, params={"cancel_at_period_end": True})
        owner.post("/billing/refresh")
        assert owner.get("/billing").json()["cancel_at_period_end"] and state(owner)[0] == "growth"  # paid until the end
        advance(c, clock, now + 95 * DAY)
        owner.post("/billing/refresh")
    assert state(owner)[0] == "free"
    assert owner.get("/api-keys").status_code in (200, 402)
    assert wait(lambda: any(e["type"].endswith("deleted") for e in deliver(c, sub.id, now, shuffle=True)))  # late and out of order
    assert state(owner) == ("free", "canceled")
