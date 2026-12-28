import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import structlog
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core import errors_seen, security, storage
from app.core import redis as redis_module
from app.core.config import Settings, get_settings
from app.core.logging import _scrub
from app.main import MAX_BODY
from app.services import watch
from app.workers import tasks

OK = dict(_env_file=None, environment="production", database_url="x", redis_url="x", encryption_key=Fernet.generate_key().decode(),
          app_url="https://app.example", email_backend="smtp", smtp_host="mail", alert_email="ops@app.example", stripe_secret_key=None, stripe_webhook_secret=None)


@pytest.mark.parametrize("change", [
    {"encryption_key": "short"}, {"app_url": "http://app.example"}, {"email_backend": "console"}, {"smtp_host": None}, {"alert_email": None}, {"rate_limit_enabled": False},
    {"webhook_allow_private": True}, {"ai_enabled": True}, {"storage_backend": "s3"}, {"stripe_secret_key": "sk_live_x", "stripe_webhook_secret": "w"},
    {"stripe_secret_key": "sk_test_x"}])
def test_unsafe_configuration_does_not_start(change, monkeypatch):
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET")
    monkeypatch.delenv("STRIPE_SECRET_KEY")
    Settings(**{k: v for k, v in OK.items() if v is not None})
    with pytest.raises(ValidationError):
        Settings(**{k: v for k, v in (OK | change).items() if v is not None})


def test_probes_and_headers(anon):
    assert anon.http.get("/healthz").json() == {"status": "ok"}
    r = anon.http.get("/readyz")
    assert r.status_code == 200 and r.json()["checks"]["database"] == "ok"
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'none'" in r.headers["content-security-policy"] and r.headers["x-request-id"]
    assert anon.http.get("/metrics").status_code == 404
    assert "sk_test" not in anon.http.get("/api/openapi.json").text


def test_metrics_need_the_token_and_show_waiting_jobs(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "metrics_token", SecretStr("scrape"))
    redis_module.client.delete("celery")
    redis_module.client.rpush("celery", "a", "b")
    try:
        assert anon.http.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 404
        body = anon.http.get("/metrics", headers={"Authorization": "Bearer scrape"}).text
    finally:
        redis_module.client.delete("celery")
    assert "jobs_waiting 2\n" in body and "http_requests_total" in body


@pytest.fixture
def quiet():
    keys = (watch.OPEN, watch.BACKUP, watch.HEARTBEAT, errors_seen.KEY)
    redis_module.client.delete(*keys)
    yield
    redis_module.client.delete(*keys)


def test_status_for_an_outside_monitor(anon, quiet):
    assert anon.get("/status").status_code == 503  # the worker has not reported
    tasks.heartbeat()
    assert anon.get("/status").json() == {"status": "ok"}


def test_operator_is_told_once_and_told_when_it_is_over(owner, invoice, jobs, sql, monkeypatch, quiet):
    monkeypatch.setattr(get_settings(), "alert_email", "ops@example.com")
    monkeypatch.setattr(watch, "DISK_FREE", 0)  # not a test of this computer
    sent = lambda: [(s, b) for to, s, b in jobs.emails if to == "ops@example.com"]  # noqa: E731
    tasks.watch_installation()
    assert not sent()
    doc = owner.add(invoice()[0])
    sql(f"UPDATE documents SET status = 'queued', created_at = now() - interval '1 hour', processing_started_at = now() - interval '6 minutes' WHERE id = '{doc['id']}'")
    errors_seen.count("stripe_unknown_price")
    tasks.watch_installation()
    tasks.watch_installation()
    (subject, body), = sent()
    assert "needs attention" in subject and "1 documents have waited" in body and "stripe_unknown_price" in body
    sql(f"UPDATE documents SET status = 'ready' WHERE id = '{doc['id']}'")
    tasks.watch_installation()
    assert "back to normal" in sent()[-1][0] and "documents waiting" in sent()[-1][1]


def test_missing_and_old_backups_are_noticed(monkeypatch, quiet):
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert "No backup" in watch.problems([])["backup"]
    redis_module.client.set(watch.BACKUP, int(time.time()) - 40 * 3600)
    assert "40 hours" in watch.problems([])["backup"]
    redis_module.client.set(watch.BACKUP, int(time.time()))
    assert "backup" not in watch.problems([])


def test_error_lines_are_counted_by_name_only(quiet):
    structlog.get_logger().error("something_broke", email="a@b.example")
    assert redis_module.client.hgetall(errors_seen.KEY) == {b"something_broke": b"1"}


def test_redis_outage_closes_the_door(anon, monkeypatch):
    def down(*_, **__):
        raise redis_module.redis.ConnectionError
    monkeypatch.setattr(redis_module.client, "pipeline", down)
    monkeypatch.setattr(redis_module.client, "get", down)
    assert anon.post("/auth/login", {"email": "a@b.example", "password": "x"}).status_code == 503
    assert anon.http.get("/readyz").status_code == 503


def test_body_limit(anon):
    r = anon.http.post("/api/v1/contact", content=b"x", headers={"content-length": str(MAX_BODY + 1)})
    assert r.status_code == 413


def test_unexpected_errors_reveal_nothing(owner, monkeypatch):
    from app.api import insights
    monkeypatch.setattr(insights.questions, "answer", lambda *_: 1 / 0)
    r = owner.post("/ask", {"question": "how many invoices"})
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error" and "division" not in r.text


def test_logs_drop_sensitive_values(owner, invoice, capsys):
    assert _scrub(None, "", {"email": "a@b.c", "token": "t", "status": 1}) == {"email": "[redacted]", "token": "[redacted]", "status": 1}
    data, d = invoice()
    owner.add(data, "Confidential name.pdf")
    logging.shutdown()
    out = capsys.readouterr()
    for secret in ("Confidential", d.vendor, d.number, "owner@acme.example", "correct-horse"):
        assert secret not in out.out + out.err


def test_key_rotation(monkeypatch):
    old = security.encrypt(b"data")
    s = get_settings()
    monkeypatch.setattr(s, "encryption_keys_retired", s.encryption_key)
    monkeypatch.setattr(s, "encryption_key", type(s.encryption_key)(Fernet.generate_key().decode()))
    assert security.decrypt(old) == b"data" and security.decrypt(security.encrypt(b"new")) == b"new"


def test_storage_refuses_path_traversal():
    with pytest.raises(ValueError):
        storage.put("../../outside", b"x")


def test_the_operator_is_told_about_contact_requests(anon, jobs, monkeypatch):
    monkeypatch.setattr(get_settings(), "contact_email", "owner@stratify.example")
    anon.post("/contact", {"name": "Ann", "email": "ann@x.example", "message": "We process 9,000 invoices a month."})
    to, subject, body = jobs.emails[-1]
    assert to == "owner@stratify.example" and "Ann" not in subject and "9,000" in body and "ann@x.example" in body


def test_contact_requests_cannot_be_read_back(anon, sql):
    body = {"name": "Ann", "email": "ann@x.example", "message": "We process 9,000 invoices a month."}
    assert anon.post("/contact", body).status_code == 202 and sql("SELECT count(*) FROM contact_requests")[0][0] == 1
    assert anon.get("/contact").status_code == 405
    assert [anon.post("/contact", body).status_code for _ in range(5)][-1] == 429


def test_changing_the_encryption_key(owner, invoice, sql, monkeypatch):
    """Old files open with the retired key; after `reencrypt` the old key is no longer needed."""
    from cryptography.fernet import Fernet, InvalidToken

    from app import admin
    from app.core import security, storage

    doc = owner.add(invoice()[0])
    owner.post("/webhooks", {"url": "https://example.com/hook"})
    key = sql("SELECT storage_key FROM documents")[0][0]
    old, new = get_settings(), Fernet.generate_key().decode()
    changed = old.model_copy(update={"encryption_key": SecretStr(new), "encryption_keys_retired": old.encryption_key})
    monkeypatch.setattr(security, "get_settings", lambda: changed)
    assert storage.get(key).startswith(b"%PDF")
    done, missing = admin.reencrypt()
    assert done >= 2 and missing == 0
    alone = changed.model_copy(update={"encryption_keys_retired": SecretStr("")})
    monkeypatch.setattr(security, "get_settings", lambda: alone)
    assert storage.get(key).startswith(b"%PDF") and owner.get(f"/documents/{doc['id']}/file").status_code == 200
    security.decrypt(sql("SELECT secret_encrypted FROM webhook_endpoints")[0][0].encode())
    monkeypatch.setattr(security, "get_settings", lambda: old)
    with pytest.raises(InvalidToken):
        storage.get(key)


def test_the_published_key_is_refused(monkeypatch):
    import hashlib

    from app.core import config

    key = get_settings().encryption_key.get_secret_value()
    monkeypatch.setattr(config, "LEAKED_KEYS", {hashlib.sha256(key.encode()).hexdigest()})
    with pytest.raises(ValueError, match="published in Git history"):
        config.Settings()


def test_database_errors_do_not_log_the_row(owner, invoice, capsys, monkeypatch):
    from app.models import Vendor
    from app.services import documents
    doc = owner.add(invoice(vendor="Zyxwv Supplies")[0])

    def broken(db, d):
        db.add_all([Vendor(org_id=d.org_id, name=d.vendor_name, normalized_name=d.vendor_name) for _ in range(2)])
        db.flush()
    monkeypatch.setattr(documents, "_vendor", broken)
    capsys.readouterr()
    assert owner.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True}).status_code == 500
    out = capsys.readouterr().out
    assert "UniqueViolation" in out and "Zyxwv" not in out


def test_the_text_recognition_library_does_not_report_to_its_maker():
    """In a process of its own, because the switch counts only before the library is loaded."""
    code = "import app.extraction.reader, os, sys; import onnxruntime; assert os.environ['ORT_DISABLE_TELEMETRY'] == '1'"
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    here = Path(__file__).parents[1]
    r = subprocess.run([sys.executable, "-c", code], env=env, cwd=here, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "ORT_DISABLE_TELEMETRY=1" in (here / "Dockerfile").read_text()
