"""Processing and reviewing documents."""
import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.db import tenant_session
from app.core.errors import AppError
from app.core.logging import log
from app.extraction import engine, providers, reader, validate
from app.extraction.parse import CODES, canonical
from app.extraction.types import CustomSpec, Extraction, Field, Item, Note, UnreadableDocument
from app.models import (
    CustomField,
    Document,
    ExtractedField,
    FieldCorrection,
    LineItem,
    Organization,
    ValidationIssue,
    Vendor,
)
from app.services import audit, webhooks
from app.services.ai_budget import Allowance

MAX_ATTEMPTS = 3
EDITABLE = ("needs_review", "ready", "rejected")


def normalize_vendor(name: str) -> str:
    name = re.sub(r"\b(?:inc|llc|ltd|limited|gmbh|corp|corporation|co|company|plc|llp)\b\.?", "", name.lower())
    return re.sub(r"[^\w]+", " ", name).strip() or name.strip().lower()


# --- processing ----------------------------------------------------------------------------------

def process(org_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Run the pipeline for one document. Safe to deliver twice: only one worker can claim it."""
    with tenant_session(org_id) as db:
        doc = db.scalar(update(Document).where(Document.id == document_id, Document.status == "queued")
                        .values(status="processing", processing_started_at=func.now(), attempts=Document.attempts + 1)
                        .returning(Document))
        db.commit()
        if doc is None:
            return
        org = db.get_one(Organization, org_id)
        key, mime, attempt = doc.storage_key, doc.mime_type, doc.attempts
        custom = db.scalars(select(CustomField)).all()
        specs = [CustomSpec(c.key, c.label, tuple(c.aliases), c.type) for c in custom]
        use_ai = org.ai_processing_enabled and get_settings().ai_enabled and org.ai_consent_to == providers.recipients()
        db.commit()  # no transaction stays open while the document is read

        started = datetime.now(UTC)
        try:
            result = engine.run(storage.get(key), mime, specs, use_ai, Allowance(org_id) if use_ai else None)
        except UnreadableDocument as exc:
            _fail(db, document_id, attempt, exc.code, exc.message)
            return
        except Exception as exc:
            log.error("processing_error", document_id=str(document_id), attempt=attempt, error_type=type(exc).__name__,
                      exc_info=exc)
            if attempt < MAX_ATTEMPTS:
                db.execute(update(Document).where(Document.id == document_id, Document.attempts == attempt,
                                                  Document.status == "processing").values(status="queued"))
                db.commit()
                raise
            _fail(db, document_id, attempt, "processing_error",
                  "Something went wrong while reading this file. Try again, or contact support if it keeps happening.")
            return

        # Two copies finishing together must see each other in the duplicate check.
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(org_id)))))
        # Still ours? The document may have been deleted or recovered meanwhile.
        doc = db.scalar(select(Document).where(Document.id == document_id, Document.status == "processing",
                                               Document.attempts == attempt).with_for_update())
        if doc is None:
            return
        _save(db, org, doc, result, custom)
        doc.processed_at = datetime.now(UTC)
        doc.processing_ms = int((doc.processed_at - started).total_seconds() * 1000)
        audit.record(db, org_id, "document.processed", entity_id=doc.id, status=doc.status, type=doc.doc_type)
        ids = webhooks.enqueue(db, org_id, "document.processed", {"id": str(doc.id), "status": doc.status})
        db.commit()
    webhooks.dispatch(org_id, ids)
    if mime == "application/pdf" or mime.startswith("image/"):
        try:  # ready before anyone opens the document
            page_picture(key, mime, 1)
        except (UnreadableDocument, FileNotFoundError):
            pass  # shown as unavailable, or deleted meanwhile
    log.info("document_processed", document_id=str(document_id), status=doc.status, ms=doc.processing_ms)


def _fail(db: Session, document_id: uuid.UUID, attempt: int, code: str, message: str) -> None:
    doc = db.scalar(update(Document).where(Document.id == document_id, Document.attempts == attempt,
                                           Document.status == "processing")
                    .values(status="failed", error_code=code, error_message=message, processed_at=func.now())
                    .returning(Document))
    if doc is None:
        db.rollback()
        return
    audit.record(db, doc.org_id, "document.failed", entity_id=doc.id, code=code)
    ids = webhooks.enqueue(db, doc.org_id, "document.failed", {"id": str(doc.id), "code": code})
    db.commit()
    webhooks.dispatch(doc.org_id, ids)


def _save(db: Session, org: Organization, doc: Document, result: Extraction, custom: list[CustomField]) -> None:
    for table in (ExtractedField, LineItem, ValidationIssue):
        db.execute(delete(table).where(table.document_id == doc.id))
    db.expire(doc, ["fields", "line_items", "issues"])
    names = [*validate.FIELDS, *(f"custom:{c.key}" for c in custom)]
    for name in names:
        f = result.fields.get(name) or Field(None, 0)
        doc.fields.append(ExtractedField(
            org_id=org.id, name=name, value=f.value, extracted_value=f.value,
            confidence=Decimal(str(round(f.confidence, 3))) if f.value else None, page=f.page, bbox=f.bbox,
            source_text=f.source_text[:300] if f.source_text else None))
    for i, item in enumerate(result.items):
        doc.line_items.append(LineItem(org_id=org.id, position=i, description=item.description, page=item.page,
                                       **{k: _fits(getattr(item, k)) for k in ("quantity", "unit_price", "amount")}))
    doc.doc_type, doc.extractor = result.doc_type, result.extractor
    doc.page_count, doc.text_method = result.page_count, result.text_method
    cost = Decimal(str(round(result.cost_usd, 6)))
    doc.ai_cost_usd = (doc.ai_cost_usd or 0) + cost
    doc.error_code = doc.error_message = None
    _learned(db, doc)
    recheck(db, org, doc, list(result.notes))


def _learned(db: Session, doc: Document) -> None:
    """Use what this organization has already approved: a name read off a logo is believed once a person has approved a
    document from that supplier, and a receipt that prints no currency is in the supplier's usual one."""
    fields = {f.name: f for f in doc.fields}
    name = fields["vendor_name"]
    if not name.value or name.confidence < Decimal("0.5"):
        return
    vendor = db.scalar(select(Vendor).where(Vendor.org_id == doc.org_id, Vendor.normalized_name == normalize_vendor(name.value)))
    if vendor is None:
        return
    earlier = db.scalars(select(Document.currency).where(Document.vendor_id == vendor.id, Document.status == "approved",
                                                         Document.id != doc.id).order_by(Document.reviewed_at.desc()).limit(5)).all()
    if not earlier:
        return
    name.confidence = max(name.confidence, Decimal("0.95"))
    currency = fields["currency"]
    if len(earlier) > 1 and len(set(earlier)) == 1 and earlier[0] and currency.value in (None, earlier[0]) \
            and (currency.confidence or 0) < Decimal("0.9"):
        currency.value, currency.confidence = earlier[0], Decimal("0.9")
        currency.source_text = currency.source_text or f"Not printed. The last {len(earlier)} approved documents from this supplier are in {earlier[0]}."


def _fits(value: str | None) -> Decimal | None:
    number = Decimal(value) if value else None
    return number if number is not None and abs(number) < Decimal("1e14") else None


def recheck(db: Session, org: Organization, doc: Document, extra: list | None = None) -> None:
    """Re-run the business rules on current values, refresh the summary columns and the status."""
    if extra is None:  # keep what the engine noticed, unless the person has since corrected that field
        corrected = {f.name for f in doc.fields if f.corrected}
        extra = [i for i in doc.issues if i.code not in RECOMPUTED and i.field not in corrected
                 and not (i.code == "type_disagreement" and corrected)]
        extra = [i for i in extra if not (i.code == "no_line_items" and doc.line_items)]
        extra = [Note(i.code, i.message, i.field, i.severity) for i in extra]
    fields = {f.name: Field(f.value, float(f.confidence or 0), f.page, f.bbox, f.source_text) for f in doc.fields if f.value}
    items = [Item(i.description, _text(i.quantity), _text(i.unit_price), _text(i.amount)) for i in doc.line_items]
    required = {f"custom:{c.key}": c.label for c in db.scalars(select(CustomField).where(CustomField.required))}
    checked = validate.check(doc.doc_type, fields, items, required_custom=required)
    notes = [*extra, *checked.notes]
    # A correction can make the amounts agree, or stop them agreeing: that changes how far the others can be trusted.
    validate.calibrate(fields, checked, validate.disputed(extra))
    for f in doc.fields:
        if f.value and not f.corrected:
            f.confidence = Decimal(str(round(fields[f.name].confidence, 3)))

    def get(name: str) -> str | None:
        return fields[name].value if name in fields else None

    doc.vendor_name, doc.invoice_number, doc.currency = get("vendor_name"), get("invoice_number"), get("currency")
    doc.vendor_name = doc.vendor_name[:255] if doc.vendor_name else None
    doc.invoice_number = doc.invoice_number[:100] if doc.invoice_number else None
    doc.issue_date = date.fromisoformat(v) if (v := get("issue_date")) else None
    doc.due_date = date.fromisoformat(v) if (v := get("due_date")) else None
    doc.total = _fits(get("total"))

    doc.duplicate_of = _duplicate(db, doc)
    if doc.duplicate_of:
        notes.append(Note("duplicate", "Another document has the same vendor, number and total. "
                                   "Approving both could mean paying twice.", "invoice_number", "error"))
    # When the total does not add up, that question already covers every amount.
    covered = validate.AMOUNTS if any(n.code == "total_mismatch" for n in checked.notes) else ()
    low = [f for f in doc.fields if f.value and not f.corrected and f.name not in covered
           and (f.confidence or 0) < max(org.review_threshold, validate.LEAST_SURE)]
    for f in low:
        label = validate.FIELDS.get(f.name, (f.name.removeprefix("custom:"), ""))[0]
        notes.append(Note("low_confidence", f"{label} was hard to read. Please check it.", f.name))

    doc.issues.clear()
    db.flush()
    doc.issues.extend(ValidationIssue(org_id=doc.org_id, code=n.code, severity=n.severity, field=n.field,
                                      message=n.message[:500]) for n in notes)
    doc.status = "needs_review" if notes else "ready"


# Every other finding was made while reading and is kept, so that a new kind of finding cannot be lost by an edit.
RECOMPUTED = validate.CODES | {"duplicate", "low_confidence"}


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _duplicate(db: Session, doc: Document) -> uuid.UUID | None:
    if not doc.vendor_name or doc.total is None:
        return None
    query = select(Document).where(Document.id != doc.id, Document.org_id == doc.org_id, Document.total == doc.total,
                                   Document.doc_type == doc.doc_type, Document.status != "rejected")
    if doc.invoice_number:
        query = query.where(func.lower(Document.invoice_number) == doc.invoice_number.lower())
    elif doc.issue_date:  # receipts often have no number
        query = query.where(Document.issue_date == doc.issue_date, Document.invoice_number.is_(None))
    else:
        return None
    key = normalize_vendor(doc.vendor_name)
    return next((d.id for d in db.scalars(query.order_by(Document.created_at).limit(20))
                 if d.vendor_name and normalize_vendor(d.vendor_name) == key), None)


# --- review --------------------------------------------------------------------------------------

def clean_value(name: str, value: str | None, custom: dict[str, CustomField]) -> str | None:
    """Validate a value typed by a person and return its canonical form."""
    value = " ".join(value.split()) if value else None
    if not value:
        return None
    kind = custom[name[7:]].type if name.startswith("custom:") else validate.FIELDS[name][1]
    label = custom[name[7:]].label if name.startswith("custom:") else validate.FIELDS[name][0]

    def bad(message: str) -> AppError:
        return AppError(422, "invalid_value", message, fields={name: message})

    try:
        if kind == "date":
            return date.fromisoformat(value).isoformat()
        if kind == "money":
            return canonical(money_in(value))
    except (ValueError, InvalidOperation):
        want = "a date like 2026-03-31" if kind == "date" else "an amount like 1234.56"
        raise bad(f"{label} must be {want}.") from None
    if kind == "currency":
        value = value.upper()
        if value not in CODES:
            raise bad("Currency must be a three-letter code such as USD.")
    limit = {"vendor_name": 255, "invoice_number": 100}.get(name, 500)
    if len(value) > limit:
        raise bad(f"{label} is too long.")
    return value


def money_in(value: str) -> Decimal:
    number = Decimal(value.replace(",", ""))
    if not number.is_finite() or abs(number) >= Decimal("1e14") or number != round(number, 4):
        raise ValueError(value)
    return number


def lock_for_edit(db: Session, org_id: uuid.UUID, document_id: uuid.UUID, version: int) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.org_id == org_id).with_for_update())
    if doc is None:
        raise AppError(404, "not_found", "Document not found.")
    if doc.version != version:
        raise AppError(409, "stale", "Someone else changed this document. Reload to see their changes.")
    return doc


def correct(db: Session, org: Organization, doc: Document, user_id: uuid.UUID | None, changes: dict[str, str | None],
            items: list[dict] | None, doc_type: str | None) -> list[str]:
    """Apply a reviewer's corrections. Returns the names of what changed."""
    if doc.status not in EDITABLE:
        raise AppError(409, "not_editable", "Reopen this document before changing it."
                       if doc.status == "approved" else "This document cannot be edited right now.")
    custom = {c.key: c for c in db.scalars(select(CustomField))}
    fields = {f.name: f for f in doc.fields}
    changed: list[str] = []

    def log_change(name: str, old: str | None, new: str | None) -> None:
        changed.append(name)
        db.add(FieldCorrection(org_id=doc.org_id, document_id=doc.id, user_id=user_id, field=name, old_value=old,
                               new_value=new))

    for name, raw in changes.items():
        if name not in validate.FIELDS and not (name.startswith("custom:") and name[7:] in custom):
            raise AppError(422, "unknown_field", f"Unknown field: {name[:40]}")
        value = clean_value(name, raw, custom)
        field = fields.get(name)
        if field is None:
            field = ExtractedField(org_id=doc.org_id, name=name)
            doc.fields.append(field)
        if value != field.value:
            log_change(name, field.value, value)
            field.value = value
        field.corrected = True  # also when unchanged: the person has confirmed it
    if doc_type and doc_type != doc.doc_type:
        log_change("doc_type", doc.doc_type, doc_type)
        doc.doc_type = doc_type
    if items is not None:
        old = [(i.description, i.quantity, i.unit_price, i.amount) for i in doc.line_items]
        new = [(i["description"], i["quantity"], i["unit_price"], i["amount"]) for i in items]
        if old != new:
            log_change("line_items", f"{len(old)} lines", f"{len(new)} lines")
            doc.line_items.clear()
            db.flush()
            doc.line_items.extend(LineItem(org_id=doc.org_id, position=n, **i) for n, i in enumerate(items))
    recheck(db, org, doc)
    doc.version += 1
    return changed


BLOCKING = {"missing_field", "unknown_type"}


def approve(db: Session, doc: Document, user_id: uuid.UUID, acknowledge: bool) -> None:
    if doc.status not in ("needs_review", "ready"):
        raise AppError(409, "not_reviewable", "Only a document waiting for review can be approved.")
    errors = [i for i in doc.issues if i.severity == "error"]
    if any(i.code in BLOCKING and doc.doc_type in (*validate.REQUIRED, "other") for i in errors):
        raise AppError(409, "incomplete", "Fill in the missing details before approving.")
    if errors and not acknowledge:
        raise AppError(409, "unresolved_issues", "This document has unresolved problems. Fix them, or confirm that you "
                       "have checked them.")
    doc.status, doc.reviewed_by, doc.reviewed_at = "approved", user_id, datetime.now(UTC)
    doc.rejection_reason = None
    doc.version += 1
    if doc.vendor_name:
        doc.vendor_id = _vendor(db, doc).id


def _vendor(db: Session, doc: Document) -> Vendor:
    key = normalize_vendor(doc.vendor_name)
    db.execute(insert(Vendor).values(id=uuid.uuid4(), org_id=doc.org_id, name=doc.vendor_name, normalized_name=key)
               .on_conflict_do_nothing(index_elements=["org_id", "normalized_name"]))
    return db.scalar(select(Vendor).where(Vendor.org_id == doc.org_id, Vendor.normalized_name == key))


def reject(doc: Document, user_id: uuid.UUID, reason: str) -> None:
    if doc.status not in ("needs_review", "ready"):
        raise AppError(409, "not_reviewable", "Only a document waiting for review can be rejected.")
    doc.status, doc.reviewed_by, doc.reviewed_at = "rejected", user_id, datetime.now(UTC)
    doc.rejection_reason = reason
    doc.version += 1


def reopen(db: Session, org: Organization, doc: Document) -> None:
    if doc.status not in ("approved", "rejected"):
        raise AppError(409, "not_reopenable", "Only an approved or rejected document can be reopened.")
    doc.reviewed_by = doc.reviewed_at = doc.rejection_reason = doc.vendor_id = None
    recheck(db, org, doc)
    doc.version += 1


# --- deletion and upkeep -------------------------------------------------------------------------

def page_picture(key: str, mime: str, number: int) -> bytes | None:
    """Rendered once, then kept encrypted beside the original."""
    try:
        return storage.get(f"{key}.p{number}")
    except FileNotFoundError:
        data = reader.picture(storage.get(key), mime, number)
        if data:
            storage.put(f"{key}.p{number}", data)
        return data


def delete_files(key: str, pages: int | None) -> None:
    for n in range(1, (pages or 1) + 1):
        storage.delete(f"{key}.p{n}")
    storage.delete(key)


def remove(db: Session, doc: Document) -> None:
    """Delete the stored files, then the record and everything extracted from it. The caller commits."""
    delete_files(doc.storage_key, doc.page_count)
    db.delete(doc)


def apply_retention(org_id: uuid.UUID, days: int) -> int:
    count = 0
    with tenant_session(org_id) as db:
        cutoff = func.now() - func.make_interval(0, 0, 0, days)
        for doc in db.scalars(select(Document).where(Document.org_id == org_id, Document.created_at < cutoff)).all():
            audit.record(db, org_id, "document.expired", entity_id=doc.id, retention_days=days)
            remove(db, doc)
            db.commit()
            count += 1
    return count


def recover_stuck(org_id: uuid.UUID) -> list[uuid.UUID]:
    """Requeue documents whose worker died or whose queue message was lost."""
    with tenant_session(org_id) as db:
        stale = or_(
            (Document.status == "processing") & (Document.processing_started_at < func.now() - func.make_interval(0, 0, 0, 0, 0, 20)),
            (Document.status == "queued") & (func.coalesce(Document.processing_started_at, Document.created_at)
                                            < func.now() - func.make_interval(0, 0, 0, 0, 0, 30)))
        docs = db.scalars(select(Document).where(Document.org_id == org_id, stale).with_for_update(skip_locked=True)).all()
        requeue = []
        for doc in docs:
            if doc.status == "processing" and doc.attempts >= MAX_ATTEMPTS:
                doc.status, doc.error_code = "failed", "processing_error"
                doc.error_message = "Reading this file was interrupted several times. Try again, or contact support."
                audit.record(db, org_id, "document.failed", entity_id=doc.id, code="processing_error")
            else:
                doc.status, doc.processing_started_at = "queued", func.now()  # wait another 15 minutes before repeating
                requeue.append(doc.id)
        db.commit()
    return requeue
