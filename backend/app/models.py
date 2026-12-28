"""Database schema. Money is NUMERIC throughout; floats never hold a financial value."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

MONEY = Numeric(18, 4)
ROLES = ("owner", "admin", "reviewer", "viewer")
DOC_STATUSES = ("queued", "processing", "needs_review", "ready", "approved", "rejected", "failed")


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def now_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def ts() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


def org_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)


def user_ref() -> Mapped[uuid.UUID | None]:
    return mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


def doc_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)  # always lower case
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = ts()
    trial_used_at: Mapped[datetime | None] = ts()
    totp_secret: Mapped[bytes | None] = mapped_column(LargeBinary)  # encrypted
    totp_enabled_at: Mapped[datetime | None] = ts()                  # a secret without this is only being set up
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)   # codes up to here are used
    created_at: Mapped[datetime] = now_col()


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = now_col()
    last_seen_at: Mapped[datetime] = now_col()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RecoveryCode(Base):
    __tablename__ = "recovery_codes"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = ts()


class AuthToken(Base):
    """Single-use email verification and password reset tokens."""
    __tablename__ = "auth_tokens"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = ts()


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = now_col()
    # Document policy
    ai_processing_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    ai_consent_by: Mapped[uuid.UUID | None] = user_ref()
    ai_consent_at: Mapped[datetime | None] = ts()
    ai_consent_to: Mapped[str | None] = mapped_column(String(200))  # the providers named when they agreed
    ai_monthly_limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))  # their own, below the operator's
    ai_spent_month: Mapped[date | None] = mapped_column(Date)
    ai_spent_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default=text("0"))  # in that month
    retention_days: Mapped[int | None] = mapped_column(Integer)
    require_two_factor: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    review_threshold: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("0.85"))
    minutes_saved_per_doc: Mapped[Decimal] = mapped_column(Numeric(5, 1), server_default=text("5"))  # to enter one by hand
    labour_usd_per_hour: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    # Billing. Written only from verified Stripe events, plus the trial at sign-up.
    plan: Mapped[str] = mapped_column(String(20), server_default="free")
    subscription_status: Mapped[str] = mapped_column(String(30), server_default="none")
    trial_ends_at: Mapped[datetime | None] = ts()
    current_period_end: Mapped[datetime | None] = ts()
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    stripe_event_at: Mapped[int | None] = mapped_column(BigInteger)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id"),
                      CheckConstraint(f"role IN {ROLES}", name="ck_membership_role"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = now_col()
    user: Mapped[User] = relationship()
    organization: Mapped[Organization] = relationship()


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (UniqueConstraint("org_id", "email"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = user_ref()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = now_col()


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (UniqueConstraint("org_id", "normalized_name"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = now_col()


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(f"status IN {DOC_STATUSES}", name="ck_document_status"),
        Index("ix_documents_org_created", "org_id", "created_at"),
        Index("ix_documents_org_status", "org_id", "status"),
        Index("ix_documents_org_sha", "org_id", "sha256"),
        Index("ix_documents_org_number", "org_id", "invoice_number"),
        Index("ix_documents_org_date", "org_id", "issue_date"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    uploaded_by: Mapped[uuid.UUID | None] = user_ref()
    source: Mapped[str] = mapped_column(String(10), server_default="web")
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), server_default="queued")
    doc_type: Mapped[str | None] = mapped_column(String(30))
    # Bumped on each reviewer change; edits send the version they saw, so none is lost silently.
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[datetime] = now_col()

    # Processing
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    processing_started_at: Mapped[datetime | None] = ts()
    processed_at: Mapped[datetime | None] = ts()
    processing_ms: Mapped[int | None] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer)
    text_method: Mapped[str | None] = mapped_column(String(20))
    extractor: Mapped[str | None] = mapped_column(String(60))
    ai_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default=text("0"))
    error_code: Mapped[str | None] = mapped_column(String(50))
    error_message: Mapped[str | None] = mapped_column(String(500))

    # Current values, copied from extracted_fields for search and reporting
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vendors.id", ondelete="SET NULL"), index=True)
    vendor_name: Mapped[str | None] = mapped_column(String(255))
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(3))
    total: Mapped[Decimal | None] = mapped_column(MONEY)

    # Review
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    assigned_to: Mapped[uuid.UUID | None] = user_ref()
    reviewed_by: Mapped[uuid.UUID | None] = user_ref()
    reviewed_at: Mapped[datetime | None] = ts()
    review_seconds: Mapped[int | None] = mapped_column(Integer)  # measured by the review page while someone is at work on it
    rejection_reason: Mapped[str | None] = mapped_column(String(500))

    fields: Mapped[list["ExtractedField"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    line_items: Mapped[list["LineItem"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="LineItem.position")
    issues: Mapped[list["ValidationIssue"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (UniqueConstraint("document_id", "name"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = doc_fk()
    name: Mapped[str] = mapped_column(String(40))
    value: Mapped[str | None] = mapped_column(Text)
    # What the engine produced. Kept after a correction: it is the accuracy measurement.
    extracted_value: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    page: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list | None] = mapped_column(JSONB)  # [x0, y0, x1, y1] as fractions of the page
    source_text: Mapped[str | None] = mapped_column(Text)
    corrected: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class CustomField(Base):
    """A field an organization added to its extraction template."""
    __tablename__ = "custom_fields"
    __table_args__ = (UniqueConstraint("org_id", "key"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    key: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(60))
    aliases: Mapped[list] = mapped_column(JSONB)  # how the label is printed on documents
    type: Mapped[str] = mapped_column(String(10))
    required: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = now_col()


class LineItem(Base):
    __tablename__ = "line_items"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = doc_fk()
    position: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(MONEY)
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    amount: Mapped[Decimal | None] = mapped_column(MONEY)
    page: Mapped[int | None] = mapped_column(Integer)


class ValidationIssue(Base):
    __tablename__ = "validation_issues"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = doc_fk()
    code: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))  # error | warning
    field: Mapped[str | None] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(String(500))


class FieldCorrection(Base):
    __tablename__ = "field_corrections"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = doc_fk()
    user_id: Mapped[uuid.UUID | None] = user_ref()
    field: Mapped[str] = mapped_column(String(40))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = now_col()


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = doc_fk()
    user_id: Mapped[uuid.UUID | None] = user_ref()
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = now_col()


class AuditEvent(Base):
    """Append-only: the application role has no UPDATE or DELETE on this table."""
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_org_created", "org_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    # Plain ids, not foreign keys: the record has to outlive the user and the document.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_label: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    detail: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = now_col()


class UsageRecord(Base):
    """One row per accepted document. Outlives the document, so deleting does not refund quota."""
    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_org_created", "org_id", "created_at"),)
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = now_col()


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    name: Mapped[str] = mapped_column(String(80))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    can_write: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_by: Mapped[uuid.UUID | None] = user_ref()
    created_at: Mapped[datetime] = now_col()
    last_used_at: Mapped[datetime | None] = ts()
    revoked_at: Mapped[datetime | None] = ts()


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    url: Mapped[str] = mapped_column(String(500))
    secret_encrypted: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = now_col()


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    endpoint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12), server_default="pending")  # pending | delivered | failed
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    response_code: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = now_col()
    delivered_at: Mapped[datetime | None] = ts()
    next_attempt_at: Mapped[datetime | None] = ts()


class AccountingConnection(Base):
    """A customer's own QuickBooks, Xero or Google account. After disconnecting the row stays, without its
    permission, so that connecting the same company again does not send documents twice."""
    __tablename__ = "accounting_connections"
    __table_args__ = (UniqueConstraint("org_id", "provider"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    provider: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12))  # setup | active | broken | disconnected
    external_id: Mapped[str | None] = mapped_column(String(120))
    external_name: Mapped[str | None] = mapped_column(String(200))
    tokens_encrypted: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = ts()
    settings: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    auto_send: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    connected_by: Mapped[uuid.UUID | None] = user_ref()
    connected_at: Mapped[datetime] = now_col()


class AccountingSync(Base):
    """One document sent, or on its way, to one connected company."""
    __tablename__ = "accounting_syncs"
    __table_args__ = (UniqueConstraint("connection_id", "document_id"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    connection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounting_connections.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID] = doc_fk()
    status: Mapped[str] = mapped_column(String(12), server_default="pending")  # pending | sent | failed
    request_key: Mapped[str] = mapped_column(String(32))
    maybe_sent: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = ts()
    document_version: Mapped[int | None] = mapped_column(Integer)
    external_id: Mapped[str | None] = mapped_column(String(120))
    external_url: Mapped[str | None] = mapped_column(String(500))
    message: Mapped[str | None] = mapped_column(String(400))  # why it failed, or what to check
    created_at: Mapped[datetime] = now_col()
    sent_at: Mapped[datetime | None] = ts()


class BillingEvent(Base):
    """Stripe event ids already handled. The primary key is what makes webhooks idempotent."""
    __tablename__ = "billing_events"
    stripe_event_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    type: Mapped[str] = mapped_column(String(80))
    received_at: Mapped[datetime] = now_col()


class ContactRequest(Base):
    """Enterprise enquiries. No API reads this table back."""
    __tablename__ = "contact_requests"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    company: Mapped[str | None] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(3000))
    created_at: Mapped[datetime] = now_col()


# Tables holding customer data: each gets a row-level security policy in the migration.
TENANT_TABLES = (
    "vendors", "documents", "extracted_fields", "line_items", "validation_issues", "field_corrections",
    "comments", "audit_events", "usage_records", "webhook_endpoints", "webhook_deliveries",
    "custom_fields", "accounting_connections", "accounting_syncs",
)
