"""What can go wrong while nobody is looking, and telling the operator by email.

This runs in the worker, so it cannot report that the worker itself, or the whole machine, has stopped. For that an
outside monitor must ask GET /api/v1/status. Both are needed: DEPLOYMENT_PLAN.md, "Watch".
"""
import shutil
import time
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from redis import RedisError
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core import redis as redis_module
from app.core.config import get_settings
from app.core.db import SessionLocal, tenant_session
from app.core.errors_seen import KEY as ERRORS
from app.core.logging import log
from app.models import Document

HEARTBEAT = "stratify:worker:heartbeat"
BACKUP = "stratify:backup:last"        # written by scripts/backup.sh, as seconds since 1970
OPEN = "stratify:watch:open"           # problem -> when it was last reported
AGAIN = 12 * 3600
WAITING_MINUTES = 15
DISK_FREE = 0.2
BACKUP_HOURS = 26


def alive() -> bool:
    """Can people use the product, and is their work being done?"""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return bool(redis_module.client.get(HEARTBEAT))
    except (SQLAlchemyError, RedisError):
        return False


def problems(organizations: Iterable[uuid.UUID]) -> dict[str, str]:
    found = {}
    now, stuck = datetime.now(UTC), 0
    for org_id in organizations:
        with tenant_session(org_id) as db:
            stuck += db.scalar(select(func.count()).select_from(Document).where(
                Document.org_id == org_id, Document.status.in_(("queued", "processing")),
                Document.created_at < now - timedelta(minutes=WAITING_MINUTES),
                # Not one that was handed to a worker, or asked for again, a moment ago.
                or_(Document.processing_started_at.is_(None), Document.processing_started_at < now - timedelta(minutes=5)))) or 0
    if stuck:
        found["documents_waiting"] = f"{stuck} documents have waited more than {WAITING_MINUTES} minutes to be read. Look at the worker."
    s = get_settings()
    if s.storage_backend == "local":
        disk = shutil.disk_usage(s.storage_dir)
        if disk.free / disk.total < DISK_FREE:
            found["disk"] = f"Only {disk.free / disk.total:.0%} of the disk is free."
    if s.deployed:
        last = redis_module.client.get(BACKUP)
        if last is None:
            found["backup"] = "No backup has been recorded. Run scripts/backup.sh and schedule it."
        elif (hours := (time.time() - int(last)) / 3600) > BACKUP_HOURS:
            found["backup"] = f"The last backup was {hours:.0f} hours ago."
    pipe = redis_module.client.pipeline()
    pipe.hgetall(ERRORS)
    pipe.delete(ERRORS)
    for name, count in sorted(pipe.execute()[0].items()):
        found[f"error:{name.decode()}"] = f"{int(count)} × {name.decode()} in the logs. Find them with: docker compose logs | grep {name.decode()}"
    return found


def report(found: dict[str, str]) -> tuple[str, str] | None:
    """The email to send now, if any: what is new or still open after 12 hours, and what is over."""
    r, now = redis_module.client, time.time()
    known = {k.decode(): float(v) for k, v in r.hgetall(OPEN).items()}
    tell = [k for k in found if now - known.get(k, 0) > AGAIN]
    # An error in the logs is an event, not a state, so it never "ends"; it is only not repeated for a while.
    over = [k for k in known if k not in found and not k.startswith("error:")]
    expired = [k for k in known if k.startswith("error:") and k not in found and now - known[k] > AGAIN]
    if tell:
        r.hset(OPEN, mapping=dict.fromkeys(tell, now))
    if over or expired:
        r.hdel(OPEN, *over, *expired)
    if not tell and not over:
        return None
    lines = [found[k] for k in tell] + [f"Over: {k.replace('_', ' ')}." for k in over]
    return f"Stratify AI ({get_settings().environment}): {'needs attention' if tell else 'back to normal'}", "\n".join(lines) + "\n"


def run(organizations: Iterable[uuid.UUID]) -> tuple[str, str] | None:
    message = report(problems(organizations))
    if message:
        log.warning("watch_report", subject=message[0])
    return message
