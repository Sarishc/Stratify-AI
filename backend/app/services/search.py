"""Filtering shared by the library, exports and the REST API."""
import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, Field
from sqlalchemy import Select, or_, select

from app.models import Document, ExtractedField, ValidationIssue

SORTS = {"created_at": Document.created_at, "issue_date": Document.issue_date, "due_date": Document.due_date,
         "total": Document.total, "vendor": Document.vendor_name}
Status = Literal["queued", "processing", "needs_review", "ready", "approved", "rejected", "failed"]
DocType = Literal["invoice", "receipt", "purchase_order", "credit_note", "bank_statement", "financial_report", "other"]


class Filters(BaseModel):
    q: str | None = Field(None, max_length=100, description="Vendor, document number, PO number or file name")
    status: list[Status] | None = None
    doc_type: DocType | None = None
    currency: str | None = Field(None, pattern="^[A-Z]{3}$")
    vendor_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_total: Decimal | None = None
    max_total: Decimal | None = None
    issue: str | None = Field(None, max_length=40)
    sort: Literal["created_at", "issue_date", "due_date", "total", "vendor"] = "created_at"
    order: Literal["asc", "desc"] = "desc"


FilterQuery = Annotated[Filters, Query()]


def where(f: Filters, org_id: uuid.UUID) -> list:
    c = [Document.org_id == org_id]
    if f.q:
        like = "%" + f.q.replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%"
        c.append(or_(Document.vendor_name.ilike(like), Document.invoice_number.ilike(like),
                     Document.original_filename.ilike(like),
                     Document.id.in_(select(ExtractedField.document_id).where(
                         ExtractedField.org_id == org_id, ExtractedField.name == "po_number",
                         ExtractedField.value.ilike(like)))))
    if f.status:
        c.append(Document.status.in_(f.status))
    for column, value in ((Document.doc_type, f.doc_type), (Document.currency, f.currency),
                          (Document.vendor_id, f.vendor_id), (Document.assigned_to, f.assigned_to)):
        if value is not None:
            c.append(column == value)
    if f.date_from:
        c.append(Document.issue_date >= f.date_from)
    if f.date_to:
        c.append(Document.issue_date <= f.date_to)
    if f.min_total is not None:
        c.append(Document.total >= f.min_total)
    if f.max_total is not None:
        c.append(Document.total <= f.max_total)
    if f.issue:
        c.append(Document.id.in_(select(ValidationIssue.document_id).where(
            ValidationIssue.org_id == org_id, ValidationIssue.code == f.issue)))
    return c


def query(f: Filters, org_id: uuid.UUID) -> Select:
    column = SORTS[f.sort]
    ordering = column.asc() if f.order == "asc" else column.desc()
    return select(Document).where(*where(f, org_id)).order_by(ordering.nulls_last(), Document.id)
