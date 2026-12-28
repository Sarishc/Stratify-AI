"""Tasks for the person who runs the installation, from the server's shell only.

python -m app.admin reset-two-factor person@example.com   after checking who is asking, by phone or in person
python -m app.admin reencrypt                             after changing ENCRYPTION_KEY; then the old key can be removed
python -m app.admin stripe-setup                          create our plans in Stripe and print the settings for .env
"""
import sys

from sqlalchemy import delete, select

from app.core import storage
from app.core.db import SessionLocal, tenant_session
from app.core.logging import configure_logging, log
from app.core.security import cipher
from app.models import AccountingConnection, Document, Organization, User, UserSession, WebhookEndpoint
from app.services import billing, email, two_factor
from app.workers.queue import send_email


def reset_two_factor(address: str) -> bool:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == address.strip().lower()))
        if user is None:
            return False
        two_factor.disable(db, user)
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.commit()
        log.warning("two_factor_reset_by_operator", user_id=str(user.id))
        send_email(user.email, *email.security_change("Two-factor sign-in was turned off by support"))
        return True


def reencrypt() -> tuple[int, int]:
    """Put every file and stored secret under the current key. Safe to repeat, and while the product is running."""
    rotate = cipher().rotate
    done = missing = 0
    with SessionLocal() as db:
        orgs = list(db.scalars(select(Organization.id)))
        for user in db.scalars(select(User).where(User.totp_secret.is_not(None)).with_for_update()):
            user.totp_secret = rotate(user.totp_secret)
            done += 1
        db.commit()
    for org_id in orgs:
        with tenant_session(org_id) as db:
            for endpoint in db.scalars(select(WebhookEndpoint).with_for_update()):
                endpoint.secret_encrypted = rotate(endpoint.secret_encrypted.encode()).decode()
                done += 1
            for conn in db.scalars(select(AccountingConnection).where(AccountingConnection.tokens_encrypted.is_not(None)).with_for_update()):
                conn.tokens_encrypted = rotate(conn.tokens_encrypted.encode()).decode()
                done += 1
            db.commit()
            for doc_id in db.scalars(select(Document.id)).all():
                # Locked, so a document deleted meanwhile is not written back.
                row = db.execute(select(Document.storage_key, Document.page_count).where(Document.id == doc_id).with_for_update()).first()
                if row is None:
                    continue
                key, pages = row
                # The document, then its cached page pictures, which may not exist.
                for name in [key, *(f"{key}.p{n}" for n in range(1, (pages or 0) + 1))]:
                    try:
                        storage.backend().write(name, rotate(storage.backend().read(name)))
                        done += 1
                    except FileNotFoundError:
                        missing += name == key
                db.commit()
    return done, missing


if __name__ == "__main__":
    configure_logging()
    if sys.argv[1:] == ["reencrypt"]:
        count, gone = reencrypt()
        print(f"{count} items are under the current key, {gone} files are missing. Check with: python -m app.verify_storage")
        sys.exit(1 if gone else 0)
    if sys.argv[1:] == ["stripe-setup"]:
        for name, value in billing.set_up(billing.client()).items():
            print(f"{name}={value}")
        sys.exit()
    if len(sys.argv) != 3 or sys.argv[1] != "reset-two-factor":
        sys.exit(__doc__)
    sys.exit(None if reset_two_factor(sys.argv[2]) else "No such account.")
