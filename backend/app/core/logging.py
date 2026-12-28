"""Structured JSON logs. Values under sensitive keys are dropped before they are written."""
import logging
import sys

import structlog

from app.core import errors_seen

SENSITIVE = {
    "password", "token", "secret", "authorization", "cookie", "text", "value", "content",
    "email", "filename", "original_filename", "query", "question", "url",
}


def _scrub(_logger, _name, event: dict) -> dict:
    return {k: ("[redacted]" if k.lower() in SENSITIVE else v) for k, v in event.items()}


def _scrub_exception(_logger, _name, event: dict) -> dict:
    """PostgreSQL adds the refused row's own values on a DETAIL line."""
    if "exception" in event:
        event["exception"] = "\n".join(line for line in event["exception"].split("\n") if not line.lstrip().startswith("DETAIL:"))
    return event


def _count_errors(_logger, _name, event: dict) -> dict:
    if event.get("level") in ("error", "critical"):
        errors_seen.count(str(event.get("event")))
    return event


def configure_logging() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
    # These log request URLs, which can carry one-time tokens.
    for noisy in ("httpx", "httpx2", "httpcore", "uvicorn.access", "pdfminer", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    structlog.configure(processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _scrub,
        structlog.processors.format_exc_info,
        _scrub_exception,
        _count_errors,
        structlog.processors.JSONRenderer(),
    ], cache_logger_on_first_use=True)


log = structlog.get_logger()
