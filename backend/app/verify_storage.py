"""Open every stored document and compare it with its fingerprint:  python -m app.verify_storage

Run after a restore or a key rotation. Exits with an error if any file is missing, damaged or cannot be decrypted.
"""
import hashlib
import sys

from sqlalchemy import select

from app.core import storage
from app.core.db import SessionLocal, tenant_session
from app.models import Document, Organization


def main() -> int:
    with SessionLocal() as db:
        orgs = list(db.scalars(select(Organization.id)))
    checked, bad = 0, []
    for org_id in orgs:
        with tenant_session(org_id) as db:
            for doc in db.scalars(select(Document)).all():
                checked += 1
                try:
                    if hashlib.sha256(storage.get(doc.storage_key)).hexdigest() != doc.sha256:
                        bad.append((doc.id, "content differs"))
                except Exception as exc:  # any failure at all means this file cannot be used
                    bad.append((doc.id, type(exc).__name__))
    for doc_id, why in bad:
        print(f"{doc_id}: {why}")
    print(f"{checked} documents checked, {len(bad)} unusable")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
