"""Authentication, tenant selection and role checks shared by every route."""
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db, set_tenant
from app.core.errors import AppError
from app.core.redis import rate_limit
from app.core.security import digest
from app.models import ApiKey, Membership, Organization, User, UserSession
from app.services import audit
from app.services.plans import effective_plan

COOKIE = "stratify_session"
RANK = {"viewer": 0, "reviewer": 1, "admin": 2, "owner": 3}
Db = Annotated[Session, Depends(get_db)]


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy and (fwd := request.headers.get("x-forwarded-for")):
        # The proxy appends the address it saw; anything to the left was sent by the client.
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _check_csrf(request: Request) -> None:
    # A cross-site form cannot set this header, and CORS is not enabled, so its presence proves same origin.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "stratify":
        raise AppError(403, "csrf", "This request did not come from the Stratify app.")


def current_session(request: Request, db: Db) -> UserSession:
    token = request.cookies.get(COOKIE)
    now = datetime.now(UTC)
    row = db.scalar(select(UserSession).where(UserSession.token_hash == digest(token))) if token else None
    if row is None or row.expires_at <= now or row.last_seen_at <= now - timedelta(
            hours=get_settings().session_idle_hours):
        raise AppError(401, "unauthenticated", "Please sign in.")
    _check_csrf(request)
    if row.last_seen_at < now - timedelta(minutes=5):
        row.last_seen_at = now
        db.commit()
    return row


def current_user(session: Annotated[UserSession, Depends(current_session)], db: Db) -> User:
    return db.get_one(User, session.user_id)


CurrentUser = Annotated[User, Depends(current_user)]


@dataclass
class Principal:
    org: Organization
    role: str
    user: User | None = None
    api_key: ApiKey | None = None

    @property
    def label(self) -> str:
        return self.user.full_name if self.user else f"API key: {self.api_key.name}"

    @property
    def actor_id(self) -> uuid.UUID | None:
        return self.user.id if self.user else self.api_key.id

    def audit(self, db: Session, action: str, entity_id: uuid.UUID | None = None, **detail) -> None:
        audit.record(db, self.org.id, action, actor_id=self.actor_id, actor_label=self.label,
                     entity_id=entity_id, **detail)


def principal(request: Request, db: Db) -> Principal:
    """Resolve who is calling and for which organization, then pin the session to that tenant."""
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        key = db.scalar(select(ApiKey).where(ApiKey.key_hash == digest(auth[7:]), ApiKey.revoked_at.is_(None)))
        if key is None:
            rate_limit("bad_key", client_ip(request), 30, 60)
            raise AppError(401, "invalid_api_key", "The API key is not valid.")
        rate_limit("api", str(key.id), 120, 60)
        org = db.get_one(Organization, key.org_id)
        if not effective_plan(org).integrations:
            raise AppError(402, "plan_required", "The REST API needs the Growth plan or higher.")
        now = datetime.now(UTC)
        if key.last_used_at is None or key.last_used_at < now - timedelta(minutes=1):
            key.last_used_at = now
            db.commit()
        set_tenant(db, org.id)
        return Principal(org=org, role="reviewer" if key.can_write else "viewer", api_key=key)

    user = current_user(current_session(request, db), db)
    # Images and downloads are plain links and cannot send a header, so `org` is accepted too.
    wanted = request.headers.get("x-org-id") or request.query_params.get("org")
    try:
        org_id = uuid.UUID(wanted or "")
    except ValueError:
        raise AppError(400, "org_required", "Choose an organization first.") from None
    member = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.org_id == org_id))
    if member is None:
        raise AppError(403, "forbidden", "You are not a member of this organization.")
    if member.organization.require_two_factor and not user.totp_enabled_at:
        raise AppError(403, "two_factor_setup", f"{member.organization.name} requires two-factor sign-in. Set it up to continue.")
    set_tenant(db, org_id)
    return Principal(org=member.organization, role=member.role, user=user)


def require(role: str, *, human: bool = False):
    """Dependency: at least `role`. `human` routes refuse API keys."""
    def check(p: Annotated[Principal, Depends(principal)]) -> Principal:
        if human and p.user is None:
            raise AppError(403, "forbidden", "This action needs a signed-in person, not an API key.")
        if RANK[p.role] < RANK[role]:
            raise AppError(403, "forbidden", f"This action needs the {role} role.")
        return p
    return check


Viewer = Annotated[Principal, Depends(require("viewer"))]
Reviewer = Annotated[Principal, Depends(require("reviewer"))]
HumanReviewer = Annotated[Principal, Depends(require("reviewer", human=True))]
Admin = Annotated[Principal, Depends(require("admin", human=True))]
Owner = Annotated[Principal, Depends(require("owner", human=True))]
