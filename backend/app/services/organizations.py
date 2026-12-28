"""Organization membership, invitations and deletion."""
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.db import set_tenant, tenant_session
from app.core.errors import AppError
from app.core.logging import log
from app.core.security import digest
from app.models import AccountingConnection, Document, Invitation, Membership, Organization, User
from app.services import accounting, audit, documents


def owner_count(db: Session, org_id: uuid.UUID) -> int:
    # Lock the owners, so two owners cannot demote each other at the same moment.
    return len(db.scalars(select(Membership.id).where(
        Membership.org_id == org_id, Membership.role == "owner").with_for_update()).all())


def seats_used(db: Session, org_id: uuid.UUID) -> int:
    members = db.scalar(select(func.count()).select_from(Membership).where(Membership.org_id == org_id))
    invited = db.scalar(select(func.count()).select_from(Invitation).where(
        Invitation.org_id == org_id, Invitation.expires_at > func.now()))
    return members + invited


def find_invitation(db: Session, token: str) -> Invitation:
    invite = db.scalar(select(Invitation).where(Invitation.token_hash == digest(token),
                                                Invitation.expires_at > datetime.now(UTC)))
    if invite is None:
        raise AppError(400, "invalid_token", "This invitation has expired or was withdrawn. Ask for a new one.")
    return invite


def accept_invitation(db: Session, invite: Invitation, user: User) -> None:
    if invite.email != user.email:
        raise AppError(403, "invite_mismatch", "This invitation was sent to a different email address.")
    set_tenant(db, invite.org_id)
    if not db.scalar(select(Membership.id).where(Membership.org_id == invite.org_id, Membership.user_id == user.id)):
        db.add(Membership(org_id=invite.org_id, user_id=user.id, role=invite.role))
        audit.record(db, invite.org_id, "member.joined", actor_id=user.id, actor_label=user.full_name,
                     role=invite.role)
    db.delete(invite)


def check_deletable(org: Organization) -> None:
    if org.subscription_status in ("active", "trialing", "past_due", "unpaid") and not org.cancel_at_period_end:
        raise AppError(409, "active_subscription",
                       f"Cancel the subscription for {org.name} first, so you are not charged again.")


def delete_organization(org_id: uuid.UUID) -> None:
    """Remove stored files, then every row. Files go first: a failure leaves records to retry from."""
    with tenant_session(org_id) as db:
        files = db.execute(select(Document.storage_key, Document.page_count)).all()
        for key, pages in files:
            documents.delete_files(key, pages)
        for conn in db.scalars(select(AccountingConnection).where(AccountingConnection.org_id == org_id)):
            accounting.disconnect(conn)  # end our permission at the provider too, if it answers
        db.execute(delete(Organization).where(Organization.id == org_id))
        db.commit()
    log.info("organization_deleted", org_id=str(org_id), documents=len(files))
