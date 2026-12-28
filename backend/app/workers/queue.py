"""Celery application and the helpers that enqueue work."""
import uuid

from celery import Celery
from celery.schedules import crontab
from kombu.exceptions import OperationalError

from app.core.config import get_settings
from app.core.logging import log

celery = Celery("stratify", broker=get_settings().redis_url, include=["app.workers.tasks"])
celery.conf.update(
    task_acks_late=True,                 # a killed worker's job is delivered again
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,        # one slow document does not hold others back
    task_time_limit=600, task_soft_time_limit=570,
    broker_transport_options={"visibility_timeout": 900},
    broker_connection_retry_on_startup=True,
    task_ignore_result=True,
    task_serializer="json", accept_content=["json"],
    worker_hijack_root_logger=False,
    worker_max_tasks_per_child=200,      # bounds memory growth in the PDF and OCR libraries
    worker_max_memory_per_child=1_000_000,  # KiB; a scan normally peaks near 700 MB
    timezone="UTC",
    beat_schedule={
        "heartbeat": {"task": "heartbeat", "schedule": 30.0},
        "recover-stuck": {"task": "recover_stuck", "schedule": 60.0},
        "watch": {"task": "watch", "schedule": 300.0},
        "retention": {"task": "apply_retention", "schedule": crontab(hour=3, minute=15)},
        "subscriptions": {"task": "check_subscriptions", "schedule": crontab(hour="*/6", minute=45)},
        "cleanup": {"task": "cleanup_expired", "schedule": crontab(hour=4, minute=15)},
    },
)


def send_email(to: str, subject: str, body: str) -> None:
    celery.send_task("send_email", args=[to, subject, body])


def _hand_over(task: str, *ids: uuid.UUID) -> None:
    """For work already saved in the database. If the queue is down, the scheduler finds it there later, so the
    request that saved it must not report a failure."""
    try:
        celery.send_task(task, args=[str(i) for i in ids])
    except OperationalError as exc:
        log.error("queue_unavailable", task=task, error_type=type(exc).__name__)


def process_document(org_id: uuid.UUID, document_id: uuid.UUID) -> None:
    _hand_over("process_document", org_id, document_id)


def sync_accounting(org_id: uuid.UUID, connection_id: uuid.UUID) -> None:
    _hand_over("sync_accounting", org_id, connection_id)


def deliver_webhook(org_id: uuid.UUID, delivery_id: uuid.UUID) -> None:
    _hand_over("deliver_webhook", org_id, delivery_id)
