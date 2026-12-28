"""Everything an organization holds, as one ZIP: original files, values, history and members."""
import json
import uuid
import zipfile
from collections.abc import Iterator

from sqlalchemy import select

from app.core import storage
from app.core.db import tenant_session
from app.models import AuditEvent, Comment, CustomField, Document, ExtractedField, FieldCorrection, LineItem, Membership, Organization, User, ValidationIssue, Vendor

INTERNAL = {"org_id", "storage_key", "document_id", "stripe_customer_id", "stripe_subscription_id"}


class _Pipe:
    """A file that forgets what has been read from it, so the archive never has to fit in memory."""
    def __init__(self):
        self.parts: list[bytes] = []

    def write(self, data: bytes) -> int:
        self.parts.append(bytes(data))
        return len(data)

    def flush(self) -> None: ...

    def take(self) -> bytes:
        data = b"".join(self.parts)
        self.parts.clear()
        return data


def _row(item) -> dict:
    return {c.key: getattr(item, c.key) for c in item.__table__.columns if c.key not in INTERNAL}


def _json(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, default=str)


def stream(org_id: uuid.UUID) -> Iterator[bytes]:
    pipe = _Pipe()
    with tenant_session(org_id) as db, zipfile.ZipFile(pipe, "w", zipfile.ZIP_DEFLATED) as z:
        members = db.execute(select(User.id, User.full_name, User.email, Membership.role).join(Membership, Membership.user_id == User.id)
                             .where(Membership.org_id == org_id)).all()
        z.writestr("organization.json", _json({
            "organization": _row(db.get_one(Organization, org_id)), "members": [dict(m._mapping) for m in members],
            "vendors": [_row(v) for v in db.scalars(select(Vendor))], "custom_fields": [_row(c) for c in db.scalars(select(CustomField))]}))
        yield pipe.take()
        missing = []
        for doc_id in db.scalars(select(Document.id).order_by(Document.created_at)).all():
            doc = db.get(Document, doc_id)
            if doc is None:  # deleted while the archive was being written
                continue
            parts = {name: [_row(r) for r in db.scalars(select(model).where(model.document_id == doc_id))] for name, model in (
                ("values", ExtractedField), ("line_items", LineItem), ("issues", ValidationIssue), ("corrections", FieldCorrection),
                ("comments", Comment))}
            z.writestr(f"documents/{doc_id}/record.json", _json(_row(doc) | parts))
            try:
                data = storage.get(doc.storage_key)
            except FileNotFoundError:
                missing.append(str(doc_id))
            else:
                z.writestr(zipfile.ZipInfo(f"documents/{doc_id}/original-{doc.original_filename}"), data)
            db.expunge_all()
            yield pipe.take()
        z.writestr("activity.json", _json([_row(e) for e in db.scalars(select(AuditEvent).order_by(AuditEvent.created_at))]))
        if missing:
            z.writestr("MISSING_FILES.txt", "The original file of these documents could not be found:\n" + "\n".join(missing) + "\n")
        yield pipe.take()
        z.close()
        yield pipe.take()
