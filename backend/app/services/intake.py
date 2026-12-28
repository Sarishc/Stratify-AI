"""Accepting an uploaded file: type check by content, size and page limits, duplicates, quota, storage."""
import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Principal
from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Document, Organization, UsageRecord
from app.services.plans import documents_used, effective_plan

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXTENSIONS = {"application/pdf": {".pdf"}, "image/png": {".png"}, "image/jpeg": {".jpg", ".jpeg"}, XLSX: {".xlsx"},
              "text/csv": {".csv"}}
UNSUPPORTED = AppError(415, "unsupported_type", "Upload a PDF, JPG, PNG, CSV or XLSX file.")


@dataclass
class Accepted:
    document: Document
    created: bool


def sniff(data: bytes, filename: str) -> str:
    """The real type, from the content. The browser's claim is never used."""
    ext = PurePath(filename.lower()).suffix
    if data[:1024].lstrip().startswith(b"%PDF-"):
        mime = "application/pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            raise AppError(422, "corrupt_file", "This file is damaged and could not be opened.") from None
        if "xl/workbook.xml" not in names or any(n.endswith("vbaProject.bin") for n in names):
            raise UNSUPPORTED
        mime = XLSX
    elif ext == ".csv" and b"\x00" not in data[:8192]:
        mime = "text/csv"
    else:
        raise UNSUPPORTED
    if ext not in EXTENSIONS[mime]:
        raise AppError(415, "type_mismatch", f"The file name ends in {ext or 'nothing'}, but its content is "
                       f"{mime.split('/')[-1].split('.')[-1].upper()}. Rename it and try again.")
    return mime


def clean_name(name: str | None) -> str:
    name = PurePath((name or "").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", name).strip()
    if len(name) > 200:
        stem, ext = PurePath(name).stem, PurePath(name).suffix[:10]
        name = stem[:200 - len(ext)] + ext
    return name or "document"


def accept(db: Session, p: Principal, filename: str | None, data: bytes) -> Accepted:
    """Store one file and create its document. The caller commits, then queues processing."""
    limit = get_settings().max_upload_mb
    if not data:
        raise AppError(422, "empty_file", "This file is empty.")
    if len(data) > limit * 1024 * 1024:
        raise AppError(413, "file_too_large", f"This file is larger than the {limit} MB limit.")
    name = clean_name(filename)
    mime = sniff(data, name)
    sha = hashlib.sha256(data).hexdigest()

    # Locking the organization makes the duplicate check and the quota exact under parallel uploads.
    org = db.scalar(select(Organization).where(Organization.id == p.org.id).with_for_update())
    same = db.scalar(select(Document).where(Document.org_id == org.id, Document.sha256 == sha).limit(1))
    if same:
        return Accepted(same, created=False)
    plan = effective_plan(org)
    if documents_used(db, org) >= plan.documents:
        raise AppError(402, "quota_exceeded", f"You have used all {plan.documents} documents in the {plan.name} plan "
                       "this month. Upgrade to continue now, or wait until next month.")
    doc_id = uuid.uuid4()
    doc = Document(id=doc_id, org_id=org.id, uploaded_by=p.user.id if p.user else None,
                   source="web" if p.user else "api", original_filename=name, mime_type=mime, size_bytes=len(data),
                   sha256=sha, storage_key=f"{org.id}/{doc_id}", status="queued")
    db.add(doc)
    db.add(UsageRecord(document_id=doc_id, org_id=org.id))
    p.audit(db, "document.uploaded", doc_id, size_bytes=len(data), type=mime)
    db.flush()
    storage.put(doc.storage_key, data)
    return Accepted(doc, created=True)
