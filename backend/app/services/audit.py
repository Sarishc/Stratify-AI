import uuid

from sqlalchemy.orm import Session

from app.models import AuditEvent


def record(db: Session, org_id: uuid.UUID, action: str, *, actor_id: uuid.UUID | None = None,
           actor_label: str = "System", entity_id: uuid.UUID | None = None, **detail) -> None:
    """Add an audit event to the current transaction. `detail` never carries document content."""
    db.add(AuditEvent(org_id=org_id, actor_id=actor_id, actor_label=actor_label[:120], action=action,
                      entity_id=entity_id, detail=detail))
