import json
import os
import time
from types import SimpleNamespace

import pytest
import stripe
from pydantic import SecretStr

from app.api import billing
from app.core.config import get_settings
from app.services import billing as service
from tests.conftest import Api

SECRET = "whsec_test_placeholder"


def send(event: dict, secret: str = SECRET, at: int | None = None):
    body, at = json.dumps(event), at or int(time.time())
    sig = stripe.WebhookSignature._compute_signature(f"{at}.{body}", secret)
    return Api().http.post("/api/v1/billing/webhook", content=body, headers={"stripe-signature": f"t={at},v1={sig}"})


def event(kind="created", status="active", price="price_growth_m", *, id="evt_1", at=1000, sub="sub_1", customer="cus_1", org=None, live=False, **extra):
    return {"id": id, "object": "event", "type": f"customer.subscription.{kind}", "created": at, "livemode": live, "data": {"object": {
        "id": sub, "object": "subscription", "customer": customer, "status": status, "metadata": {"org_id": org} if org else {},
        "items": {"data": [{"price": {"id": price}, "current_period_end": 2_000_000_000}]}, **extra}}}


@pytest.fixture
def paying(owner, sql):
    sql("UPDATE organizations SET stripe_customer_id = 'cus_1', trial_ends_at = now() - interval '1 day'")
    return owner


def state(api):
    b = api.get("/billing").json()
    return b["plan"], b["subscription_status"]


def test_lifecycle(paying):
    assert state(paying) == ("free", "none")
    assert paying.post("/api-keys", {"name": "k"}).status_code == 402
    assert send(event()).status_code == 200
    assert state(paying) == ("growth", "active") and paying.get("/billing").json()["documents_limit"] == 1000
    assert paying.post("/api-keys", {"name": "k"}).status_code == 201
    send(event("updated", "past_due", id="evt_2", at=1100))
    assert state(paying) == ("growth", "past_due")  # access continues while Stripe retries the card
    send(event("updated", price="price_business_m", id="evt_3", at=1200))
    assert state(paying) == ("business", "active")
    send(event("updated", price="price_starter_m", id="evt_4", at=1300, cancel_at_period_end=True))
    assert state(paying) == ("starter", "active") and paying.get("/billing").json()["cancel_at_period_end"]
    send(event("deleted", "canceled", price="price_starter_m", id="evt_5", at=1400))
    assert state(paying) == ("free", "canceled")
    assert "billing.subscription_changed" in {e["action"] for e in paying.get("/audit-events").json()["items"]}


def test_unpaid_and_incomplete_do_not_grant_access(paying):
    for n, status in enumerate(("incomplete", "unpaid", "paused", "incomplete_expired")):
        send(event("updated", status, id=f"evt_{n}", at=1000 + n))
        assert state(paying)[0] == "free", status


def test_downgrade_stops_api_keys_that_already_exist(paying, anon):
    send(event())
    key = paying.post("/api-keys", {"name": "k"}).json()["key"]
    auth = {"Authorization": f"Bearer {key}"}
    assert anon.get("/documents", headers=auth).status_code == 200
    send(event("deleted", "canceled", id="evt_2", at=1100))
    assert anon.get("/documents", headers=auth).status_code == 402


def test_forged_old_and_live_events_are_refused(paying):
    assert send(event(), secret="whsec_wrong").status_code == 400
    assert send(event(), at=int(time.time()) - 3600).status_code == 400
    assert send(event(live=True)).status_code == 400
    assert state(paying) == ("free", "none")


def test_replay_and_disorder(paying, sql):
    send(event("deleted", "canceled", id="evt_2", at=2000))
    assert send(event(id="evt_1", at=1000)).status_code == 200  # older event arrives late
    assert state(paying)[0] == "free"
    send(event(id="evt_3", at=3000))
    sql("UPDATE organizations SET plan = 'free'")
    send(event(id="evt_3", at=3000))  # replay of a handled event changes nothing
    assert state(paying)[0] == "free"


def test_end_of_an_old_subscription_keeps_the_new_one(paying):
    send(event(sub="sub_new", id="evt_1", at=1000))
    send(event("deleted", "canceled", sub="sub_old", id="evt_2", at=2000))
    assert state(paying) == ("growth", "active")


def test_event_cannot_reassign_another_organization(paying, signup):
    victim = paying.org
    send(event(customer="cus_attacker", org=victim))
    assert state(paying) == ("free", "none")


def test_unknown_price_is_retried_not_ignored(paying, sql):
    assert send(event(price="price_mystery")).status_code == 500
    assert sql("SELECT count(*) FROM billing_events")[0][0] == 0  # Stripe's retry will be processed


def test_checkout_uses_our_price_and_customer(owner, monkeypatch):
    calls = []

    class Fake:
        def __getattr__(self, name):
            if name == "list":
                return lambda params: type("L", (), {"data": []})
            return Fake() if name != "create" else lambda params, options=None: calls.append(params) or type("R", (), {"id": "cus_9", "url": "https://checkout.stripe.test/x"})

    monkeypatch.setattr(billing, "client", Fake)
    assert owner.post("/billing/portal").status_code == 409
    r = owner.post("/billing/checkout", {"plan": "growth", "interval": "monthly", "price": "price_1cent", "customer": "cus_other"})
    assert r.json() == {"url": "https://checkout.stripe.test/x"}
    assert calls[1]["line_items"] == [{"price": "price_growth_m", "quantity": 1}] and calls[1]["customer"] == "cus_9"
    assert calls[1]["subscription_data"]["metadata"] == {"org_id": owner.org}
    assert state(owner)[1] == "none"  # nothing is granted until Stripe confirms
    assert owner.post("/billing/checkout", {"plan": "growth", "interval": "annual"}).status_code == 503  # price not configured
    send(event(customer="cus_9"))
    assert owner.post("/billing/checkout", {"plan": "growth", "interval": "monthly"}).json()["error"]["code"] == "already_subscribed"
    assert owner.post("/organization/delete", {"name": "Acme Books", "password": "correct-horse-battery"}).json()["error"]["code"] == "active_subscription"


def test_stripe_outage_is_reported(owner, monkeypatch):
    def down(*_, **__):
        raise stripe.APIConnectionError("secret detail")
    with pytest.raises(billing.AppError) as e:
        billing._call(down)
    assert e.value.status == 502 and "secret" not in e.value.message


class FakeStripe:
    """What refresh and checkout read from Stripe."""
    def __init__(self, subs=(), open_sessions=()):
        self.subs, self.open_sessions, self.expired = list(subs), list(open_sessions), []
        ns = SimpleNamespace
        self.v1 = ns(
            subscriptions=ns(list=lambda params: ns(data=[stripe.StripeObject.construct_from(s, "k") for s in self.subs])),
            checkout=ns(sessions=ns(list=lambda params: ns(data=[ns(id=i) for i in self.open_sessions]), expire=self.expired.append,
                                    create=lambda params: ns(url="https://checkout.stripe.test/new"))))


def subscription(id="sub_1", status="active", price="price_growth_m", created=1000):
    return event(sub=id, status=status, price=price)["data"]["object"] | {"created": created}


def test_a_lost_message_is_corrected(paying, monkeypatch):
    fake = FakeStripe([subscription("sub_0", "canceled", created=2000), subscription()])
    monkeypatch.setattr(billing, "client", lambda: fake)
    monkeypatch.setattr(service, "client", lambda: fake)
    assert paying.post("/billing/refresh").status_code == 204
    assert state(paying) == ("growth", "active")
    fake.subs = [subscription(status="canceled")]
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(stripe_secret_key="set"))
    service.refresh_all()
    assert state(paying) == ("free", "canceled")


def test_nobody_buys_twice(paying, monkeypatch):
    fake = FakeStripe([subscription()], ["cs_old"])
    monkeypatch.setattr(billing, "client", lambda: fake)
    # Paid already, but Stripe's message has not arrived.
    assert paying.post("/billing/checkout", {"plan": "growth", "interval": "monthly"}).json()["error"]["code"] == "already_subscribed"
    assert state(paying) == ("growth", "active") and not fake.expired
    fake.subs = [subscription(status="canceled")]
    send(event("deleted", "canceled", at=5000))
    assert paying.post("/billing/checkout", {"plan": "growth", "interval": "monthly"}).status_code == 200
    assert fake.expired == ["cs_old"]  # a checkout left open in another tab can no longer be paid


def test_only_the_owner_can_reach_billing(paying, join):
    admin = join("admin")
    for path, body in (("/billing/refresh", None), ("/billing/portal", None), ("/billing/checkout", {"plan": "growth", "interval": "monthly"})):
        assert admin.post(path, body).status_code == 403


@pytest.mark.skipif(not os.environ.get("STRIPE_MOCK_URL"), reason="needs Stripe's mock server, see TESTING_STRATEGY.md")
def test_requests_are_valid_for_stripe(paying, sql, monkeypatch):
    """Stripe's own mock server checks every parameter we send against its published API. It keeps no state."""
    monkeypatch.setattr(get_settings(), "stripe_secret_key", SecretStr("sk_test_mock"))
    monkeypatch.setattr(get_settings(), "stripe_api_url", os.environ["STRIPE_MOCK_URL"])
    monkeypatch.setattr(get_settings(), "stripe_portal_configuration", "bpc_1")
    monkeypatch.setattr(service, "price_ids", lambda: SimpleNamespace(get=lambda _: ("growth", "monthly")))
    made = service.set_up(service.client())
    assert len(made) == 7 and all(made.values())
    assert paying.post("/billing/portal").json()["url"].startswith("https://")
    assert paying.post("/billing/refresh").status_code == 204
    monkeypatch.setattr(billing, "refresh", lambda *_: None)  # the mock always answers with a live subscription
    sql("UPDATE organizations SET subscription_status = 'none', plan = 'free'")
    r = paying.post("/billing/checkout", {"plan": "growth", "interval": "monthly"})
    assert r.status_code == 200, r.json()


def test_the_price_list_names_only_accounting_connections_that_are_set_up(anon, monkeypatch):
    assert anon.get("/plans").json()["accounting"] == []
    s = get_settings()
    monkeypatch.setattr(s, "xero_client_id", "id")
    monkeypatch.setattr(s, "xero_client_secret", SecretStr("placeholder"))
    assert anon.get("/plans").json()["accounting"] == ["Xero"]
