"""Organizations: creation, settings, members, invitations, audit trail and data export."""
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select

from app.api.auth import Email, Me, Message, Name, me
from app.api.deps import Admin, CurrentUser, Db, Owner, Principal, Viewer, client_ip
from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.core.security import new_token, verify_password
from app.extraction import providers, validate
from app.models import AuditEvent, Invitation, Membership, Organization, User
from app.services import ai_budget, archive, audit, email, organizations, two_factor
from app.services.plans import TRIAL_DAYS, documents_used, effective_plan
from app.workers.queue import send_email

router = APIRouter(tags=["Organization"])
Role = Literal["owner", "admin", "reviewer", "viewer"]


class OrgIn(BaseModel):
    name: Name


class PlanOut(BaseModel):
    id: str
    name: str
    documents_limit: int
    documents_used: int
    seats_limit: int
    seats_used: int
    integrations: bool


class AiRecipient(BaseModel):
    name: str
    model: str
    note: str


class OrgOut(BaseModel):
    id: uuid.UUID
    name: str
    role: Role
    plan: PlanOut
    trial_ends_at: datetime | None
    subscription_status: str
    ai_available: bool
    ai_processing_enabled: bool
    ai_consent_at: datetime | None
    ai_recipients: list[AiRecipient] = Field(description="Who receives document text while this is on")
    ai_consent_needed: bool = Field(description="On, but the provider has changed since. Nothing is sent until an administrator agrees again")
    ai_limit_usd: Decimal = Field(description="The most that may be spent on AI in a calendar month")
    ai_ceiling_usd: Decimal = Field(description="The highest limit this installation allows")
    ai_spent_usd: Decimal = Field(description="Spent or set aside so far this calendar month")
    ai_when: Literal["unsure", "always"] = Field(description="Whether AI is asked only when the built-in reader is unsure")
    retention_days: int | None
    require_two_factor: bool
    review_threshold: Decimal
    minutes_saved_per_doc: Decimal = Field(description="Minutes to enter one document by hand")
    labour_usd_per_hour: Decimal | None


class OrgSettingsIn(BaseModel):
    name: Name | None = None
    ai_processing_enabled: bool | None = None
    require_two_factor: bool | None = None
    retention_days: int | None = Field(None, ge=1, le=3650)
    ai_monthly_limit_usd: Decimal | None = Field(None, ge=1, le=100_000, decimal_places=2)
    review_threshold: Decimal | None = Field(None, ge=validate.LEAST_SURE, le=1)
    minutes_saved_per_doc: Decimal | None = Field(None, ge=0, le=120)
    labour_usd_per_hour: Decimal | None = Field(None, ge=0, le=1000, decimal_places=2)

    @field_validator("name", "ai_processing_enabled", "require_two_factor", "review_threshold", "minutes_saved_per_doc")
    @classmethod
    def _not_null(cls, value):
        if value is None:
            raise ValueError("This setting cannot be empty")
        return value


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    two_factor: bool
    role: Role
    joined_at: datetime


class InviteIn(BaseModel):
    email: Email
    role: Role


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    expires_at: datetime


class InvitePreview(BaseModel):
    organization: str
    email: str
    role: Role
    account_exists: bool


class RoleIn(BaseModel):
    role: Role


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class DeleteOrgIn(BaseModel):
    name: str = Field(max_length=120)
    password: str = Field(max_length=128)
    code: str | None = Field(None, max_length=40)


class AuditOut(BaseModel):
    id: uuid.UUID
    actor_label: str
    action: str
    entity_id: uuid.UUID | None
    detail: dict
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditOut]
    total: int


def _org_out(db: Db, p: Principal) -> OrgOut:
    s, org, plan = get_settings(), p.org, effective_plan(p.org)
    return OrgOut(
        id=org.id, name=org.name, role=p.role, trial_ends_at=org.trial_ends_at,
        subscription_status=org.subscription_status,
        plan=PlanOut(id=plan.id, name=plan.name, documents_limit=plan.documents,
                     documents_used=documents_used(db, org), seats_limit=plan.seats,
                     seats_used=organizations.seats_used(db, org.id), integrations=plan.integrations),
        ai_available=s.ai_enabled, ai_recipients=[AiRecipient(name=r.name, model=r.model, note=r.note) for r in providers.configured()],
        ai_consent_needed=org.ai_processing_enabled and s.ai_enabled and org.ai_consent_to != providers.recipients(),
        ai_processing_enabled=org.ai_processing_enabled, ai_consent_at=org.ai_consent_at,
        ai_limit_usd=ai_budget.limit(org), ai_ceiling_usd=Decimal(str(s.ai_monthly_limit_usd)), ai_spent_usd=ai_budget.spent(org), ai_when=s.ai_when,
        retention_days=org.retention_days, require_two_factor=org.require_two_factor, review_threshold=org.review_threshold,
        minutes_saved_per_doc=org.minutes_saved_per_doc, labour_usd_per_hour=org.labour_usd_per_hour)


@router.post("/organizations", status_code=201)
def create_organization(body: OrgIn, user: CurrentUser, db: Db) -> Me:
    rate_limit("create_org", str(user.id), 5, 86400)
    owned = db.scalar(select(func.count()).select_from(Membership).where(
        Membership.user_id == user.id, Membership.role == "owner"))
    if owned >= 5:
        raise AppError(409, "too_many_organizations", "You already own five organizations. Contact us to add more.")
    org = Organization(name=body.name)
    if user.trial_used_at is None:  # one trial per person, even if the first organization was deleted
        user.trial_used_at = datetime.now(UTC)
        org.trial_ends_at = user.trial_used_at + timedelta(days=TRIAL_DAYS)
    db.add(org)
    db.flush()
    set_tenant(db, org.id)
    db.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
    audit.record(db, org.id, "organization.created", actor_id=user.id, actor_label=user.full_name)
    db.commit()
    return me(db, user)


@router.get("/organization")
def get_organization(p: Viewer, db: Db) -> OrgOut:
    return _org_out(db, p)


@router.patch("/organization")
def update_organization(body: OrgSettingsIn, p: Admin, db: Db) -> OrgOut:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("ai_processing_enabled") and not get_settings().ai_enabled:
        raise AppError(409, "ai_unavailable", "AI-assisted extraction is not configured on this installation.")
    if (changes.get("ai_monthly_limit_usd") or 0) > get_settings().ai_monthly_limit_usd:
        raise AppError(422, "ai_limit_too_high", f"The highest limit on this installation is ${get_settings().ai_monthly_limit_usd:,.2f} a month.")
    if changes.get("require_two_factor") and not p.user.totp_enabled_at:
        raise AppError(409, "enable_yours_first", "Turn on two-factor sign-in for your own account first, or you would lock yourself out.")
    for key, value in changes.items():
        setattr(p.org, key, value)
    if "ai_processing_enabled" in changes:
        on = changes["ai_processing_enabled"]
        p.org.ai_consent_by, p.org.ai_consent_at = (p.user.id, datetime.now(UTC)) if on else (None, None)
        p.org.ai_consent_to = changes["ai_consent_to"] = providers.recipients() if on else None
    p.audit(db, "settings.updated", changes={k: str(v) for k, v in changes.items()})
    db.commit()
    return _org_out(db, p)


@router.get("/organization/export", response_class=StreamingResponse)
def export_everything(p: Owner, db: Db) -> StreamingResponse:
    """One ZIP with every original file, value, correction, comment, member and activity entry."""
    rate_limit("archive", str(p.org.id), 5, 3600)
    org_id = p.org.id
    p.audit(db, "organization.exported", org_id)
    db.commit()
    return StreamingResponse(archive.stream(org_id), media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="stratify-everything-{date.today().isoformat()}.zip"', "Cache-Control": "private, no-store"})


@router.post("/organization/delete", status_code=204)
def delete_organization(body: DeleteOrgIn, p: Owner, db: Db) -> None:
    """Permanently delete the organization, its documents and its stored files."""
    rate_limit("password", str(p.user.id), 10, 600)
    if body.name.strip() != p.org.name or not verify_password(body.password, p.user.password_hash):
        raise AppError(400, "confirmation_failed", "The organization name or password does not match.")
    two_factor.require(db, p.user, body.code)
    organizations.check_deletable(p.org)
    org_id = p.org.id
    db.commit()  # keeps a used code used
    organizations.delete_organization(org_id)


# --- members -------------------------------------------------------------------------------------

@router.get("/members")
def list_members(p: Viewer, db: Db) -> list[MemberOut]:
    rows = db.scalars(select(Membership).join(User).where(Membership.org_id == p.org.id).order_by(User.full_name))
    return [MemberOut(user_id=m.user_id, email=m.user.email, full_name=m.user.full_name, two_factor=m.user.totp_enabled_at is not None, role=m.role,
                      joined_at=m.created_at) for m in rows]


def _member(db: Db, p: Principal, user_id: uuid.UUID) -> Membership:
    member = db.scalar(select(Membership).where(Membership.org_id == p.org.id, Membership.user_id == user_id))
    if member is None:
        raise not_found("Member")
    if member.role == "owner" and p.role != "owner":
        raise AppError(403, "forbidden", "Only an owner can change another owner.")
    return member


@router.patch("/members/{user_id}", status_code=204)
def change_role(user_id: uuid.UUID, body: RoleIn, p: Admin, db: Db) -> None:
    owners = organizations.owner_count(db, p.org.id)
    member = _member(db, p, user_id)
    if body.role == "owner" and p.role != "owner":
        raise AppError(403, "forbidden", "Only an owner can make someone an owner.")
    if member.role == "owner" and body.role != "owner" and owners == 1:
        raise AppError(409, "sole_owner", "An organization needs at least one owner.")
    p.audit(db, "member.role_changed", member.user_id, old=member.role, new=body.role)
    member.role = body.role
    db.commit()


@router.delete("/members/{user_id}", status_code=204)
def remove_member(user_id: uuid.UUID, p: Viewer, db: Db) -> None:
    """Admins remove others. Anyone can leave."""
    if p.user is None or (p.user.id != user_id and p.role not in ("admin", "owner")):
        raise AppError(403, "forbidden", "This action needs the admin role.")
    owners = organizations.owner_count(db, p.org.id)
    member = _member(db, p, user_id)
    if member.role == "owner" and owners == 1:
        raise AppError(409, "sole_owner", "An organization needs at least one owner.")
    db.delete(member)
    p.audit(db, "member.left" if p.user.id == user_id else "member.removed", user_id)
    db.commit()


# --- invitations ---------------------------------------------------------------------------------

@router.get("/invitations")
def list_invitations(p: Admin, db: Db) -> list[InviteOut]:
    rows = db.scalars(select(Invitation).where(Invitation.org_id == p.org.id, Invitation.expires_at > func.now())
                      .order_by(Invitation.created_at.desc()))
    return [InviteOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, p: Admin, db: Db) -> InviteOut:
    rate_limit("invite", str(p.org.id), 50, 86400)
    if body.role == "owner" and p.role != "owner":
        raise AppError(403, "forbidden", "Only an owner can invite an owner.")
    db.scalar(select(Organization.id).where(Organization.id == p.org.id).with_for_update())  # serialize seats
    if db.scalar(select(Membership.id).join(User).where(Membership.org_id == p.org.id, User.email == body.email)):
        raise AppError(409, "already_member", "That person is already a member.")
    db.execute(delete(Invitation).where(Invitation.org_id == p.org.id, Invitation.email == body.email))
    plan = effective_plan(p.org)
    if organizations.seats_used(db, p.org.id) >= plan.seats:
        raise AppError(402, "seat_limit", f"The {plan.name} plan includes {plan.seats} seats. Upgrade to add more.")
    token, hashed = new_token()
    row = Invitation(org_id=p.org.id, email=body.email, role=body.role, token_hash=hashed, invited_by=p.user.id,
                     expires_at=datetime.now(UTC) + timedelta(days=7))
    db.add(row)
    p.audit(db, "member.invited", role=body.role)
    db.commit()
    send_email(body.email, *email.invitation(token, p.org.name, body.role))
    return InviteOut.model_validate(row, from_attributes=True)


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: uuid.UUID, p: Admin, db: Db) -> None:
    row = db.scalar(select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == p.org.id))
    if row is None:
        raise not_found("Invitation")
    db.delete(row)
    p.audit(db, "member.invitation_revoked")
    db.commit()


@router.post("/invitations/preview")
def preview_invitation(body: TokenIn, request: Request, db: Db) -> InvitePreview:
    rate_limit("token", client_ip(request), 30, 600)
    row = organizations.find_invitation(db, body.token)
    return InvitePreview(organization=db.get_one(Organization, row.org_id).name, email=row.email, role=row.role,
                         account_exists=bool(db.scalar(select(User.id).where(User.email == row.email))))


@router.post("/invitations/accept")
def accept(body: TokenIn, request: Request, user: CurrentUser, db: Db) -> Message:
    rate_limit("token", client_ip(request), 30, 600)
    organizations.accept_invitation(db, organizations.find_invitation(db, body.token), user)
    db.commit()
    return Message(message="joined")


# --- audit ---------------------------------------------------------------------------------------

@router.get("/audit-events")
def audit_events(p: Admin, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 50,
                 offset: Annotated[int, Query(ge=0)] = 0) -> AuditPage:
    where = AuditEvent.org_id == p.org.id
    rows = db.scalars(select(AuditEvent).where(where).order_by(AuditEvent.created_at.desc(), AuditEvent.id)
                      .limit(limit).offset(offset))
    return AuditPage(items=[AuditOut.model_validate(r, from_attributes=True) for r in rows],
                     total=db.scalar(select(func.count()).select_from(AuditEvent).where(where)))
