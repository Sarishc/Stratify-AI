import hashlib
import hmac
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.core.config import get_settings
from app.services import webhooks


@pytest.fixture
def server(monkeypatch):
    """A real HTTP server on this machine, reachable only because the test allows private addresses."""
    monkeypatch.setattr(get_settings(), "webhook_allow_private", True)
    seen, status = [], {"code": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(status["code"])
            self.send_header("Location", "http://127.0.0.1:1/")
            self.end_headers()

        def log_message(self, *_):
            pass
    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}/hook", seen, status
    http.shutdown()


def run(jobs, org):
    pending = [a for n, a in jobs.jobs if n == "deliver_webhook"]
    jobs.jobs.clear()
    for _, i in pending:
        webhooks.deliver(org, i)


def test_signed_delivery(owner, invoice, jobs, server):
    url, seen, _ = server
    hook = owner.post("/webhooks", {"url": url}).json()
    doc = owner.add(invoice()[0])
    owner.post(f"/documents/{doc['id']}/approve", {"version": 1})
    run(jobs, owner.org)
    assert [json.loads(b)["event"] for _, b in seen] == ["document.processed", "document.approved"]
    headers, body = seen[1]
    t, v1 = (p.split("=")[1] for p in headers["Stratify-Signature"].split(","))
    assert v1 == hmac.new(hook["secret"].encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    assert json.loads(body)["data"] == {"id": doc["id"], "status": "approved"}  # ids only: details need an API key
    assert {d["status"] for d in owner.get(f"/webhooks/{hook['id']}/deliveries").json()} == {"delivered"}
    assert "secret" not in owner.get("/webhooks").text


def test_retries_then_gives_up(owner, jobs, server, sql):
    url, seen, status = server
    status["code"] = 302  # a redirect is a failure: following it would bypass the address check
    hook = owner.post("/webhooks", {"url": url}).json()
    owner.post(f"/webhooks/{hook['id']}/test")
    run(jobs, owner.org)
    assert webhooks.due(owner.org) == []
    for _ in range(5):
        sql("UPDATE webhook_deliveries SET next_attempt_at = now() - interval '1 second'")
        for i in webhooks.due(owner.org):
            webhooks.deliver(owner.org, i)
    d = owner.get(f"/webhooks/{hook['id']}/deliveries").json()[0]
    assert (d["status"], d["attempts"], d["response_code"]) == ("failed", 6, 302) and len(seen) == 6


@pytest.mark.parametrize("url", [
    "http://example.com/", "https://127.0.0.1/", "https://localhost/", "https://169.254.169.254/latest/meta-data", "https://10.0.0.5/", "https://[::1]/",
    "https://[::ffff:10.0.0.1]/", "https://0.0.0.0/", "https://2130706433/", "https://user:pw@example.com/", "ftp://example.com/", "https://no-such-host.invalid/"])
def test_private_destinations_are_refused(owner, url):
    assert owner.post("/webhooks", {"url": url}).status_code == 422


def test_dns_rebinding(monkeypatch):
    """A name that was public when saved and is private when used must not be contacted."""
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.1", 443))])
    with pytest.raises(webhooks.Blocked):
        webhooks._post("https://rebind.example/", "s", b"{}")
