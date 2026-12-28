"""Signed webhooks. Destinations are customer-supplied, so every request is guarded against SSRF."""
import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import tenant_session
from app.core.errors import AppError
from app.core.logging import log
from app.core.security import decrypt
from app.models import Organization, WebhookDelivery, WebhookEndpoint
from app.services.plans import effective_plan
from app.workers import queue

EVENTS = ("document.processed", "document.failed", "document.approved", "document.rejected", "document.deleted")
RETRY_MINUTES = (1, 5, 30, 120, 720)


class Blocked(Exception):
    """The destination is not a public address."""


def resolve(url: str) -> tuple[str, str]:
    """Return (host, address) after checking that every address the name resolves to is public."""
    parts = urlsplit(url)
    if get_settings().webhook_allow_private:
        return parts.hostname, parts.hostname
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise Blocked("The address must start with https://")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise Blocked("The address could not be found") from exc
    addresses = [i[4][0] for i in infos]
    for a in addresses:
        ip = ipaddress.ip_address(a.split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise Blocked("The address is not on the public internet")
    return parts.hostname, addresses[0]


def check_url(url: str) -> None:
    try:
        resolve(url)
    except Blocked as exc:
        raise AppError(422, "invalid_url", f"{exc}.") from exc


def sign(secret: str, timestamp: int, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def enqueue(db: Session, org_id: uuid.UUID, event: str, data: dict) -> list[uuid.UUID]:
    """Record deliveries in the caller's transaction, so an event exists exactly when its change does."""
    if not effective_plan(db.get_one(Organization, org_id)).integrations:
        return []
    ids = []
    for endpoint in db.scalars(select(WebhookEndpoint).where(WebhookEndpoint.org_id == org_id, WebhookEndpoint.active)):
        row = WebhookDelivery(id=uuid.uuid4(), org_id=org_id, endpoint_id=endpoint.id, event=event, payload=data)
        db.add(row)
        ids.append(row.id)
    return ids


def dispatch(org_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
    for i in ids:
        queue.deliver_webhook(org_id, i)


def deliver(org_id: uuid.UUID, delivery_id: uuid.UUID) -> None:
    with tenant_session(org_id) as db:
        row = db.scalar(select(WebhookDelivery).where(WebhookDelivery.id == delivery_id,
                                                      WebhookDelivery.status == "pending").with_for_update(skip_locked=True))
        if row is None:
            return
        endpoint = db.get_one(WebhookEndpoint, row.endpoint_id)
        url, secret = endpoint.url, decrypt(endpoint.secret_encrypted.encode()).decode()
        row.attempts += 1
        attempt = row.attempts
        # Claimed: the sweep leaves it alone until this attempt must be over.
        row.next_attempt_at = datetime.now(UTC) + timedelta(minutes=2)
        body = json.dumps({"id": str(row.id), "event": row.event, "created_at": row.created_at.isoformat(),
                           "data": row.payload}, separators=(",", ":")).encode()
        db.commit()

        code, error = None, None
        try:
            code = _post(url, secret, body)
            if not 200 <= code < 300:
                error = f"The endpoint answered {code}"
        except Blocked as exc:
            error = str(exc)
        except httpx.HTTPError as exc:
            error = {"ConnectTimeout": "Timed out while connecting", "ReadTimeout": "No answer within 10 seconds",
                     }.get(type(exc).__name__, "The connection failed")
        row = db.scalar(select(WebhookDelivery).where(WebhookDelivery.id == delivery_id).with_for_update())
        if row is None:
            return
        row.response_code, row.error = code, error
        if error is None:
            row.status, row.delivered_at, row.next_attempt_at = "delivered", datetime.now(UTC), None
        elif attempt > len(RETRY_MINUTES):
            row.status, row.next_attempt_at = "failed", None
        else:
            row.next_attempt_at = datetime.now(UTC) + timedelta(minutes=RETRY_MINUTES[attempt - 1])
        db.commit()
    log.info("webhook_attempt", delivery_id=str(delivery_id), attempt=attempt, code=code, ok=error is None)


def _post(url: str, secret: str, body: bytes) -> int:
    host, address = resolve(url)
    parts = urlsplit(url)
    # Connect to the address that was checked. A second DNS lookup could return a private one.
    target = f"[{address}]" if ":" in address else address
    netloc = f"{target}:{parts.port}" if parts.port else target
    pinned = parts._replace(netloc=netloc).geturl()
    now = int(time.time())
    headers = {"Host": f"{host}:{parts.port}" if parts.port else host, "Content-Type": "application/json",
               "User-Agent": "Stratify-Webhooks/1", "Stratify-Signature": f"t={now},v1={sign(secret, now, body)}"}
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
        with client.stream("POST", pinned, content=body, headers=headers, extensions={"sni_hostname": host}) as r:
            return r.status_code  # the body is never read


def due(org_id: uuid.UUID) -> list[uuid.UUID]:
    """Deliveries whose retry time has come, or whose queue message was lost."""
    now = datetime.now(UTC)
    with tenant_session(org_id) as db:
        return list(db.scalars(select(WebhookDelivery.id).where(
            WebhookDelivery.org_id == org_id, WebhookDelivery.status == "pending",
            or_(WebhookDelivery.next_attempt_at <= now,
                WebhookDelivery.next_attempt_at.is_(None) & (WebhookDelivery.created_at < now - timedelta(minutes=5))))
            .limit(500)))
