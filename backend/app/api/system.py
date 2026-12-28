"""Health, metrics for operators, and enterprise enquiries."""
import hmac
import os
from typing import Annotated

from fastapi import APIRouter, Request, Response
from kombu.exceptions import OperationalError
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, CollectorRegistry, generate_latest, multiprocess
from pydantic import BaseModel, StringConstraints
from redis import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import Email, Message, Name
from app.api.deps import Db, client_ip
from app.core import redis as redis_module
from app.core.config import get_settings
from app.core.errors import not_found
from app.core.logging import log
from app.models import ContactRequest
from app.services import email, watch
from app.services.watch import HEARTBEAT
from app.workers.queue import send_email

probes = APIRouter(include_in_schema=False)
router = APIRouter(tags=["Contact"])


@probes.get("/healthz")
def healthz() -> dict:
    """The process is up."""
    return {"status": "ok"}


@probes.get("/readyz")
def readyz(response: Response, db: Db) -> dict:
    """The API can serve traffic. The worker is reported but does not take the API out of rotation."""
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except SQLAlchemyError as exc:
        log.error("readiness_database", error_type=type(exc).__name__)
        checks["database"] = "failed"
    try:
        checks["worker"] = "ok" if redis_module.client.get(HEARTBEAT) else "no recent heartbeat"
        checks["redis"] = "ok"
    except RedisError as exc:
        log.error("readiness_redis", error_type=type(exc).__name__)
        checks["redis"], checks["worker"] = "failed", "unknown"
    ready = checks["database"] == checks["redis"] == "ok"
    response.status_code = 200 if ready else 503
    return {"status": "ready" if ready else "not ready", "checks": checks}


@probes.get("/metrics")
def prometheus(request: Request) -> Response:
    token = get_settings().metrics_token
    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    if token is None or not hmac.compare_digest(given.encode(), token.get_secret_value().encode()):
        raise not_found("Page")
    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:  # add up all API processes, not only the one answering
        web = CollectorRegistry()
        multiprocess.MultiProcessCollector(web)
    else:
        web = REGISTRY
    try:
        jobs = f"# HELP jobs_waiting Jobs not yet taken by a worker\n# TYPE jobs_waiting gauge\njobs_waiting {redis_module.client.llen('celery')}\n"
    except RedisError:
        jobs = ""  # /readyz reports the outage; the other figures are still useful
    return Response(generate_latest(web) + jobs.encode(), media_type=CONTENT_TYPE_LATEST)


@router.get("/status", tags=["Status"])
def status(response: Response, request: Request) -> dict[str, str]:
    """For an outside monitor: 200 when the product works, including the reading of documents, and 503 when it does not."""
    redis_module.rate_limit("status", client_ip(request), 60, 60)
    ok = watch.alive()
    response.status_code = 200 if ok else 503
    return {"status": "ok" if ok else "problem"}


class ContactIn(BaseModel):
    name: Name
    email: Email
    company: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=3000)]


@router.post("/contact", status_code=202)
def contact(body: ContactIn, request: Request, db: Db) -> Message:
    redis_module.rate_limit("contact", client_ip(request), 5, 3600)
    db.execute(ContactRequest.__table__.insert().values(**body.model_dump()))
    db.commit()
    if to := get_settings().contact_email:
        try:
            send_email(to, *email.contact_request(body.name, body.email, body.company, body.message))
        except OperationalError as exc:  # the message itself is saved
            log.error("contact_notification_failed", error_type=type(exc).__name__)
    return Message(message="Thank you. We have your message.")
