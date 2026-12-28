"""Send invented documents to a TEST company in QuickBooks, Xero or Google Sheets, and check what comes back.

    python -m app.accounting_check quickbooks person@example.com

First connect the test company in the product (Settings, Integrations), as an owner. This refuses to run against a real
company: QuickBooks must be in sandbox mode, and Xero must be its Demo Company. The Google spreadsheet is the one Stratify made.
It makes unpaid bills, credits, drafts or rows named "Stratify test", and leaves them for you to look at and delete.
"""
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal, tenant_session
from app.models import AccountingConnection, Document, ExtractedField, LineItem, Membership, User
from app.services import accounting
from app.services.ledgers import PROVIDERS, Job, Refused, Sent, new_key


@dataclass
class Result:
    name: str
    ok: bool
    detail: str = ""


def document(number: str, *, kind: str = "invoice", currency: str = "USD", lines=(("Paper, A4", "40.00"), ("Toner", "85.50")),
             tax: str = "0", shipping: str = "0", discount: str = "0", vendor: str = "Stratify Test & O'Brien Ltd") -> Document:
    subtotal = sum(Decimal(a) for _, a in lines)
    total = subtotal + Decimal(tax) + Decimal(shipping) - Decimal(discount)
    today = date.today()
    values = {"vendor_name": vendor, "invoice_number": number, "currency": currency, "subtotal": subtotal, "tax": tax, "shipping": shipping,
              "discount": discount, "total": total, "issue_date": today, "due_date": today + timedelta(days=30)}
    doc = Document(id=uuid.uuid4(), doc_type=kind, status="approved", vendor_name=vendor, invoice_number=number, currency=currency,
                   issue_date=today, due_date=today + timedelta(days=30), total=total, original_filename=f"{number}.pdf", reviewed_at=datetime.now(UTC))
    doc.fields = [ExtractedField(name=k, value=str(v)) for k, v in values.items()]
    doc.line_items = [LineItem(position=n, description=d, quantity=Decimal(1), unit_price=Decimal(a), amount=Decimal(a)) for n, (d, a) in enumerate(lines)]
    return doc


def is_test_company(conn: AccountingConnection, org_id: uuid.UUID) -> bool:
    if conn.provider == "quickbooks":
        return get_settings().quickbooks_sandbox
    if conn.provider == "xero":
        p = PROVIDERS["xero"]
        found = accounting.ask(org_id, conn, lambda t: p._api("GET", "Organisation", t, conn.external_id))["Organisations"][0]
        return found.get("IsDemoCompany") is True
    return True


def run(org_id: uuid.UUID, conn: AccountingConnection) -> Iterator[Result]:
    p, stamp = PROVIDERS[conn.provider], uuid.uuid4().hex[:8].upper()

    def send(doc: Document, *, key: str | None = None, again: bool = False) -> Sent:
        return accounting.ask(org_id, conn, lambda token: p.send(Job(token, conn, doc, key or new_key(), again)))

    def attempt(name: str, doc: Document) -> Result:
        try:
            sent = send(doc)
        except Refused as exc:
            return Result(name, False, str(exc))
        return Result(name, sent.note is None, sent.note or f"total {doc.total} {doc.currency}: {sent.url}")

    company = accounting.ask(org_id, conn, lambda token: p.check(token, conn))
    yield Result("The connection answers", True, company.name)
    accounting._access(org_id, conn.id, rejected=accounting._access(org_id, conn.id))
    yield Result("Permission is renewed", accounting.ask(org_id, conn, lambda token: p.check(token, conn)).id == conn.external_id)

    home = company.settings.get("currency") or "USD"
    first, key = document(f"ST-{stamp}-1", currency=home), new_key()
    sent = send(first, key=key)
    yield Result("An invoice arrives with the right total", sent.note is None, sent.note or sent.url)
    yield Result("Sending it again after a lost answer adds nothing", send(first, key=key, again=True).id == sent.id)
    if conn.provider != "google_sheets":
        try:
            send(document(first.invoice_number, currency=home))
            yield Result("The same supplier and number is refused", False, "a second one was made")
        except Refused as exc:
            yield Result("The same supplier and number is refused", "already has" in str(exc), str(exc))
    yield attempt("Tax, shipping and discount add up", document(f"ST-{stamp}-2", currency=home, tax="10.04", shipping="7.50", discount="5.00"))
    yield attempt("A credit note arrives", document(f"ST-{stamp}-3", currency=home, kind="credit_note"))
    foreign = document(f"ST-{stamp}-4", currency="EUR" if home != "EUR" else "GBP")
    if conn.provider == "quickbooks" and not company.settings.get("multicurrency"):
        try:
            send(foreign)
            yield Result("A foreign currency is refused", False, "it was accepted")
        except Refused as exc:
            yield Result("A foreign currency is refused", True, str(exc))
    else:
        yield attempt("A foreign currency arrives", foreign)


def main(name: str, address: str) -> int:
    with SessionLocal() as db:
        orgs = list(db.scalars(select(Membership.org_id).join(User, User.id == Membership.user_id).where(User.email == address.strip().lower(), Membership.role == "owner")))
    for org_id in orgs:
        with tenant_session(org_id) as db:
            conn = db.scalar(select(AccountingConnection).where(AccountingConnection.provider == name, AccountingConnection.status == "active"))
            if conn is None:
                continue
            db.expunge(conn)
        if not is_test_company(conn, org_id):
            print("This is not a test company, so nothing was sent.")
            return 2
        results = []
        for r in run(org_id, conn):
            results.append(r)
            print("ok  " if r.ok else "FAIL", r.name, f"({r.detail})" if r.detail else "", flush=True)
        bad = sum(not r.ok for r in results)
        print(f"{len(results) - bad} of {len(results)} passed.")
        return 1 if bad else 0
    print(f"No connected {name} was found for an organization that {address} owns. Connect it and choose its settings first.")
    return 2


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in PROVIDERS:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
