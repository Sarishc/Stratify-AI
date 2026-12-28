"""Connections to customers' accounting systems, and the queue of approved documents on their way there."""
import json
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta

from redis.exceptions import LockError
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db import tenant_session
from app.core.errors import AppError
from app.core.logging import log
from app.core.redis import client as redis_client
from app.core.security import decrypt, digest, encrypt
from app.models import AccountingConnection, AccountingSync, Document, Organization
from app.services import audit, ledgers
from app.services.ledgers import PROVIDERS, Job, Provider, Reconnect, Refused, Tokens, TryLater, Unauthorized
from app.services.plans import effective_plan
from app.workers import queue

RETRY_MINUTES = (1, 5, 30, 120, 720)
STATE_SECONDS = 600
DRAIN_SECONDS = 60  # then give the worker back to documents waiting to be read


def provider(name: str) -> Provider:
    p = PROVIDERS.get(name)
    if p is None or p.credentials is None:
        raise AppError(404, "not_available", "This connection is not set up on this installation.")
    return p


# --- connecting ----------------------------------------------------------------------------------

def start(org_id: uuid.UUID, user_id: uuid.UUID, name: str) -> str:
    """The provider's own sign-in page. The state is single use, and only this person in this organization can redeem it."""
    state = secrets.token_urlsafe(32)
    redis_client.set(f"connect:{digest(state)}", json.dumps([str(org_id), str(user_id), name]), ex=STATE_SECONDS)
    return provider(name).authorize_url(state)


def finish(db: Session, org_id: uuid.UUID, user_id: uuid.UUID, name: str, state: str, code: str, company: str | None) -> AccountingConnection:
    held = redis_client.getdel(f"connect:{digest(state)}")
    if held is None or json.loads(held) != [str(org_id), str(user_id), name]:
        raise AppError(409, "connect_expired", "This connection attempt has expired or was started elsewhere. Please start again.")
    p = provider(name)
    known = _find(db, org_id, name)
    db.commit()  # nothing stays locked while the provider is asked
    with spoken(p):
        tokens = p.exchange(code)
        companies = p.companies(tokens, company, known)
    if not companies:
        raise AppError(409, "no_company", f"That {p.label} account has no organisation to connect.")

    conn = _find(db, org_id, name, lock=True)
    if conn is None:
        conn = AccountingConnection(id=uuid.uuid4(), org_id=org_id, provider=name, status="setup", settings={}, auto_send=False)
        db.add(conn)
    conn.connected_by, conn.connected_at = user_id, datetime.now(UTC)
    _keep(conn, tokens)
    if len(companies) == 1:
        use_company(db, conn, companies[0])
    else:
        conn.settings = conn.settings | {"companies": [{"id": c.id, "name": c.name} for c in companies]}
        conn.status = "setup"
    return conn


def use_company(db: Session, conn: AccountingConnection, company: ledgers.Company) -> None:
    if conn.external_id != company.id:
        # Accounts, tax codes and what was already sent all belong to the other company.
        db.execute(delete(AccountingSync).where(AccountingSync.connection_id == conn.id))
        conn.settings, conn.auto_send = {}, False
    conn.external_id, conn.external_name = company.id, company.name[:200]
    conn.settings = {k: v for k, v in conn.settings.items() if k != "companies"} | company.settings
    conn.status = status_of(conn)


def status_of(conn: AccountingConnection) -> str:
    ready = conn.external_id and "companies" not in conn.settings and (
        conn.settings.get("account_id") or not PROVIDERS[conn.provider].needs_account)
    return "active" if ready else "setup"


def _find(db: Session, org_id: uuid.UUID, name: str, lock: bool = False) -> AccountingConnection | None:
    q = select(AccountingConnection).where(AccountingConnection.org_id == org_id, AccountingConnection.provider == name)
    return db.scalar(q.with_for_update().execution_options(populate_existing=True) if lock else q)


def _keep(conn: AccountingConnection, tokens: Tokens) -> None:
    conn.tokens_encrypted = encrypt(json.dumps([tokens.access, tokens.refresh]).encode()).decode()
    conn.token_expires_at = tokens.expires_at


def tokens_of(conn: AccountingConnection) -> Tokens:
    access, refresh = json.loads(decrypt(conn.tokens_encrypted.encode()))
    return Tokens(access, refresh, conn.token_expires_at)


class spoken:
    """Turn a provider's failure into an answer for the person waiting."""

    def __init__(self, p: Provider):
        self.p = p

    def __enter__(self):
        return self

    def __exit__(self, _type, exc, _tb):
        if isinstance(exc, (Reconnect, Unauthorized)):
            raise AppError(409, "reconnect", f"{self.p.label} did not give permission. Please connect again.") from exc
        if isinstance(exc, Refused):
            raise AppError(409, "provider_refused", f"{self.p.label}: {exc}.".replace("..", ".")) from exc
        if isinstance(exc, TryLater):
            raise AppError(503, "provider_unavailable", f"{self.p.label} is not answering properly. Please try again in a few minutes.") from exc
        return False


def _access(org_id: uuid.UUID, conn_id: uuid.UUID, rejected: str | None = None) -> str:
    """A working access token. Refreshing replaces the refresh token as well, so only one worker may do it at a time."""
    with tenant_session(org_id) as db:
        conn = db.scalar(select(AccountingConnection).where(AccountingConnection.id == conn_id).with_for_update())
        if conn is None or not conn.tokens_encrypted:
            raise Reconnect
        tokens = tokens_of(conn)
        if tokens.access != rejected and tokens.expires_at > datetime.now(UTC) + timedelta(minutes=2):
            return tokens.access
        tokens = PROVIDERS[conn.provider].refresh(tokens.refresh)
        _keep(conn, tokens)
        db.commit()
        return tokens.access


def ask(org_id: uuid.UUID, conn: AccountingConnection, question):
    """Run `question(token)`, renewing the token once if it is turned down."""
    try:
        token = _access(org_id, conn.id)
        try:
            return question(token)
        except Unauthorized:
            return question(_access(org_id, conn.id, rejected=token))
    except (Reconnect, Unauthorized) as exc:
        with tenant_session(org_id) as db:
            row = db.scalar(select(AccountingConnection).where(AccountingConnection.id == conn.id).with_for_update())
            if row and row.status in ("active", "setup"):
                row.status = "broken"
                audit.record(db, org_id, "accounting.broken", entity_id=conn.id, provider=conn.provider)
                db.commit()
        raise Reconnect from exc


def disconnect(conn: AccountingConnection) -> bool:
    """Forget the permission here, and ask the provider to end it there. True if the provider confirmed."""
    told = False
    if conn.tokens_encrypted:
        p = PROVIDERS[conn.provider]
        try:
            tokens = tokens_of(conn)
            if tokens.expires_at < datetime.now(UTC) + timedelta(minutes=1):
                tokens = p.refresh(tokens.refresh)
            p.disconnect(tokens, conn)
            told = True
        except (Refused, TryLater, Unauthorized, Reconnect) as exc:
            log.warning("accounting_revoke_failed", provider=conn.provider, error_type=type(exc).__name__)
    conn.tokens_encrypted = conn.token_expires_at = None
    conn.status, conn.auto_send = "disconnected", False
    return told


# --- sending -------------------------------------------------------------------------------------

def _queue_rows(db: Session, conn: AccountingConnection, ids: list[uuid.UUID]) -> int:
    if not ids:
        return 0
    return len(db.execute(insert(AccountingSync).values([
        {"id": uuid.uuid4(), "org_id": conn.org_id, "connection_id": conn.id, "document_id": i, "request_key": ledgers.new_key()} for i in ids])
        .on_conflict_do_nothing(index_elements=["connection_id", "document_id"]).returning(AccountingSync.id)).all())


def enqueue_approved(db: Session, org: Organization, doc: Document) -> list[uuid.UUID]:
    """In the approval's own transaction. Returns the connections that now have work."""
    if not effective_plan(org).integrations:
        return []
    busy = []
    for conn in db.scalars(select(AccountingConnection).where(AccountingConnection.org_id == org.id,
                                                              AccountingConnection.auto_send, AccountingConnection.status.in_(("active", "broken")))):
        if doc.doc_type in PROVIDERS[conn.provider].doc_types and _queue_rows(db, conn, [doc.id]):
            busy.append(conn.id)
    return busy


def send(db: Session, conn: AccountingConnection, doc: Document) -> None:
    """A person asks for one document to be sent, or tried again."""
    p = PROVIDERS[conn.provider]
    if conn.status != "active":
        raise AppError(409, "not_connected", f"{p.label} is not connected. An administrator can connect it under Settings.")
    if doc.status != "approved":
        raise AppError(409, "not_approved", "Only approved documents can be sent.")
    if doc.doc_type not in p.doc_types:
        raise AppError(409, "wrong_type", f"{p.label} takes invoices and credit notes only.")
    if _queue_rows(db, conn, [doc.id]):
        return
    row = db.scalar(select(AccountingSync).where(AccountingSync.connection_id == conn.id, AccountingSync.document_id == doc.id).with_for_update())
    if row and row.status == "sent":
        raise AppError(409, "already_sent", f"This document is already in {p.label}.")
    if row and row.status == "failed":
        row.status, row.attempts, row.next_attempt_at, row.message = "pending", 0, None, None
        # A new key, because the provider may repeat its old refusal for the old one.
        # `maybe_sent` stays, so an unanswered earlier try is still looked for first.
        row.request_key = ledgers.new_key()


def send_waiting(db: Session, conn: AccountingConnection, limit: int = 500) -> int:
    """Queue approved documents that were never sent, oldest first."""
    sent = select(AccountingSync.document_id).where(AccountingSync.connection_id == conn.id)
    ids = db.scalars(select(Document.id).where(
        Document.org_id == conn.org_id, Document.status == "approved", Document.doc_type.in_(PROVIDERS[conn.provider].doc_types),
        Document.id.not_in(sent)).order_by(Document.reviewed_at).limit(limit)).all()
    return _queue_rows(db, conn, list(ids))


def dispatch(org_id: uuid.UUID, conn_ids: list[uuid.UUID]) -> None:
    for i in conn_ids:
        queue.sync_accounting(org_id, i)


def _waiting():
    now = datetime.now(UTC)
    return (AccountingSync.status == "pending") & or_(AccountingSync.next_attempt_at.is_(None), AccountingSync.next_attempt_at <= now)


def due(org_id: uuid.UUID) -> list[uuid.UUID]:
    with tenant_session(org_id) as db:
        if not effective_plan(db.get_one(Organization, org_id)).integrations:
            return []
        return list(db.scalars(select(AccountingConnection.id).where(
            AccountingConnection.org_id == org_id, AccountingConnection.status == "active",
            select(AccountingSync.id).where(AccountingSync.connection_id == AccountingConnection.id, _waiting()).exists())))


def sync(org_id: uuid.UUID, conn_id: uuid.UUID) -> None:
    """Send what is waiting for one connection, one document at a time: two at once could create the same supplier twice."""
    lock = redis_client.lock(f"accounting:{conn_id}", timeout=900)
    if not lock.acquire(blocking=False):
        return  # whoever holds it will see the new rows, or the scheduler will
    more, end = True, time.monotonic() + DRAIN_SECONDS
    try:
        while more and time.monotonic() < end:
            more = _send_next(org_id, conn_id)
    finally:
        try:
            lock.release()
        except LockError:
            log.warning("accounting_lock_expired", connection_id=str(conn_id))
    if more:
        queue.sync_accounting(org_id, conn_id)


def _send_next(org_id: uuid.UUID, conn_id: uuid.UUID) -> bool:
    """Returns whether to carry on with the next one."""
    with tenant_session(org_id) as db:
        conn = db.get(AccountingConnection, conn_id)
        if conn is None or conn.status != "active" or not effective_plan(db.get_one(Organization, org_id)).integrations:
            return False
        row = db.scalar(select(AccountingSync).where(AccountingSync.connection_id == conn_id, _waiting())
                        .order_by(AccountingSync.created_at).limit(1).with_for_update(skip_locked=True))
        if row is None:
            return False
        doc = db.get(Document, row.document_id)
        if doc.status != "approved":  # reopened while it waited; approving it again queues it again
            db.delete(row)
            db.commit()
            return True
        version = doc.version
        _ = doc.fields, doc.line_items  # loaded now, because nothing is held while the provider answers
        row.attempts += 1
        attempt, earlier, sync_id, key = row.attempts, row.maybe_sent, row.id, row.request_key
        row.maybe_sent = True  # until we know better: this process could stop at any point
        row.next_attempt_at = datetime.now(UTC) + timedelta(minutes=5)
        db.commit()

        p, sent, problem, carry_on, blameless = PROVIDERS[conn.provider], None, None, True, False
        try:
            sent = ask(org_id, conn, lambda token: p.send(Job(token, conn, doc, key, earlier)))
        except Reconnect:
            problem, carry_on = TryLater("Permission has ended. Connect again to continue", clean=True), False
            blameless = True
        except Refused as exc:
            problem = exc
        except TryLater as exc:
            problem, carry_on, blameless = exc, False, exc.after is not None

        db.expire_all()
        row = db.scalar(select(AccountingSync).where(AccountingSync.id == sync_id).with_for_update())
        if row is None:  # the document or connection was deleted meanwhile
            log.warning("accounting_record_gone", sync_id=str(sync_id), sent=sent is not None)
            return carry_on
        if sent:
            row.status, row.external_id, row.external_url, row.message = "sent", sent.id[:120], sent.url, sent.note
            row.sent_at, row.document_version, row.next_attempt_at = datetime.now(UTC), version, None
            audit.record(db, org_id, "accounting.sent", entity_id=row.document_id, provider=conn.provider)
        else:
            row.message = str(problem)[:400]
            if isinstance(problem, Refused) or problem.clean:
                row.maybe_sent = earlier
            if blameless:
                row.attempts -= 1  # being told to wait is not this document's fault
            if isinstance(problem, Refused) or not blameless and attempt > len(RETRY_MINUTES):
                row.status, row.next_attempt_at = "failed", None
                audit.record(db, org_id, "accounting.failed", entity_id=row.document_id, provider=conn.provider)
            elif blameless:
                row.next_attempt_at = datetime.now(UTC) + timedelta(seconds=problem.after) if problem.after else None
            else:
                row.next_attempt_at = datetime.now(UTC) + timedelta(minutes=RETRY_MINUTES[attempt - 1])
        db.commit()
        log.info("accounting_attempt", provider=conn.provider, sync_id=str(sync_id), attempt=attempt, ok=sent is not None,
                 error_type=type(problem).__name__ if problem else None)
        return carry_on
