"""API keys, webhooks and the extraction template."""
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select

from app.api.auth import Name
from app.api.deps import Admin, Db, Principal, Viewer
from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.core.security import encrypt, new_token
from app.models import ApiKey, CustomField, WebhookDelivery, WebhookEndpoint
from app.services import webhooks
from app.services.exports import BASE, TAIL
from app.services.plans import effective_plan

router = APIRouter(tags=["Integrations"])


def _entitled(p: Principal) -> None:
    if not effective_plan(p.org).integrations:
        raise AppError(402, "plan_required", "API keys and webhooks need the Growth plan or higher.")


class KeyIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    can_write: bool = False


class KeyOut(BaseModel):
    id: uuid.UUID
    name: str
    prefix: str
    can_write: bool
    created_at: datetime
    last_used_at: datetime | None


class NewKey(KeyOut):
    key: str = Field(description="Shown once")


@router.get("/api-keys")
def list_keys(p: Admin, db: Db) -> list[KeyOut]:
    rows = db.scalars(select(ApiKey).where(ApiKey.org_id == p.org.id, ApiKey.revoked_at.is_(None)).order_by(ApiKey.created_at.desc()))
    return [KeyOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/api-keys", status_code=201)
def create_key(body: KeyIn, p: Admin, db: Db) -> NewKey:
    _entitled(p)
    if db.scalar(select(func.count()).select_from(ApiKey).where(ApiKey.org_id == p.org.id, ApiKey.revoked_at.is_(None))) >= 20:
        raise AppError(409, "too_many_keys", "Revoke a key before creating another. The limit is 20.")
    key, hashed = new_token("strat_")
    row = ApiKey(org_id=p.org.id, name=body.name, prefix=key[:12], key_hash=hashed, can_write=body.can_write, created_by=p.user.id)
    db.add(row)
    db.flush()
    p.audit(db, "api_key.created", row.id, can_write=body.can_write)
    db.commit()
    return NewKey(**KeyOut.model_validate(row, from_attributes=True).model_dump(), key=key)


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke_key(key_id: uuid.UUID, p: Admin, db: Db) -> None:
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.org_id == p.org.id, ApiKey.revoked_at.is_(None)))
    if row is None:
        raise not_found("API key")
    row.revoked_at = datetime.now(UTC)
    p.audit(db, "api_key.revoked", row.id)
    db.commit()


class EndpointIn(BaseModel):
    url: str = Field(max_length=500, pattern=r"^https?://\S+$")


class EndpointOut(BaseModel):
    id: uuid.UUID
    url: str
    active: bool
    created_at: datetime
    last_status: str | None = None


class NewEndpoint(EndpointOut):
    secret: str = Field(description="Signing secret. Shown once")


class DeliveryOut(BaseModel):
    id: uuid.UUID
    event: str
    status: Literal["pending", "delivered", "failed"]
    attempts: int
    response_code: int | None
    error: str | None
    created_at: datetime


@router.get("/webhooks")
def list_endpoints(p: Admin, db: Db) -> list[EndpointOut]:
    out = []
    for e in db.scalars(select(WebhookEndpoint).where(WebhookEndpoint.org_id == p.org.id).order_by(WebhookEndpoint.created_at)):
        last = db.scalar(select(WebhookDelivery.status).where(WebhookDelivery.endpoint_id == e.id).order_by(WebhookDelivery.created_at.desc()).limit(1))
        out.append(EndpointOut(id=e.id, url=e.url, active=e.active, created_at=e.created_at, last_status=last))
    return out


@router.post("/webhooks", status_code=201)
def create_endpoint(body: EndpointIn, p: Admin, db: Db) -> NewEndpoint:
    _entitled(p)
    if db.scalar(select(func.count()).select_from(WebhookEndpoint).where(WebhookEndpoint.org_id == p.org.id)) >= 5:
        raise AppError(409, "too_many_webhooks", "The limit is five webhooks.")
    webhooks.check_url(body.url)
    secret, _ = new_token("whsec_")
    row = WebhookEndpoint(org_id=p.org.id, url=body.url, secret_encrypted=encrypt(secret.encode()).decode())
    db.add(row)
    db.flush()
    p.audit(db, "webhook.created", row.id)
    db.commit()
    return NewEndpoint(id=row.id, url=row.url, active=True, created_at=row.created_at, secret=secret)


def _endpoint(db: Db, p: Principal, endpoint_id: uuid.UUID) -> WebhookEndpoint:
    row = db.scalar(select(WebhookEndpoint).where(WebhookEndpoint.id == endpoint_id, WebhookEndpoint.org_id == p.org.id))
    if row is None:
        raise not_found("Webhook")
    return row


@router.delete("/webhooks/{endpoint_id}", status_code=204)
def delete_endpoint(endpoint_id: uuid.UUID, p: Admin, db: Db) -> None:
    db.delete(_endpoint(db, p, endpoint_id))
    p.audit(db, "webhook.deleted", endpoint_id)
    db.commit()


@router.post("/webhooks/{endpoint_id}/test", status_code=202)
def test_endpoint(endpoint_id: uuid.UUID, p: Admin, db: Db) -> DeliveryOut:
    """Queue a signed `ping` event."""
    _entitled(p)
    rate_limit("webhook_test", str(p.org.id), 10, 60)
    row = WebhookDelivery(org_id=p.org.id, endpoint_id=_endpoint(db, p, endpoint_id).id, event="ping", payload={"message": "Hello from Stratify AI"})
    db.add(row)
    db.commit()
    db.refresh(row)
    webhooks.dispatch(p.org.id, [row.id])
    return DeliveryOut.model_validate(row, from_attributes=True)


@router.get("/webhooks/{endpoint_id}/deliveries")
def deliveries(endpoint_id: uuid.UUID, p: Admin, db: Db) -> list[DeliveryOut]:
    _endpoint(db, p, endpoint_id)
    rows = db.scalars(select(WebhookDelivery).where(WebhookDelivery.endpoint_id == endpoint_id).order_by(WebhookDelivery.created_at.desc()).limit(50))
    return [DeliveryOut.model_validate(r, from_attributes=True) for r in rows]


Alias = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class CustomFieldIn(BaseModel):
    label: Name = Field(max_length=60)
    aliases: list[Alias] = Field(min_length=1, max_length=8, description="The label as it is printed on your documents")
    type: Literal["text", "date", "money"] = "text"
    required: bool = False

    @field_validator("aliases")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class CustomFieldOut(CustomFieldIn):
    id: uuid.UUID
    key: str


@router.get("/custom-fields")
def list_custom_fields(p: Viewer, db: Db) -> list[CustomFieldOut]:
    rows = db.scalars(select(CustomField).where(CustomField.org_id == p.org.id).order_by(CustomField.created_at))
    return [CustomFieldOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/custom-fields", status_code=201)
def create_custom_field(body: CustomFieldIn, p: Admin, db: Db) -> CustomFieldOut:
    """Extract one more field from documents processed from now on."""
    key = re.sub(r"[^a-z0-9]+", "_", body.label.lower()).strip("_")[:30]
    if not key or key in BASE + TAIL:
        raise AppError(409, "name_taken", "Choose a different name: that one is built in.")
    existing = db.scalars(select(CustomField.key).where(CustomField.org_id == p.org.id).with_for_update()).all()
    if key in existing:
        raise AppError(409, "name_taken", "You already have a field with that name.")
    if len(existing) >= 20:
        raise AppError(409, "too_many_fields", "The limit is 20 custom fields.")
    row = CustomField(org_id=p.org.id, key=key, **body.model_dump())
    db.add(row)
    db.flush()
    p.audit(db, "custom_field.created", row.id, key=key)
    db.commit()
    return CustomFieldOut.model_validate(row, from_attributes=True)


@router.delete("/custom-fields/{field_id}", status_code=204)
def delete_custom_field(field_id: uuid.UUID, p: Admin, db: Db) -> None:
    """Stop extracting the field. Values already extracted stay with their documents."""
    row = db.scalar(select(CustomField).where(CustomField.id == field_id, CustomField.org_id == p.org.id))
    if row is None:
        raise not_found("Field")
    db.delete(row)
    p.audit(db, "custom_field.deleted", field_id)
    db.commit()
