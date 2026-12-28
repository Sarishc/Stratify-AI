"""One organization must never see or change another's data, through the API or in the database."""
import re

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionLocal, tenant_session
from app.main import app
from app.models import TENANT_TABLES, AccountingConnection, Document, Vendor

# Routes that take no organization data: accounts, public pages, and the signed Stripe endpoint.
PUBLIC = re.compile(r"/api/v1/(auth/|organizations$|invitations/(preview|accept)$|plans$|status$|contact$|billing/webhook$)|/(healthz|readyz|metrics)$")

WATCHED = ("documents", "webhook_endpoints", "api_keys", "invitations", "memberships", "accounting_connections", "accounting_syncs")


@pytest.fixture
def two(owner, signup, invoice):
    other = signup("eve@rival.example", "Rival Ltd")
    doc = owner.add(invoice()[0])
    owner.post(f"/documents/{doc['id']}/approve", {"version": doc["version"], "acknowledge_issues": True})
    key = owner.post("/api-keys", {"name": "k", "can_write": True}).json()
    hook = owner.post("/webhooks", {"url": "https://example.com/hook"}).json()
    field = owner.post("/custom-fields", {"label": "Job code", "aliases": ["Job"]}).json()
    with tenant_session(owner.org) as db:
        db.add(AccountingConnection(org_id=owner.org, provider="quickbooks", status="active", external_id="1", settings={"account_id": "7"}))
        db.commit()
    invite = owner.post("/invitations", {"email": "z@acme.example", "role": "viewer"}).json()
    member = owner.get("/members").json()[0]["user_id"]
    return owner, other, dict(document_id=doc["id"], key_id=key["id"], endpoint_id=hook["id"], field_id=field["id"],
                              invitation_id=invite["id"], user_id=member, page="1", provider="quickbooks"), key["key"]


def routes():
    for path, methods in app.openapi()["paths"].items():
        if not PUBLIC.search(path):
            for method in methods:
                yield method.upper(), path


def test_every_object_route_hides_other_tenants(two, sql):
    """Walks the live route table, so a route added later is covered without editing this test."""
    _, eve, ids, _ = two
    before = [sql(f"SELECT count(*), max(xmin::text) FROM {t}")[0] for t in WATCHED]
    bodies = {"provider": "quickbooks", "seconds": 1, "version": 1, "reason": "x", "body": "x", "role": "viewer", "user_id": None, "acknowledge_issues": True}
    tested = 0
    for method, path in routes():
        if "{" not in path:
            continue
        r = eve.call(method, path.removeprefix("/api/v1").format(**ids), json=bodies if method != "GET" else None)
        assert r.status_code == 404, (method, path, r.status_code, r.text[:200])
        tested += 1
    assert tested >= 20 and before[0][0] == 1
    assert before == [sql(f"SELECT count(*), max(xmin::text) FROM {t}")[0] for t in WATCHED]


def test_every_route_refuses_strangers(two, anon):
    acme, eve, ids, _ = two
    eve.org = acme.org  # signed in, but not a member
    for method, path in routes():
        path = path.removeprefix("/api/v1").format(**ids)
        assert anon.call(method, path, headers={"X-Org-Id": acme.org}).status_code == 401, (method, path)
        assert eve.call(method, path).status_code == 403, (method, path)


def test_lists_and_reports_are_scoped(two):
    _, eve, _, _ = two
    assert eve.get("/documents").json() == {"items": [], "total": 0}
    assert eve.get("/metrics").json()["received"] == 0
    for path in ("/vendors", "/api-keys", "/webhooks", "/custom-fields", "/invitations"):
        assert eve.get(path).json() == [], path
    assert eve.post("/ask", {"question": "how many invoices are approved"}).json()["rows"] == [["0"]]
    assert eve.get("/documents/export?format=json").json() == []
    assert all(e["actor_label"] != "Owner" for e in eve.get("/audit-events").json()["items"])


def test_api_key_is_bound_to_its_organization(two, anon):
    acme, eve, ids, key = two
    auth = {"Authorization": f"Bearer {key}"}
    assert anon.get("/documents", headers=auth).json()["total"] == 1
    assert anon.get("/documents", headers=auth | {"X-Org-Id": eve.org}).json()["total"] == 1  # the header is ignored
    for method, path, body in (("POST", f"/documents/{ids['document_id']}/reopen", {"version": 2}), ("GET", "/api-keys", None),
                               ("DELETE", f"/documents/{ids['document_id']}", None), ("PATCH", "/organization", {"name": "x"})):
        assert anon.call(method, path, headers=auth, json=body).status_code == 403, path
    acme.call("DELETE", f"/api-keys/{ids['key_id']}")
    assert anon.get("/documents", headers=auth).status_code == 401


# --- the database itself, with every application check removed -----------------------------------

def test_rows_are_invisible_without_or_with_the_wrong_tenant(two):
    acme, eve, _, _ = two
    with SessionLocal() as db:  # a query that forgot its tenant
        for table in TENANT_TABLES:
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0, table
    with tenant_session(eve.org) as db:
        assert db.scalars(select(Document)).all() == []
    with tenant_session(acme.org) as db:
        assert len(db.scalars(select(Document)).all()) == 1


def test_writes_into_another_tenant_are_refused(two):
    acme, eve, ids, _ = two
    with tenant_session(eve.org) as db:
        db.add(Vendor(org_id=acme.org, name="Planted", normalized_name="planted"))
        with pytest.raises(DBAPIError, match="row-level security"):
            db.commit()
    with tenant_session(eve.org) as db:
        assert db.execute(text("UPDATE documents SET status = 'rejected' WHERE id = :i"), {"i": ids["document_id"]}).rowcount == 0
        assert db.execute(text("DELETE FROM documents")).rowcount == 0


def test_every_table_with_an_organization_is_protected(sql):
    with_org = {r[0] for r in sql("SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = 'org_id'")}
    forced = {r[0] for r in sql("SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity")}
    # Looked up before the organization is known, so the application filters these three.
    assert with_org - forced == {"memberships", "invitations", "api_keys"}


def test_tenant_does_not_leak_between_pooled_transactions(two):
    acme, _, _, _ = two
    for _ in range(12):
        with tenant_session(acme.org) as db:
            assert db.scalar(text("SELECT count(*) FROM documents")) == 1
        with SessionLocal() as db:
            assert db.scalar(text("SELECT count(*) FROM documents")) == 0


def test_audit_trail_cannot_be_rewritten(two):
    acme, _, _, _ = two
    for statement in ("UPDATE audit_events SET action = 'x'", "DELETE FROM audit_events"):
        with tenant_session(acme.org) as db, pytest.raises(DBAPIError, match="permission denied"):
            db.execute(text(statement))
