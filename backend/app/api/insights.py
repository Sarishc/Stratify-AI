"""Dashboard metrics, vendors, and questions about approved records."""
import math
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select, text

from app.api.deps import Db, Viewer
from app.core.redis import rate_limit
from app.extraction import validate
from app.models import AuditEvent, Document, ExtractedField, ValidationIssue, Vendor
from app.services import questions
from app.services.plans import PLANS, effective_plan

router = APIRouter(tags=["Insights"])


class Amount(BaseModel):
    currency: str | None
    total: Decimal
    documents: int


class Accuracy(BaseModel):
    """Extracted values compared with the values a person approved."""
    fields_checked: int
    fields_correct: int
    rate: float | None
    by_field: list[dict]


class Day(BaseModel):
    day: date
    received: int
    failed: int


class Metrics(BaseModel):
    days: int
    received: int
    processed: int
    failed: int
    awaiting_review: int
    approved: int
    success_rate: float | None
    median_seconds: float | None
    untouched_rate: float | None = Field(description="Approved without any correction")
    accuracy: Accuracy
    ai_cost_usd: Decimal
    ai_cost_per_document_usd: Decimal | None
    estimated_minutes_saved: float = Field(description="Approved documents with a measured review time: typing by hand, less that time")
    minutes_saved_per_doc: Decimal
    spend: list[Amount]
    daily: list[Day]
    issues: list[dict]


@router.get("/metrics")
def metrics(p: Viewer, db: Db, days: Annotated[int, Query(ge=1, le=365)] = 30) -> Metrics:
    since = func.now() - timedelta(days=days)
    mine = and_(Document.org_id == p.org.id, Document.created_at >= since)
    counts = dict(db.execute(select(Document.status, func.count()).where(mine).group_by(Document.status)).all())
    processed = sum(counts.get(s, 0) for s in ("needs_review", "ready", "approved", "rejected"))
    failed = counts.get("failed", 0)
    cost, median = db.execute(select(func.coalesce(func.sum(Document.ai_cost_usd), 0),
                                     func.percentile_cont(0.5).within_group(Document.processing_ms)).where(mine)).one()

    # Only typed fields the engine tried, on documents a person approved. Both-empty fields count for nothing.
    correct = func.count().filter(ExtractedField.value.is_not_distinct_from(ExtractedField.extracted_value))
    per_field = db.execute(select(ExtractedField.name, func.count(), correct).join(Document).where(
        mine, Document.status == "approved", Document.doc_type.in_(validate.REQUIRED),
        func.coalesce(ExtractedField.value, ExtractedField.extracted_value).is_not(None))
        .group_by(ExtractedField.name).order_by(ExtractedField.name)).all()
    checked, right = sum(r[1] for r in per_field), sum(r[2] for r in per_field)
    changed = select(ExtractedField.document_id).where(ExtractedField.org_id == p.org.id,
                                                       ExtractedField.value.is_distinct_from(ExtractedField.extracted_value))
    approved = counts.get("approved", 0)
    untouched = db.scalar(select(func.count()).where(mine, Document.status == "approved", Document.id.not_in(changed)))

    timed, spent = db.execute(select(func.count(), func.coalesce(func.sum(Document.review_seconds), 0)).where(
        mine, Document.status == "approved", Document.review_seconds.is_not(None))).one()

    daily = db.execute(text("""
        SELECT d::date AS day, coalesce(received, 0) AS received, coalesce(failed, 0) AS failed
        FROM generate_series((now() - make_interval(days => :days - 1))::date, now()::date, interval '1 day') d
        LEFT JOIN (SELECT created_at::date AS day, count(*) AS received, count(*) FILTER (WHERE status = 'failed') AS failed
                   FROM documents WHERE org_id = :org AND created_at >= (now() - make_interval(days => :days - 1))::date
                   GROUP BY 1) counted ON counted.day = d::date
        ORDER BY d"""), {"days": days, "org": p.org.id})
    spend = db.execute(select(Document.currency, func.sum(Document.total), func.count()).where(
        mine, Document.status == "approved", Document.doc_type.in_(("invoice", "receipt")), Document.total.is_not(None))
        .group_by(Document.currency).order_by(func.count().desc()))
    issues = db.execute(select(ValidationIssue.code, func.count(func.distinct(ValidationIssue.document_id))).join(Document).where(
        mine, Document.status.in_(("needs_review", "ready"))).group_by(ValidationIssue.code)
        .order_by(func.count(func.distinct(ValidationIssue.document_id)).desc()).limit(8))
    return Metrics(
        days=days, received=sum(counts.values()), processed=processed, failed=failed, approved=approved,
        awaiting_review=counts.get("needs_review", 0) + counts.get("ready", 0),
        success_rate=processed / (processed + failed) if processed + failed else None,
        median_seconds=float(median) / 1000 if median is not None else None,
        untouched_rate=untouched / approved if approved else None,
        accuracy=Accuracy(fields_checked=checked, fields_correct=right, rate=right / checked if checked else None, by_field=[
            {"field": validate.FIELDS.get(n, (n.removeprefix("custom:"),))[0], "checked": c, "correct": k} for n, c, k in per_field]),
        ai_cost_usd=cost, ai_cost_per_document_usd=cost / processed if processed else None,
        estimated_minutes_saved=float(timed * p.org.minutes_saved_per_doc) - spent / 60, minutes_saved_per_doc=p.org.minutes_saved_per_doc,
        spend=[Amount(currency=c, total=t, documents=n) for c, t, n in spend],
        daily=[Day(day=r.day, received=r.received, failed=r.failed) for r in daily],
        issues=[{"code": c, "documents": n} for c, n in issues])


KEY_FIELDS = ("vendor_name", "invoice_number", "issue_date", "currency", "total")


class ValueReport(BaseModel):
    """What the product did for one organization. Each figure is measured, except those named estimate_ or taken from the settings."""
    days: int
    first_day: date
    last_day: date
    received: int
    read: int
    failed: int
    approved: int
    rejected: int
    key_values_checked: int = Field(description="Supplier, number, date, currency and total on approved documents")
    key_values_correct: int
    all_values_checked: int
    all_values_correct: int
    approved_unchanged: int
    passed_as_ready: int = Field(description="Approved documents the reader had no doubts about")
    passed_but_corrected: int = Field(description="Of those, how many had a key value corrected by a person")
    timed_documents: int = Field(description="Approved documents with a measured review time. The estimates rest on these alone")
    review_seconds_total: int
    review_seconds_median: float | None
    ai_cost_usd: Decimal
    plan: str
    plan_usd: Decimal = Field(description="List price of the plan for this many days")
    cost_per_document_usd: Decimal | None = Field(description="Plan price divided by documents read")
    manual_minutes: Decimal = Field(description="From the settings: minutes to enter one document by hand")
    labour_usd_per_hour: Decimal | None = Field(description="From the settings")
    estimate_minutes_saved: float | None
    estimate_labour_usd: Decimal | None = Field(description="Minutes saved at the hourly cost")
    estimate_net_usd: Decimal | None = Field(description="Labour less the plan price")
    estimate_break_even_documents: int | None = Field(description="Documents a month from which the plan pays for itself")


@router.get("/value-report")
def value_report(p: Viewer, db: Db, days: Annotated[int, Query(ge=1, le=365)] = 30,
                 plan: Annotated[Literal["starter", "growth", "business"] | None, Query()] = None) -> ValueReport:
    """Is it worth it? Time and money, with the measured figures kept apart from the assumptions."""
    mine = and_(Document.org_id == p.org.id, Document.created_at >= func.now() - timedelta(days=days))
    approved = and_(mine, Document.status == "approved")
    counts = dict(db.execute(select(Document.status, func.count()).where(mine).group_by(Document.status)).all())
    read = sum(counts.get(s, 0) for s in ("needs_review", "ready", "approved", "rejected"))
    same, key = ExtractedField.value.is_not_distinct_from(ExtractedField.extracted_value), ExtractedField.name.in_(KEY_FIELDS)
    checked, right, key_checked, key_right = db.execute(select(func.count(), func.count().filter(same), func.count().filter(key), func.count().filter(key, same))
        .select_from(ExtractedField).join(Document).where(approved, Document.doc_type.in_(validate.REQUIRED),
                                                          func.coalesce(ExtractedField.value, ExtractedField.extracted_value).is_not(None))).one()
    corrected = select(ExtractedField.document_id).where(ExtractedField.org_id == p.org.id, ~same)
    # The first reading decides: what it called ready, before anyone looked.
    first = select(AuditEvent.entity_id, AuditEvent.detail["status"].astext.label("status")).where(
        AuditEvent.org_id == p.org.id, AuditEvent.action == "document.processed").distinct(AuditEvent.entity_id).order_by(AuditEvent.entity_id, AuditEvent.created_at).subquery()
    ready = select(func.count()).select_from(Document).join(first, first.c.entity_id == Document.id).where(approved, first.c.status == "ready")
    timed, total, median = db.execute(select(func.count(), func.coalesce(func.sum(Document.review_seconds), 0), func.percentile_cont(0.5).within_group(Document.review_seconds))
                                      .where(approved, Document.review_seconds.is_not(None))).one()

    current = effective_plan(p.org)
    priced = PLANS[plan] if plan else current if current.monthly_usd else PLANS["growth"]
    price = (Decimal(priced.monthly_usd) * 12 * days / 365).quantize(Decimal("0.01"))
    manual, rate = p.org.minutes_saved_per_doc, p.org.labour_usd_per_hour
    saved = float(timed * manual) - total / 60 if timed else None
    labour = (Decimal(str(saved)) / 60 * rate).quantize(Decimal("0.01")) if saved is not None and rate is not None else None
    each = labour / timed if labour is not None else None
    today = datetime.now(UTC).date()
    return ValueReport(
        days=days, first_day=today - timedelta(days=days), last_day=today, received=sum(counts.values()), read=read, failed=counts.get("failed", 0),
        approved=counts.get("approved", 0), rejected=counts.get("rejected", 0), key_values_checked=key_checked, key_values_correct=key_right,
        all_values_checked=checked, all_values_correct=right,
        approved_unchanged=db.scalar(select(func.count()).select_from(Document).where(approved, Document.id.not_in(corrected))),
        passed_as_ready=db.scalar(ready), passed_but_corrected=db.scalar(ready.where(Document.id.in_(corrected.where(key)))),
        timed_documents=timed, review_seconds_total=total, review_seconds_median=median,
        ai_cost_usd=db.scalar(select(func.coalesce(func.sum(Document.ai_cost_usd), 0)).where(mine)),
        plan=priced.name, plan_usd=price, cost_per_document_usd=(price / read).quantize(Decimal("0.01")) if read else None,
        manual_minutes=manual, labour_usd_per_hour=rate, estimate_minutes_saved=saved, estimate_labour_usd=labour,
        estimate_net_usd=labour - price if labour is not None else None,
        estimate_break_even_documents=math.ceil(priced.monthly_usd / each) if each and each > 0 else None)


class VendorOut(BaseModel):
    id: uuid.UUID
    name: str
    documents: int
    last_document: date | None
    totals: list[Amount]


@router.get("/vendors")
def vendors(p: Viewer, db: Db, q: Annotated[str | None, Query(max_length=100)] = None,
            limit: Annotated[int, Query(ge=1, le=200)] = 100) -> list[VendorOut]:
    """Vendors with approved documents. Totals are kept per currency and never converted."""
    query = select(Vendor).where(Vendor.org_id == p.org.id).order_by(Vendor.name).limit(limit)
    if q:
        query = query.where(Vendor.name.icontains(q, autoescape=True))
    found = {v.id: VendorOut(id=v.id, name=v.name, documents=0, last_document=None, totals=[]) for v in db.scalars(query)}
    for vid, currency, total, n, last in db.execute(
            select(Document.vendor_id, Document.currency, func.sum(Document.total), func.count(), func.max(Document.issue_date))
            .where(Document.org_id == p.org.id, Document.status == "approved", Document.vendor_id.in_(found),
                   Document.doc_type.in_(("invoice", "receipt")))
            .group_by(Document.vendor_id, Document.currency)):
        v = found[vid]
        v.documents += n
        v.last_document = max(filter(None, (v.last_document, last)), default=None)
        v.totals.append(Amount(currency=currency, total=total or 0, documents=n))
    return list(found.values())


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class Answer(BaseModel):
    understood: bool
    interpretation: str
    kind: Literal["number", "table", "none"]
    columns: list[str]
    rows: list[list[str | None]]
    truncated: bool = False
    source_filters: dict[str, str] = Field(description="Library filters that show the documents behind the answer")
    suggestions: list[str] = []
    asked_at: datetime


@router.post("/ask")
def ask(body: QuestionIn, p: Viewer, db: Db) -> Answer:
    """Answer a question about this organization's records with a fixed set of read-only queries."""
    rate_limit("ask", str(p.actor_id), 30, 60)
    return Answer(**questions.answer(db, p.org.id, body.question), asked_at=datetime.now().astimezone())
