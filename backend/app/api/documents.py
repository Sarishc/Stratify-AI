"""Documents: upload, library, preview, review, export."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from app.api.deps import Admin, Db, HumanReviewer, Principal, Reviewer, Viewer
from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.extraction import reader, validate
from app.extraction.types import UnreadableDocument
from app.models import AuditEvent, Comment, CustomField, Document, FieldCorrection, Membership, Organization, User
from app.services import accounting, documents, exports, intake, webhooks
from app.services.search import DocType, FilterQuery, Status, query, where
from app.workers import queue

router = APIRouter(tags=["Documents"])
SHEETS = (intake.XLSX, "text/csv")
MAX_EXPORT = 5000


class DocumentRow(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    status: Status
    doc_type: DocType | None
    vendor_name: str | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    currency: str | None
    total: Decimal | None
    issue_count: int
    assigned_to: uuid.UUID | None
    error_message: str | None
    source: str
    created_at: datetime


class DocumentPage(BaseModel):
    items: list[DocumentRow]
    total: int


class FieldOut(BaseModel):
    name: str
    label: str
    type: str
    value: str | None
    extracted_value: str | None
    confidence: Decimal | None
    page: int | None
    bbox: list[float] | None
    basis: str | None = Field(description="Where the value came from, when it is not printed on the document")
    corrected: bool
    required: bool


class LineOut(BaseModel):
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None
    page: int | None


class IssueOut(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    field: str | None
    message: str


class DocumentOut(DocumentRow):
    version: int
    page_count: int | None
    text_method: str | None
    extractor: str | None
    processing_ms: int | None
    ai_cost_usd: Decimal
    duplicate_of: uuid.UUID | None
    uploaded_by: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    rejection_reason: str | None
    fields: list[FieldOut]
    line_items: list[LineOut]
    issues: list[IssueOut]


class UploadResult(BaseModel):
    filename: str
    outcome: Literal["accepted", "duplicate", "rejected"]
    document_id: uuid.UUID | None = None
    code: str | None = None
    message: str | None = None


Money = Annotated[Decimal, Field(max_digits=18, decimal_places=4, allow_inf_nan=False)]


class LineIn(BaseModel):
    description: str | None = Field(None, max_length=1000)
    quantity: Money | None = None
    unit_price: Money | None = None
    amount: Money | None = None

    @field_validator("quantity", "unit_price", "amount", mode="before")
    @classmethod
    def _blank(cls, v):
        return None if v == "" else v


class CorrectionIn(BaseModel):
    version: int
    fields: dict[str, str | None] = Field(default_factory=dict, max_length=60)
    line_items: list[LineIn] | None = Field(None, max_length=500)
    doc_type: DocType | None = None


class VersionIn(BaseModel):
    version: int


class ApproveIn(VersionIn):
    acknowledge_issues: bool = False


class RejectIn(VersionIn):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AssignIn(BaseModel):
    user_id: uuid.UUID | None


class CommentIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class HistoryItem(BaseModel):
    kind: Literal["comment", "correction", "event"]
    at: datetime
    actor: str
    text: str | None = None
    field: str | None = None
    old_value: str | None = None
    new_value: str | None = None


def _get(db: Db, p: Principal, document_id: uuid.UUID) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.org_id == p.org.id)
                    .options(selectinload(Document.fields), selectinload(Document.line_items), selectinload(Document.issues)))
    if doc is None:
        raise not_found("Document")
    return doc


def _row(doc: Document) -> dict:
    keys = DocumentRow.model_fields.keys() - {"issue_count"}
    return {k: getattr(doc, k) for k in keys} | {"issue_count": len(doc.issues)}


def _out(db: Db, doc: Document) -> DocumentOut:
    custom = db.scalars(select(CustomField).order_by(CustomField.created_at)).all()
    specs = [(n, label, kind, n in validate.REQUIRED.get(doc.doc_type, ())) for n, (label, kind) in validate.FIELDS.items()]
    specs += [(f"custom:{c.key}", c.label, c.type, c.required) for c in custom]
    have = {f.name: f for f in doc.fields}
    fields = []
    for name, label, kind, required in specs if doc.doc_type else []:
        f = have.get(name)
        fields.append(FieldOut(name=name, label=label, type=kind, required=required, value=f.value if f else None,
                               extracted_value=f.extracted_value if f else None, confidence=f.confidence if f else None,
                               page=f.page if f else None, bbox=f.bbox if f else None, corrected=bool(f and f.corrected),
                               basis=f.source_text if f and not f.corrected and (f.source_text or "").startswith("Not printed") else None))
    people = dict(db.execute(select(User.id, User.full_name).where(
        User.id.in_([i for i in (doc.uploaded_by, doc.reviewed_by) if i]))).all())
    keys = DocumentOut.model_fields.keys() - DocumentRow.model_fields.keys() - {
        "fields", "line_items", "issues", "uploaded_by", "reviewed_by"}
    return DocumentOut(**_row(doc), **{k: getattr(doc, k) for k in keys}, fields=fields,
                       uploaded_by=people.get(doc.uploaded_by), reviewed_by=people.get(doc.reviewed_by),
                       line_items=[LineOut.model_validate(i, from_attributes=True) for i in doc.line_items],
                       issues=[IssueOut.model_validate(i, from_attributes=True) for i in
                               sorted(doc.issues, key=lambda i: (i.severity, i.code))])


# --- upload and library --------------------------------------------------------------------------

@router.post("/documents", status_code=202)
def upload(p: Reviewer, db: Db, files: Annotated[list[UploadFile], File(description="1 to 20 files")]) -> list[UploadResult]:
    """Accept up to 20 files. Each is judged on its own: one bad file does not stop the others."""
    rate_limit("upload", str(p.org.id), 120, 60)
    if len(files) > 20:
        raise AppError(422, "too_many_files", "Upload at most 20 files at a time.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    results = []
    for f in files:
        name = intake.clean_name(f.filename)
        try:
            accepted = intake.accept(db, p, name, f.file.read(limit + 1))
            db.commit()
        except AppError as exc:
            db.rollback()
            results.append(UploadResult(filename=name, outcome="rejected", code=exc.code, message=exc.message))
            continue
        if accepted.created:
            queue.process_document(p.org.id, accepted.document.id)
            results.append(UploadResult(filename=name, outcome="accepted", document_id=accepted.document.id))
        else:
            results.append(UploadResult(filename=name, outcome="duplicate", document_id=accepted.document.id, code="duplicate_file",
                                        message="This exact file was uploaded before."))
    return results


@router.get("/documents")
def list_documents(p: Viewer, db: Db, f: FilterQuery, limit: Annotated[int, Query(ge=1, le=100)] = 25,
                   offset: Annotated[int, Query(ge=0, le=100_000)] = 0) -> DocumentPage:
    docs = db.scalars(query(f, p.org.id).options(selectinload(Document.issues)).limit(limit).offset(offset))
    return DocumentPage(items=[DocumentRow(**_row(d)) for d in docs],
                        total=db.scalar(select(func.count()).select_from(Document).where(*where(f, p.org.id))))


@router.get("/documents/export")
def export(p: Viewer, db: Db, f: FilterQuery, format: Literal["csv", "xlsx", "json"] = "csv",
           rows: Literal["documents", "line_items"] = "documents") -> Response:
    """Download documents matching the filters. Without a status filter, only approved ones."""
    f.status = f.status or ["approved"]
    count = db.scalar(select(func.count()).select_from(Document).where(*where(f, p.org.id)))
    if count > MAX_EXPORT:
        raise AppError(413, "export_too_large", f"This export has {count:,} documents. The limit is {MAX_EXPORT:,}; narrow the dates.")
    docs = db.scalars(query(f, p.org.id).options(selectinload(Document.fields), selectinload(Document.line_items))).all()
    custom = list(db.scalars(select(CustomField).order_by(CustomField.created_at)))
    records = [exports.record(d, custom) for d in docs]
    items = [ln for d in docs for ln in exports.lines(d)]
    if format == "json":
        body, mime = exports.to_json(docs, custom), "application/json"
    elif format == "xlsx":
        body, mime = exports.to_xlsx(exports.header(custom), records, items), intake.XLSX
    elif rows == "line_items":
        body, mime = exports.to_csv(exports.LINES, items), "text/csv; charset=utf-8"
    else:
        body, mime = exports.to_csv(exports.header(custom), records), "text/csv; charset=utf-8"
    p.audit(db, "documents.exported", format=format, count=count)
    db.commit()
    name = f"stratify-{rows.replace('_', '-')}-{date.today().isoformat()}.{format}"
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"',
                                                    "Cache-Control": "private, no-store"})


@router.get("/documents/{document_id}")
def get_document(document_id: uuid.UUID, p: Viewer, db: Db) -> DocumentOut:
    return _out(db, _get(db, p, document_id))


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, p: Admin, db: Db) -> None:
    """Permanently delete the file and everything extracted from it. The audit entry remains."""
    doc = _get(db, p, document_id)
    p.audit(db, "document.deleted", doc.id)
    ids = webhooks.enqueue(db, p.org.id, "document.deleted", {"id": str(doc.id)})
    documents.remove(db, doc)
    db.commit()
    webhooks.dispatch(p.org.id, ids)


@router.post("/documents/{document_id}/retry", status_code=202)
def retry(document_id: uuid.UUID, p: Reviewer, db: Db) -> DocumentRow:
    """Process a failed document again, or re-extract one that has not been approved."""
    rate_limit("retry", str(p.org.id), 30, 60)
    doc = documents.lock_for_edit(db, p.org.id, document_id, _get(db, p, document_id).version)
    if doc.status not in ("failed", "needs_review", "ready"):
        raise AppError(409, "not_retryable", "This document cannot be processed again right now.")
    doc.status, doc.attempts, doc.processing_started_at = "queued", 0, None
    doc.error_code = doc.error_message = None
    doc.version += 1
    p.audit(db, "document.reprocessed", doc.id)
    db.commit()
    queue.process_document(p.org.id, doc.id)
    return DocumentRow(**_row(doc))


# --- viewing -------------------------------------------------------------------------------------

PRIVATE = {"Cache-Control": "private, max-age=300"}


@router.get("/documents/{document_id}/file")
def download(document_id: uuid.UUID, p: Viewer, db: Db) -> Response:
    """The original file, always as a download so that it never runs in the page."""
    doc = _get(db, p, document_id)
    p.audit(db, "document.downloaded", doc.id)
    db.commit()
    ext = next(iter(sorted(intake.EXTENSIONS[doc.mime_type])))
    return Response(storage.get(doc.storage_key), media_type="application/octet-stream",
                    headers=PRIVATE | {"Content-Disposition": f'attachment; filename="{doc.id}{ext}"'})


@router.get("/documents/{document_id}/pages/{page}")
def page_image(document_id: uuid.UUID, page: int, p: Viewer, db: Db) -> Response:
    """One page as an image. Rendering here means active content in a PDF never reaches the browser."""
    doc = _get(db, p, document_id)
    key, mime, pages = doc.storage_key, doc.mime_type, doc.page_count
    db.rollback()  # no transaction stays open while a page is drawn
    if page < 1 or page > (pages or 1):
        raise not_found("Page")
    try:
        data = documents.page_picture(key, mime, page)
    except UnreadableDocument as exc:
        raise AppError(422, exc.code, exc.message) from exc
    if data is None:
        raise not_found("Page")
    if db.scalar(select(Document.id).where(Document.id == document_id)) is None:  # deleted while it was drawn
        documents.delete_files(key, max(page, pages or 1))
        raise not_found("Document")
    return Response(data, media_type="image/png" if mime == "application/pdf" else "image/jpeg", headers=PRIVATE)


@router.get("/documents/{document_id}/sheet")
def sheet(document_id: uuid.UUID, p: Viewer, db: Db) -> list[list[str]]:
    """The first 200 rows of a spreadsheet."""
    doc = _get(db, p, document_id)
    if doc.mime_type not in SHEETS:
        raise not_found("Sheet")
    try:
        return reader.rows(storage.get(doc.storage_key), doc.mime_type)[:200]
    except UnreadableDocument as exc:
        raise AppError(422, exc.code, exc.message) from exc


# --- review --------------------------------------------------------------------------------------

@router.patch("/documents/{document_id}")
def correct(document_id: uuid.UUID, body: CorrectionIn, p: HumanReviewer, db: Db) -> DocumentOut:
    """Save corrections. Rules run again, and the original extracted values are kept."""
    doc = documents.lock_for_edit(db, p.org.id, document_id, body.version)
    items = None if body.line_items is None else [i.model_dump() for i in body.line_items]
    changed = documents.correct(db, p.org, doc, p.user.id, body.fields, items, body.doc_type)
    p.audit(db, "document.corrected" if changed else "document.checked", doc.id, fields=changed)
    db.commit()
    return _out(db, _get(db, p, document_id))


@router.post("/documents/{document_id}/approve")
def approve(document_id: uuid.UUID, body: ApproveIn, p: HumanReviewer, db: Db) -> DocumentOut:
    """Approve the record. This marks data as checked; it never pays anyone."""
    doc = documents.lock_for_edit(db, p.org.id, document_id, body.version)
    open_issues = sorted({i.code for i in doc.issues})
    documents.approve(db, doc, p.user.id, body.acknowledge_issues)
    p.audit(db, "document.approved", doc.id, acknowledged=open_issues)
    return _finish(db, p, doc, "document.approved")


class ReviewTimeIn(BaseModel):
    seconds: int = Field(ge=1, le=900)


@router.post("/documents/{document_id}/review-time", status_code=204)
def review_time(document_id: uuid.UUID, body: ReviewTimeIn, p: HumanReviewer, db: Db) -> None:
    """Seconds someone just spent working on an open document. For the value report; it changes nothing else."""
    _get(db, p, document_id)
    db.execute(update(Document).where(Document.id == document_id, Document.org_id == p.org.id, Document.status.in_(("needs_review", "ready")))
               .values(review_seconds=func.least(func.coalesce(Document.review_seconds, 0) + body.seconds, 86_400)))
    db.commit()


@router.post("/documents/{document_id}/reject")
def reject(document_id: uuid.UUID, body: RejectIn, p: HumanReviewer, db: Db) -> DocumentOut:
    doc = documents.lock_for_edit(db, p.org.id, document_id, body.version)
    documents.reject(doc, p.user.id, body.reason)
    p.audit(db, "document.rejected", doc.id)
    return _finish(db, p, doc, "document.rejected")


def _finish(db: Db, p: Principal, doc: Document, event: str) -> DocumentOut:
    ids = webhooks.enqueue(db, p.org.id, event, {"id": str(doc.id), "status": doc.status})
    connections = accounting.enqueue_approved(db, p.org, doc) if event == "document.approved" else []
    db.commit()
    webhooks.dispatch(p.org.id, ids)
    accounting.dispatch(p.org.id, connections)
    return _out(db, _get(db, p, doc.id))


@router.post("/documents/{document_id}/reopen")
def reopen(document_id: uuid.UUID, body: VersionIn, p: HumanReviewer, db: Db) -> DocumentOut:
    doc = documents.lock_for_edit(db, p.org.id, document_id, body.version)
    documents.reopen(db, db.get_one(Organization, p.org.id), doc)
    p.audit(db, "document.reopened", doc.id)
    db.commit()
    return _out(db, _get(db, p, document_id))


@router.put("/documents/{document_id}/assignee", status_code=204)
def assign(document_id: uuid.UUID, body: AssignIn, p: HumanReviewer, db: Db) -> None:
    doc = _get(db, p, document_id)
    if body.user_id:
        role = db.scalar(select(Membership.role).where(Membership.org_id == p.org.id, Membership.user_id == body.user_id))
        if role not in ("owner", "admin", "reviewer"):
            raise AppError(422, "invalid_assignee", "Choose a member who can review documents.")
    doc.assigned_to = body.user_id
    p.audit(db, "document.assigned", doc.id, user_id=str(body.user_id) if body.user_id else None)
    db.commit()


@router.post("/documents/{document_id}/comments", status_code=201)
def comment(document_id: uuid.UUID, body: CommentIn, p: HumanReviewer, db: Db) -> HistoryItem:
    doc = _get(db, p, document_id)
    row = Comment(org_id=p.org.id, document_id=doc.id, user_id=p.user.id, body=body.body)
    db.add(row)
    db.commit()
    db.refresh(row)
    return HistoryItem(kind="comment", at=row.created_at, actor=p.label, text=row.body)


@router.get("/documents/{document_id}/history")
def history(document_id: uuid.UUID, p: Viewer, db: Db) -> list[HistoryItem]:
    """Comments, corrections and events, newest first."""
    doc = _get(db, p, document_id)
    names = {n: label for n, (label, _) in validate.FIELDS.items()} | {"doc_type": "Document type", "line_items": "Line items"}
    names |= {f"custom:{c.key}": c.label for c in db.scalars(select(CustomField))}
    out = [HistoryItem(kind="event", at=e.created_at, actor=e.actor_label, text=e.action) for e in db.scalars(
        select(AuditEvent).where(AuditEvent.org_id == p.org.id, AuditEvent.entity_id == doc.id))]
    for c, who in db.execute(select(Comment, User.full_name).outerjoin(User, User.id == Comment.user_id)
                             .where(Comment.document_id == doc.id)):
        out.append(HistoryItem(kind="comment", at=c.created_at, actor=who or "Former member", text=c.body))
    for c, who in db.execute(select(FieldCorrection, User.full_name).outerjoin(User, User.id == FieldCorrection.user_id)
                             .where(FieldCorrection.document_id == doc.id)):
        out.append(HistoryItem(kind="correction", at=c.created_at, actor=who or "Former member",
                               field=names.get(c.field, c.field), old_value=c.old_value, new_value=c.new_value))
    return sorted(out, key=lambda h: h.at, reverse=True)
