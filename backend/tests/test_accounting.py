"""Accounting connections against local stand-ins for the three services (see ledger_services.py)."""
import json
import uuid
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from app import accounting_check, admin
from app.core.config import get_settings
from app.core.redis import client as redis_client
from app.services import accounting, ledgers
from tests.ledger_services import Ledgers


@pytest.fixture
def remote(monkeypatch):
    fake = Ledgers()
    s = get_settings()
    for name in ("quickbooks", "xero", "google"):
        monkeypatch.setattr(s, f"{name}_client_id", "client")
        monkeypatch.setattr(s, f"{name}_client_secret", SecretStr("client-secret"))
    for urls in ledgers.URLS.values():
        for key in urls:
            monkeypatch.setitem(urls, key, fake.url + {"token": "/token", "revoke": "/revoke"}.get(key, ""))
    yield fake
    fake.server.shutdown()


@pytest.fixture
def work(jobs):
    """Run the queued sync jobs, as the worker would."""
    def run() -> None:
        while todo := [j for j in jobs.jobs if j[0] == "sync_accounting"]:
            jobs.jobs.remove(todo[0])
            accounting.sync(*map(uuid.UUID, todo[0][1]))
    return run


@pytest.fixture
def later(sql, owner):
    """Let every waiting retry come due, as if the time had passed."""
    def run() -> None:
        sql("UPDATE accounting_syncs SET next_attempt_at = now() - interval '1 second' WHERE next_attempt_at IS NOT NULL")
        accounting.dispatch(uuid.UUID(owner.org), accounting.due(uuid.UUID(owner.org)))
    return run


def begin(api, provider):
    return parse_qs(urlsplit(api.post("/accounting/connect", {"provider": provider}).json()["url"]).query)["state"][0]


def connect(api, provider, **changes):
    body = {"provider": provider, "state": begin(api, provider), "code": "ok", "company": "4620816365" if provider == "quickbooks" else None}
    r = api.post("/accounting/finish", body | changes)
    assert r.status_code == 200, r.text
    return r.json()


def ready(api, provider, **settings):
    connect(api, provider)
    if provider != "google_sheets":
        settings = {"account_id": api.get(f"/accounting/{provider}/options").json()["accounts"][0]["id"]} | settings
    r = api.call("PATCH", f"/accounting/{provider}", json=settings | {"auto_send": True})
    assert r.status_code == 200 and r.json()["status"] == "active", r.text
    return r.json()


def approve(api, pdf):
    doc = api.add(pdf)
    r = api.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True})
    assert r.status_code == 200, r.text
    return r.json()


def state(api, doc):
    return api.get(f"/documents/{doc['id']}/accounting").json()[0]


# --- connecting ----------------------------------------------------------------------------------

def test_connection_attempt_belongs_to_one_person_and_works_once(remote, owner, join, signup):
    attempt = {"provider": "xero", "state": begin(owner, "xero"), "code": "ok"}
    for other in (signup("eve@rival.example", "Rival"), join("admin")):
        assert other.post("/accounting/finish", attempt).status_code == 409   # and it is spent now
    assert owner.post("/accounting/finish", attempt).status_code == 409
    attempt["state"] = begin(owner, "xero")
    assert owner.post("/accounting/finish", attempt | {"provider": "quickbooks"}).status_code == 409
    attempt["state"] = begin(owner, "xero")
    assert owner.post("/accounting/finish", attempt).status_code == 200
    assert owner.post("/accounting/finish", attempt).status_code == 409


def test_only_administrators_connect_and_only_on_a_plan_that_has_it(remote, owner, join, sql):
    for role in ("viewer", "reviewer"):
        api = join(role)
        assert api.post("/accounting/connect", {"provider": "xero"}).status_code == 403
        assert api.get("/accounting").status_code == 200
    ready(owner, "quickbooks")
    sql("UPDATE organizations SET trial_ends_at = now() - interval '1 day'")
    assert owner.post("/accounting/connect", {"provider": "xero"}).status_code == 402
    assert accounting.due(uuid.UUID(owner.org)) == []


def test_unavailable_until_the_operator_sets_it_up(owner):
    assert [c["available"] for c in owner.get("/accounting").json()] == [False] * 3
    assert owner.post("/accounting/connect", {"provider": "xero"}).status_code == 404


def test_permission_is_stored_encrypted_and_never_shown(remote, owner, sql):
    connect(owner, "quickbooks")
    stored = sql("SELECT tokens_encrypted FROM accounting_connections")[0][0]
    assert "refresh-1" not in stored and stored.startswith("gAAAA")
    assert "refresh-1" not in owner.get("/accounting").text + owner.get("/audit-events").text
    done, missing = admin.reencrypt()
    assert done >= 1 and missing == 0 and sql("SELECT tokens_encrypted FROM accounting_connections")[0][0] != stored
    assert owner.post("/accounting/quickbooks/check").json()["company"] == "Sandbox Company"


def test_refused_permission_connects_nothing(remote, owner):
    r = owner.post("/accounting/finish", {"provider": "quickbooks", "state": begin(owner, "quickbooks"), "code": "bad", "company": "1"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "reconnect"
    remote.scope = "openid"  # the box for the spreadsheet was left unticked
    assert owner.post("/accounting/finish", {"provider": "google_sheets", "state": begin(owner, "google_sheets"), "code": "ok"}).status_code == 409
    assert {c["status"] for c in owner.get("/accounting").json()} == {"none"}


# --- QuickBooks ----------------------------------------------------------------------------------

def test_approved_invoice_becomes_one_unpaid_bill(remote, owner, invoice, work):
    ready(owner, "quickbooks")
    first, second = (approve(owner, invoice(seed, vendor="O'Hara: Supplies")[0]) for seed in (1, 2))
    work()
    assert len(remote.bills) == 2 and len(remote.vendors) == 1
    bill = next(b for b in remote.bills if first["id"] in b["PrivateNote"])
    assert Decimal(str(bill["TotalAmt"])) == Decimal(first["total"]) and bill["DocNumber"] == first["invoice_number"]
    assert len(bill["Line"]) >= 3 and bill["Line"][-1]["Description"] == "Tax"
    s = state(owner, first)
    assert s["status"] == "sent" and s["url"].startswith("https://app.sandbox.qbo.intuit.com/app/bill?txnId=") and not s["message"]
    assert not [path for _, path, _ in remote.calls if "payment" in path.lower()]
    assert "accounting.sent" in owner.get("/audit-events").text
    assert owner.post(f"/documents/{second['id']}/accounting", {"provider": "quickbooks"}).status_code == 409


def test_answer_lost_after_the_bill_was_made_does_not_make_a_second(remote, owner, invoice, work, later):
    ready(owner, "quickbooks")
    remote.vendors.append({"Id": "1", "DisplayName": "Known Ltd"})
    remote.fail = ["lost"]
    doc = approve(owner, invoice(vendor="Known Ltd")[0])
    work()
    assert len(remote.bills) == 1 and state(owner, doc)["status"] == "pending"
    remote.keys.clear()  # the provider has forgotten the request key
    later()
    work()
    assert len(remote.bills) == 1 and state(owner, doc)["status"] == "sent"


def test_bill_already_entered_by_hand_is_left_alone(remote, owner, invoice, work):
    ready(owner, "quickbooks")
    pdf, d = invoice(vendor="Known Ltd")
    remote.vendors.append({"Id": "1", "DisplayName": "Known Ltd"})
    remote.bills.append({"Id": "2", "DocNumber": d.number, "VendorRef": {"value": "1"}, "TotalAmt": 5})
    doc = approve(owner, pdf)
    work()
    s = state(owner, doc)
    assert len(remote.bills) == 1 and s["status"] == "failed" and "Nothing was added" in s["message"]


def test_refusal_is_shown_and_can_be_tried_again(remote, owner, invoice, work):
    ready(owner, "quickbooks")
    remote.vendors.append({"Id": "1", "DisplayName": "Known Ltd"})
    remote.fail = [400]
    doc = approve(owner, invoice(vendor="Known Ltd")[0])
    work()
    assert state(owner, doc)["status"] == "failed" and "period is closed" in state(owner, doc)["message"]
    assert owner.get("/accounting/quickbooks/documents").json()[0]["status"] == "failed"
    assert owner.post(f"/documents/{doc['id']}/accounting", {"provider": "quickbooks"}).json()[0]["status"] == "pending"
    work()
    assert state(owner, doc)["status"] == "sent" and len(remote.bills) == 1


def test_wrong_currency_is_refused_before_anything_is_made(remote, owner, invoice, work, sql):
    ready(owner, "quickbooks")
    doc = owner.add(invoice()[0])
    owner.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True})
    sql("UPDATE documents SET currency = 'EUR'")
    work()
    assert "only uses USD" in state(owner, doc)["message"] and not remote.bills and not remote.vendors


def test_tax_code_outside_the_united_states(remote, owner, invoice, work):
    remote.country, remote.multicurrency = "GB", True
    ready(owner, "quickbooks", tax_id="5")
    doc = approve(owner, invoice()[0])
    work()
    bill = remote.bills[0]
    assert bill["GlobalTaxCalculation"] == "TaxExcluded" and bill["CurrencyRef"] == {"value": "USD"}
    assert all(line["AccountBasedExpenseLineDetail"]["TaxCodeRef"] == {"value": "5"} for line in bill["Line"])
    assert Decimal(str(bill["TotalAmt"])) == Decimal(doc["total"])


# --- permission and pace -------------------------------------------------------------------------

def test_expired_access_is_renewed_and_the_new_permission_kept(remote, owner, invoice, work):
    ready(owner, "quickbooks")
    remote.access = set()               # the provider ended it early
    approve(owner, invoice()[0])
    work()
    assert len(remote.bills) == 1
    remote.access = set()
    approve(owner, invoice(2)[0])       # works only if the replaced refresh token was stored
    work()
    assert len(remote.bills) == 2


def test_ended_permission_holds_documents_until_reconnected(remote, owner, invoice, work, later):
    ready(owner, "quickbooks")
    remote.access, remote.refresh = set(), set()
    doc = approve(owner, invoice()[0])
    work()
    assert owner.get("/accounting").json()[0]["status"] == "broken" and state(owner, doc)["status"] == "pending"
    another = approve(owner, invoice(2)[0])
    later()
    work()
    assert not remote.bills
    connect(owner, "quickbooks")
    work()
    assert len(remote.bills) == 2 and state(owner, another)["status"] == "sent"


def test_slow_down_is_obeyed_and_not_counted(remote, owner, invoice, work, sql):
    ready(owner, "quickbooks")
    remote.fail = [429]
    approve(owner, invoice()[0])
    work()
    attempts, wait = sql("SELECT attempts, extract(epoch FROM next_attempt_at - now()) FROM accounting_syncs")[0]
    assert attempts == 0 and 7000 < wait <= 7200


def test_gives_up_after_six_tries_and_says_so(remote, owner, invoice, work, later):
    ready(owner, "quickbooks")
    remote.fail = [503] * 6
    doc = approve(owner, invoice()[0])
    work()
    for _ in range(4):
        later()
        work()
    assert state(owner, doc)["status"] == "pending"
    later()
    work()
    assert state(owner, doc)["status"] == "failed" and not remote.bills
    assert "accounting.failed" in owner.get("/audit-events").text


def test_two_workers_never_send_for_one_connection_at_once(remote, owner, invoice, work, sql):
    ready(owner, "quickbooks")
    approve(owner, invoice()[0])
    conn = sql("SELECT id FROM accounting_connections")[0][0]
    with redis_client.lock(f"accounting:{conn}", timeout=30):
        work()
        assert not remote.bills
    accounting.sync(uuid.UUID(owner.org), conn)
    assert len(remote.bills) == 1


# --- Xero ----------------------------------------------------------------------------------------

def test_xero_choice_of_organisation_and_draft_with_tax(remote, owner, invoice, work):
    remote.tenants.append({"id": "c2", "tenantId": "t-2", "tenantType": "ORGANISATION", "tenantName": "Demo Company"})
    remote.tenants.append({"id": "c3", "tenantId": "t-3", "tenantType": "PRACTICEMANAGER", "tenantName": None})
    r = connect(owner, "xero")
    assert r["status"] == "setup" and [c["name"] for c in r["companies"]] == ["Maple Florist", "Demo Company"]
    assert owner.call("PATCH", "/accounting/xero", json={"company_id": "t-3"}).status_code == 422
    assert owner.call("PATCH", "/accounting/xero", json={"company_id": "t-2"}).json()["company"] == "Demo Company"
    assert owner.call("PATCH", "/accounting/xero", json={"auto_send": True}).status_code == 409
    assert owner.get("/accounting/xero/options").json() == {
        "accounts": [{"id": "400", "name": "400 Advertising"}], "taxes": [{"id": "INPUT2", "name": "15% GST on Expenses"}]}
    r = owner.call("PATCH", "/accounting/xero", json={"account_id": "400", "tax_id": "INPUT2", "auto_send": True}).json()
    assert r["status"] == "active" and r["tax"] == "15% GST on Expenses"
    doc = approve(owner, invoice()[0])
    work()
    made = remote.invoices[0]
    assert made["Status"] == "DRAFT" and made["Type"] == "ACCPAY" and made["LineAmountTypes"] == "Exclusive"
    assert Decimal(str(made["Total"])) == Decimal(doc["total"]) and state(owner, doc)["message"] is None


def test_xero_lost_answer_and_credit_note(remote, owner, invoice, work, later, sql):
    ready(owner, "xero")
    remote.fail = ["lost"]
    doc = owner.add(invoice()[0])
    owner.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True})
    sql("UPDATE documents SET doc_type = 'credit_note', total = -total")
    sql("UPDATE extracted_fields SET value = '-' || value WHERE name IN ('total', 'subtotal', 'tax')")
    sql("UPDATE line_items SET amount = -amount")
    work()
    remote.keys.clear()
    later()
    work()
    assert len(remote.credit_notes) == 1 and not remote.invoices and state(owner, doc)["status"] == "sent"
    assert remote.credit_notes[0]["Total"] > 0


def test_xero_total_that_differs_is_pointed_out(remote, owner, invoice, work, monkeypatch):
    ready(owner, "xero")
    monkeypatch.setattr(remote, "xero", lambda what, q, body, tenant, real=remote.xero: (
        200, {"Invoices": [body | {"InvoiceID": "x", "Total": 1.5}]}) if body else real(what, q, body, tenant))
    doc = approve(owner, invoice()[0])
    work()
    assert "shows a total of 1.5" in state(owner, doc)["message"]


# --- Google Sheets -------------------------------------------------------------------------------

def test_sheet_gets_a_heading_and_one_plain_row_each(remote, owner, invoice, work, later):
    ready(owner, "google_sheets")
    remote.fail = ["lost"]
    doc = approve(owner, invoice(vendor="=HYPERLINK(1)")[0])
    work()
    later()
    work()
    heading, row = remote.rows["sheet-1"]
    assert heading[0] == "Id" and row[0] == doc["id"] and row[3] == doc["vendor_name"]
    assert row[14] == float(doc["total"]) and state(owner, doc)["status"] == "sent"


# --- everything else -----------------------------------------------------------------------------

def test_only_approved_documents_go_and_a_reopened_one_is_dropped(remote, owner, invoice, work, sql):
    ready(owner, "quickbooks")
    doc = owner.add(invoice()[0])
    assert owner.post(f"/documents/{doc['id']}/accounting", {"provider": "quickbooks"}).status_code == 409
    r = owner.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True}).json()
    r = owner.post(f"/documents/{doc['id']}/reopen", {"version": r["version"]}).json()
    work()
    assert not remote.bills and sql("SELECT count(*) FROM accounting_syncs")[0][0] == 0
    owner.post(f"/documents/{doc['id']}/approve", {"version": r["version"], "acknowledge_issues": True})
    work()
    assert len(remote.bills) == 1


def test_change_after_sending_is_flagged_not_resent(remote, owner, invoice, work):
    ready(owner, "quickbooks")
    doc = approve(owner, invoice()[0])
    work()
    r = owner.post(f"/documents/{doc['id']}/reopen", {"version": doc["version"]}).json()
    owner.post(f"/documents/{doc['id']}/approve", {"version": r["version"], "acknowledge_issues": True})
    work()
    assert state(owner, doc)["changed"] and len(remote.bills) == 1


def test_disconnecting_forgets_permission_but_not_what_was_sent(remote, owner, invoice, work, sql):
    ready(owner, "quickbooks")
    doc = approve(owner, invoice()[0])
    work()
    assert owner.call("DELETE", "/accounting/quickbooks").json() == {"confirmed": True}
    assert remote.revoked and sql("SELECT tokens_encrypted FROM accounting_connections")[0][0] is None
    assert owner.get("/accounting").json()[0]["status"] == "none"
    assert state(owner, doc)["status"] == "sent"
    ready(owner, "quickbooks")  # the same company again
    assert owner.post("/accounting/quickbooks/send-approved").json() == {"queued": 0}
    work()
    assert len(remote.bills) == 1


def test_deleting_the_organization_ends_the_permission(remote, owner):
    connect(owner, "quickbooks")
    assert owner.post("/organization/delete", {"password": "correct-horse-battery", "name": "Acme Books"}).status_code == 204
    assert remote.revoked


def test_earlier_approvals_can_be_sent_in_one_go(remote, owner, invoice, work):
    for seed in (1, 2, 3):
        approve(owner, invoice(seed)[0])
    ready(owner, "quickbooks")
    assert owner.post("/accounting/quickbooks/send-approved").json() == {"queued": 3}
    work()
    assert len(remote.bills) == 3 and owner.get("/accounting").json()[0]["sent"] == 3


def test_logs_carry_no_permission_or_document_text(remote, owner, invoice, work, capfd):
    ready(owner, "quickbooks")
    doc = approve(owner, invoice()[0])
    remote.access, remote.refresh = set(), set()
    work()
    out = "".join(capfd.readouterr())
    for secret in ("access-", "refresh-", "client-secret", doc["vendor_name"], doc["invoice_number"]):
        assert secret not in out
    json.dumps(owner.get("/accounting").json())


@pytest.mark.parametrize("provider", ["quickbooks", "xero", "google_sheets"])
def test_the_sandbox_check_itself(remote, owner, provider, monkeypatch, capsys):
    """The command an operator runs against a provider's test company, here against the stand-ins."""
    monkeypatch.setattr(get_settings(), "quickbooks_sandbox", True)
    ready(owner, provider)
    code = accounting_check.main(provider, owner.email)
    out = capsys.readouterr().out
    assert code == 0 and "FAIL" not in out and ("7 of 7" if provider == "google_sheets" else "8 of 8") in out, out


def test_the_sandbox_check_refuses_a_real_company(remote, owner, monkeypatch, capsys):
    monkeypatch.setattr(get_settings(), "quickbooks_sandbox", False)
    remote.demo = False
    for provider in ("quickbooks", "xero"):
        ready(owner, provider)
        assert accounting_check.main(provider, owner.email) == 2
    assert remote.bills == [] and remote.invoices == [] and "not a test company" in capsys.readouterr().out
