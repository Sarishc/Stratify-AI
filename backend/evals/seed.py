"""Fill a development installation with synthetic documents:  python -m evals.seed

Creates owner@demo.example and reviewer@demo.example in an organization named "Demo (synthetic data)" and
runs every document through the real pipeline. Refuses to run on a deployed installation.
"""
import os
import random
import secrets
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, text

from app.api.deps import Principal
from app.core.config import get_settings
from app.core.db import SessionLocal, set_tenant, tenant_session
from app.core.security import hash_password
from app.models import Document, Membership, Organization, User
from app.services import documents, intake
from app.services.plans import TRIAL_DAYS
from evals.corpus import DEV, HELDOUT, make, paged, scan


def main() -> None:
    if get_settings().environment not in ("development", "test"):
        sys.exit("The seed is for development only.")
    password = os.environ.get("SEED_PASSWORD") or secrets.token_urlsafe(12)
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "owner@demo.example")):
            sys.exit("Demo data already exists.")
        now = datetime.now(UTC)
        people = [User(email=f"{n}@demo.example", full_name=f, password_hash=hash_password(password), email_verified_at=now, trial_used_at=now)
                  for n, f in (("owner", "Robin Ellery"), ("reviewer", "Sam Okafor"))]
        org = Organization(name="Demo (synthetic data)", trial_ends_at=now + timedelta(days=TRIAL_DAYS))
        db.add_all([*people, org])
        db.flush()
        set_tenant(db, org.id)
        db.add_all([Membership(org_id=org.id, user_id=u.id, role=r) for u, r in zip(people, ("owner", "reviewer"), strict=True)])
        db.commit()
        org_id, owner, reviewer = org.id, people[0].id, people[1].id

    rng = random.Random(20)
    layouts = [*DEV, *HELDOUT]
    files = []
    for n in range(26):
        draw, kind, currency = layouts[n % len(layouts)]
        doc = make(rng, kind, currency, lines=36 if draw is paged else None)
        if n % 9 == 4:
            doc.total += Decimal("90.00")  # misprinted total
        data = draw(doc)
        files.append((f"{doc.number.lower()}.pdf", data) if n % 5 or draw is paged else (f"scan-{n:02d}.jpg", scan(data, rng)))
        if n == 7:
            doc.buyer = "Sent twice by the vendor"
            files.append((f"{doc.number.lower()}-copy.pdf", draw(doc)))
    files.append(("damaged.pdf", b"%PDF-1.4\nnot really a PDF"))

    ids = []
    for name, data in files:
        with tenant_session(org_id) as db:
            p = Principal(org=db.get_one(Organization, org_id), role="owner", user=db.get_one(User, owner))
            ids.append(intake.accept(db, p, name, data).document.id)
            db.commit()
    for i in ids:
        documents.process(org_id, i)

    approved = 0
    with tenant_session(org_id) as db:
        for n, i in enumerate(ids):
            db.execute(text("UPDATE documents SET created_at = now() - make_interval(days => :d) WHERE id = :i"), {"d": (len(ids) - n) * 4 // 5, "i": i})
            doc = db.get_one(Document, i)
            if doc.status == "ready" and n % 3:
                documents.approve(db, doc, reviewer, False)
                approved += 1
        db.commit()
    print(f"{len(ids)} documents, {approved} approved. Sign in as owner@demo.example or reviewer@demo.example.")
    if "SEED_PASSWORD" not in os.environ:
        print(f"Password: {password}")


if __name__ == "__main__":
    main()
