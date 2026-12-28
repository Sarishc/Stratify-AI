"""QuickBooks Online, Xero and Google Sheets connections."""
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select

from app.api.deps import Admin, Db, HumanReviewer, Principal, Viewer
from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.models import AccountingConnection, AccountingSync, Document
from app.services import accounting
from app.services.ledgers import PROVIDERS
from app.services.plans import effective_plan

router = APIRouter(tags=["Accounting"])
Name = Literal["quickbooks", "xero", "google_sheets"]
Status = Literal["none", "setup", "active", "broken"]


class Option(BaseModel):
    id: str
    name: str


class ConnectionOut(BaseModel):
    provider: Name
    label: str
    available: bool = Field(description="Whether this installation offers it")
    status: Status
    company: str | None = None
    companies: list[Option] = Field([], description="Choose one of these to finish connecting")
    needs_account: bool = True
    account: str | None = None
    tax: str | None = None
    auto_send: bool = False
    connected_at: datetime | None = None
    waiting: int = 0
    sent: int = 0
    failed: int = 0


class ConnectIn(BaseModel):
    provider: Name


class ConnectOut(BaseModel):
    url: str = Field(description="The provider's own sign-in page")


class FinishIn(BaseModel):
    provider: Name
    state: str = Field(max_length=100)
    code: str = Field(max_length=4000)
    company: str | None = Field(None, max_length=60, description="QuickBooks sends this as `realmId`")


class SettingsIn(BaseModel):
    company_id: str | None = Field(None, max_length=120)
    account_id: str | None = Field(None, max_length=60, description="Where the cost is booked")
    tax_id: str | None = Field(None, max_length=60, description="Tax code for the printed tax. An empty value clears it")
    auto_send: bool | None = Field(None, description="Send each document as soon as it is approved")


class OptionsOut(BaseModel):
    accounts: list[Option]
    taxes: list[Option]


class DisconnectOut(BaseModel):
    confirmed: bool = Field(description="False if the provider could not be told; remove the app there as well")


class SyncOut(BaseModel):
    document_id: uuid.UUID
    document: str
    status: Literal["pending", "sent", "failed"]
    message: str | None
    url: str | None
    attempts: int
    created_at: datetime
    sent_at: datetime | None


class DocumentSyncOut(BaseModel):
    provider: Name
    label: str
    status: Literal["none", "pending", "sent", "failed"]
    message: str | None = None
    url: str | None = None
    changed: bool = Field(False, description="The document was changed after it was sent")


class SendIn(BaseModel):
    provider: Name


class QueuedOut(BaseModel):
    queued: int


def _entitled(p: Principal) -> None:
    if not effective_plan(p.org).integrations:
        raise AppError(402, "plan_required", "Accounting connections need the Growth plan or higher.")


def _connection(db: Db, p: Principal, name: str, lock: bool = False) -> AccountingConnection:
    q = select(AccountingConnection).where(AccountingConnection.org_id == p.org.id, AccountingConnection.provider == name,
                                           AccountingConnection.status != "disconnected")
    row = db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise not_found("Connection")
    return row


def _out(db: Db, name: str, conn: AccountingConnection | None) -> ConnectionOut:
    p = PROVIDERS[name]
    base = dict(provider=name, label=p.label, available=p.credentials is not None, needs_account=p.needs_account)
    if conn is None or conn.status == "disconnected":
        return ConnectionOut(**base, status="none")
    n = AccountingSync.status
    counts = db.execute(select(*[func.count(case((n == s, 1))) for s in ("pending", "sent", "failed")])
                        .where(AccountingSync.connection_id == conn.id)).one()
    s = conn.settings
    return ConnectionOut(**base, status=conn.status, company=conn.external_name, companies=s.get("companies", []),
                         account=s.get("account_name"), tax=s.get("tax_name"), auto_send=conn.auto_send,
                         connected_at=conn.connected_at, waiting=counts[0], sent=counts[1], failed=counts[2])


@router.get("/accounting")
def list_connections(p: Viewer, db: Db) -> list[ConnectionOut]:
    have = {c.provider: c for c in db.scalars(select(AccountingConnection).where(AccountingConnection.org_id == p.org.id))}
    return [_out(db, name, have.get(name)) for name in PROVIDERS]


@router.post("/accounting/connect")
def connect(body: ConnectIn, p: Admin) -> ConnectOut:
    """Begin connecting. Send the person to the returned address; they come back with a code."""
    _entitled(p)
    rate_limit("connect", str(p.org.id), 20, 600)
    return ConnectOut(url=accounting.start(p.org.id, p.user.id, body.provider))


@router.post("/accounting/finish")
def finish(body: FinishIn, p: Admin, db: Db) -> ConnectionOut:
    """Exchange the code for permission. Nothing is sent yet."""
    _entitled(p)
    conn = accounting.finish(db, p.org.id, p.user.id, body.provider, body.state, body.code, body.company)
    p.audit(db, "accounting.connected", conn.id, provider=body.provider)
    db.commit()
    accounting.dispatch(p.org.id, [conn.id])
    return _out(db, body.provider, conn)


@router.get("/accounting/{provider}/options")
def options(provider: Name, p: Admin, db: Db) -> OptionsOut:
    """Expense accounts and tax codes, straight from the connected company."""
    conn = _connection(db, p, provider)
    rate_limit("accounting", str(p.org.id), 30, 60)
    db.commit()
    with accounting.spoken(PROVIDERS[provider]):
        return OptionsOut(**accounting.ask(p.org.id, conn, lambda token: PROVIDERS[provider].options(token, conn)))


@router.patch("/accounting/{provider}")
def update(provider: Name, body: SettingsIn, p: Admin, db: Db) -> ConnectionOut:
    conn = _connection(db, p, provider)
    _entitled(p)
    rate_limit("accounting", str(p.org.id), 30, 60)
    adapter = PROVIDERS[provider]
    company = chosen = None
    db.commit()
    with accounting.spoken(adapter):
        if body.company_id:
            listed = next((c for c in conn.settings.get("companies", []) if c["id"] == body.company_id), None)
            if listed is None:
                raise AppError(422, "unknown_company", "Choose one of the listed organisations.")
            probe = AccountingConnection(id=conn.id, provider=provider, external_id=listed["id"], settings={})
            company = accounting.ask(p.org.id, conn, lambda token: adapter.check(token, probe))
        if body.account_id or body.tax_id:
            chosen = accounting.ask(p.org.id, conn, lambda token: adapter.options(token, conn))
    conn = _connection(db, p, provider, lock=True)
    db.refresh(conn)
    if company:
        accounting.use_company(db, conn, company)
    settings = dict(conn.settings)
    for key, listed, value in (("account", "accounts", body.account_id), ("tax", "taxes", body.tax_id)):
        if value:
            option = next((o for o in chosen[listed] if o["id"] == value), None)
            if option is None:
                raise AppError(422, "unknown_option", f"{adapter.label} no longer offers that {key}. Choose another.")
            settings |= {f"{key}_id": option["id"], f"{key}_name": option["name"]}
        elif value == "" and key == "tax":
            settings.pop("tax_id", None), settings.pop("tax_name", None)
    conn.settings = settings
    if conn.status in ("setup", "active"):
        conn.status = accounting.status_of(conn)
    if body.auto_send is not None:
        if body.auto_send and conn.status != "active":
            raise AppError(409, "not_ready", "Finish setting up the connection first.")
        conn.auto_send = body.auto_send
    p.audit(db, "accounting.updated", conn.id, provider=provider, auto_send=conn.auto_send)
    db.commit()
    return _out(db, provider, conn)


@router.post("/accounting/{provider}/check")
def check(provider: Name, p: Admin, db: Db) -> ConnectionOut:
    """Ask the provider whether the connection still works, and pick up a changed name or currency."""
    conn = _connection(db, p, provider)
    if not conn.external_id:
        raise AppError(409, "not_ready", "Finish setting up the connection first.")
    rate_limit("accounting", str(p.org.id), 30, 60)
    db.commit()
    with accounting.spoken(PROVIDERS[provider]):
        company = accounting.ask(p.org.id, conn, lambda token: PROVIDERS[provider].check(token, conn))
    conn = _connection(db, p, provider, lock=True)
    db.refresh(conn)
    accounting.use_company(db, conn, company)
    db.commit()
    accounting.dispatch(p.org.id, [conn.id])
    return _out(db, provider, conn)


@router.delete("/accounting/{provider}")
def disconnect(provider: Name, p: Admin, db: Db) -> DisconnectOut:
    """End the connection and forget its permission. What was already sent stays with the provider."""
    conn = _connection(db, p, provider, lock=True)
    confirmed = accounting.disconnect(conn)
    p.audit(db, "accounting.disconnected", conn.id, provider=provider, confirmed=confirmed)
    db.commit()
    return DisconnectOut(confirmed=confirmed)


@router.get("/accounting/{provider}/documents")
def syncs(provider: Name, p: Viewer, db: Db) -> list[SyncOut]:
    """The latest 50, those that failed first."""
    conn = _connection(db, p, provider)
    rows = db.execute(select(AccountingSync, Document).join(Document, Document.id == AccountingSync.document_id)
                      .where(AccountingSync.connection_id == conn.id)
                      .order_by(case((AccountingSync.status == "failed", 0), else_=1), AccountingSync.created_at.desc()).limit(50))
    return [SyncOut(document_id=d.id, document=" ".join(filter(None, (d.vendor_name, d.invoice_number))) or d.original_filename,
                    status=s.status, message=s.message, url=s.external_url, attempts=s.attempts, created_at=s.created_at, sent_at=s.sent_at)
            for s, d in rows]


@router.post("/accounting/{provider}/send-approved", status_code=202)
def send_approved(provider: Name, p: Admin, db: Db) -> QueuedOut:
    """Queue up to 500 approved documents that were never sent."""
    conn = _connection(db, p, provider)
    _entitled(p)
    if conn.status != "active":
        raise AppError(409, "not_ready", "Finish setting up the connection first.")
    count = accounting.send_waiting(db, conn)
    p.audit(db, "accounting.send_approved", conn.id, provider=provider, count=count)
    db.commit()
    accounting.dispatch(p.org.id, [conn.id])
    return QueuedOut(queued=count)


def _document(db: Db, p: Principal, document_id: uuid.UUID) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.org_id == p.org.id))
    if doc is None:
        raise not_found("Document")
    return doc


@router.get("/documents/{document_id}/accounting")
def document_syncs(document_id: uuid.UUID, p: Viewer, db: Db) -> list[DocumentSyncOut]:
    """Where this document has been sent, and where it could be."""
    doc = _document(db, p, document_id)
    rows = db.execute(select(AccountingConnection, AccountingSync).outerjoin(
        AccountingSync, (AccountingSync.connection_id == AccountingConnection.id) & (AccountingSync.document_id == doc.id))
        .where(AccountingConnection.org_id == p.org.id).order_by(AccountingConnection.provider))
    out = []
    for conn, s in rows:
        adapter = PROVIDERS[conn.provider]
        if s is None and (conn.status != "active" or doc.doc_type not in adapter.doc_types):
            continue
        out.append(DocumentSyncOut(provider=conn.provider, label=adapter.label, status=s.status if s else "none",
                                   message=s.message if s else None, url=s.external_url if s else None,
                                   changed=bool(s and s.status == "sent" and s.document_version != doc.version)))
    return out


@router.post("/documents/{document_id}/accounting", status_code=202)
def send_document(document_id: uuid.UUID, body: SendIn, p: HumanReviewer, db: Db) -> list[DocumentSyncOut]:
    """Send one approved document, or try again after a failure."""
    doc = _document(db, p, document_id)
    _entitled(p)
    conn = _connection(db, p, body.provider)
    accounting.send(db, conn, doc)
    p.audit(db, "accounting.requested", doc.id, provider=body.provider)
    db.commit()
    accounting.dispatch(p.org.id, [conn.id])
    return document_syncs(document_id, p, db)


