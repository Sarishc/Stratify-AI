"""API entry point."""
import time
import uuid

import structlog
from fastapi import FastAPI
from prometheus_client import Counter, Histogram
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api import accounting, auth, billing, documents, insights, integrations, orgs, system
from app.core import errors
from app.core.config import get_settings
from app.core.logging import configure_logging, log

configure_logging()
REQUESTS = Counter("http_requests_total", "Requests", ["method", "route", "status"])
LATENCY = Histogram("http_request_seconds", "Request duration", ["route"])
MAX_BODY = 100 * 1024 * 1024
HEADERS = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer"),
           (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")]


class TooLarge(Exception):
    pass


class RequestMiddleware:
    """Request id, one log line per request, metrics, security headers and a body size cap."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id, started, status, size, sent = uuid.uuid4().hex, time.perf_counter(), 500, 0, False
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        docs = scope["path"].endswith("/docs")

        async def limited() -> Message:
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise TooLarge
            return message

        async def wrapped(message: Message) -> None:
            nonlocal status, sent
            if message["type"] == "http.response.start":
                status, sent = message["status"], True
                extra = HEADERS[:3] if docs else HEADERS
                if not any(k == b"cache-control" for k, _ in message["headers"]):
                    extra = [*extra, (b"cache-control", b"no-store")]
                message["headers"] = [*message["headers"], *extra, (b"x-request-id", request_id.encode())]
            await send(message)

        try:
            declared = dict(scope["headers"]).get(b"content-length", b"0")
            if declared.isdigit() and int(declared) > MAX_BODY:
                raise TooLarge
            await self.app(scope, limited, wrapped)
        except TooLarge:
            status = 413
            if not sent:
                body = b'{"error":{"code":"request_too_large","message":"This upload is larger than 100 MB. Send fewer files at a time."}}'
                await wrapped({"type": "http.response.start", "status": 413, "headers": [
                    (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")]})
                await send({"type": "http.response.body", "body": body})
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")  # the template, so ids never reach the logs
            seconds = time.perf_counter() - started
            REQUESTS.labels(scope["method"], route, status).inc()
            LATENCY.labels(route).observe(seconds)
            if route not in ("/healthz", "/readyz", "/metrics"):
                log.info("request", method=scope["method"], route=route, status=status, ms=round(seconds * 1000, 1))


def create_app() -> FastAPI:
    get_settings()
    app = FastAPI(
        title="Stratify AI API", version="1.0.0", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
        description="Turn invoices, receipts and purchase orders into checked records.\n\n"
                    "Authenticate with `Authorization: Bearer strat_…` using a key from **Settings, API and webhooks**. "
                    "A key belongs to one organization. Read-only keys can list and export; keys with write access can also upload. "
                    "Approving a document always needs a signed-in person.\n\n"
                    "Errors have the shape `{\"error\": {\"code\", \"message\"}}`. The limit is 120 requests per minute per key.")
    errors.install(app)
    app.include_router(system.probes)
    for module in (auth, orgs, documents, insights, integrations, accounting, billing, system):
        app.include_router(module.router, prefix="/api/v1")
    app.add_middleware(RequestMiddleware)
    return app


app = create_app()
