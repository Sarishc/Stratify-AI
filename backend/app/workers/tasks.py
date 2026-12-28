"""Background jobs. Arguments are ids only; document content never enters the queue."""
import smtplib
import uuid
from datetime import UTC, datetime, timedelta

from celery.signals import setup_logging
from sqlalchemy import delete, func, or_, select

from app.core.config import get_settings
from app.core.db import SessionLocal, tenant_session
from app.core.logging import configure_logging, log
from app.core.redis import client as redis_client
from app.models import AuthToken, Invitation, Organization, UserSession, WebhookDelivery
from app.services import accounting, billing, documents, email, watch, webhooks
from app.workers import queue
from app.workers.queue import celery


@setup_logging.connect
def _logging(**_) -> None:
    configure_logging()


def _organizations() -> list[tuple[uuid.UUID, int | None]]:
    with SessionLocal() as db:
        return list(db.execute(select(Organization.id, Organization.retention_days)).all())


@celery.task(name="process_document", bind=True, max_retries=documents.MAX_ATTEMPTS)
def process_document(self, org_id: str, document_id: str) -> None:
    try:
        documents.process(uuid.UUID(org_id), uuid.UUID(document_id))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=5 * 2 ** self.request.retries) from exc


@celery.task(name="send_email", bind=True, max_retries=5)
def send_email(self, to: str, subject: str, body: str) -> None:
    try:
        email.deliver(to, subject, body)
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("email_failed", error_type=type(exc).__name__, attempt=self.request.retries + 1)
        raise self.retry(countdown=30 * 2 ** self.request.retries) from None


@celery.task(name="deliver_webhook")
def deliver_webhook(org_id: str, delivery_id: str) -> None:
    webhooks.deliver(uuid.UUID(org_id), uuid.UUID(delivery_id))


@celery.task(name="sync_accounting")
def sync_accounting(org_id: str, connection_id: str) -> None:
    accounting.sync(uuid.UUID(org_id), uuid.UUID(connection_id))


@celery.task(name="recover_stuck")
def recover_stuck() -> None:
    for org_id, _ in _organizations():
        for document_id in documents.recover_stuck(org_id):
            log.warning("document_requeued", document_id=str(document_id))
            queue.process_document(org_id, document_id)
        webhooks.dispatch(org_id, webhooks.due(org_id))
        accounting.dispatch(org_id, accounting.due(org_id))


@celery.task(name="apply_retention")
def apply_retention() -> None:
    for org_id, days in _organizations():
        if days and (count := documents.apply_retention(org_id, days)):
            log.info("retention_applied", org_id=str(org_id), deleted=count)


@celery.task(name="cleanup_expired")
def cleanup_expired() -> None:
    now = datetime.now(UTC)
    idle = now - timedelta(hours=get_settings().session_idle_hours)
    with SessionLocal() as db:
        db.execute(delete(UserSession).where(or_(UserSession.expires_at < now, UserSession.last_seen_at < idle)))
        db.execute(delete(AuthToken).where(AuthToken.expires_at < now - timedelta(days=7)))
        db.execute(delete(Invitation).where(Invitation.expires_at < now - timedelta(days=30)))
        db.commit()
    for org_id, _ in _organizations():
        with tenant_session(org_id) as db:
            db.execute(delete(WebhookDelivery).where(WebhookDelivery.org_id == org_id,
                                                     WebhookDelivery.created_at < func.now() - timedelta(days=30)))
            db.commit()


@celery.task(name="check_subscriptions")
def check_subscriptions() -> None:
    billing.refresh_all()


@celery.task(name="watch")
def watch_installation() -> None:
    message = watch.run(org_id for org_id, _ in _organizations())
    if message and (to := get_settings().alert_email):
        queue.send_email(to, *message)


@celery.task(name="heartbeat")
def heartbeat() -> None:
    redis_client.set(watch.HEARTBEAT, datetime.now(UTC).isoformat(), ex=180)
