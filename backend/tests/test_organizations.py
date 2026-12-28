import io
import json
import zipfile
from decimal import Decimal

from tests.conftest import PASSWORD, Api


def test_roles(owner, join, invoice):
    viewer, reviewer, admin = join("viewer"), join("reviewer"), join("admin")
    doc = owner.add(invoice()[0])
    v = {"version": doc["version"]}
    pdf = ("x.pdf", invoice(2)[0])
    assert viewer.get(f"/documents/{doc['id']}").status_code == 200
    assert viewer.upload(pdf).status_code == 403
    assert viewer.post(f"/documents/{doc['id']}/approve", v).status_code == 403
    assert viewer.call("PATCH", f"/documents/{doc['id']}", json=v).status_code == 403
    assert reviewer.call("DELETE", f"/documents/{doc['id']}").status_code == 403
    assert reviewer.get("/audit-events").status_code == 403
    assert reviewer.post("/api-keys", {"name": "k"}).status_code == 403
    assert reviewer.post("/invitations", {"email": "x@y.example", "role": "viewer"}).status_code == 403
    assert admin.post("/billing/checkout", {"plan": "starter", "interval": "monthly"}).status_code == 403
    assert admin.post("/organization/delete", {"name": "Acme Books", "password": PASSWORD}).status_code == 403
    assert reviewer.post(f"/documents/{doc['id']}/approve", v).status_code == 200


def test_admin_cannot_escalate(owner, join):
    admin = join("admin")
    me, boss = (next(m["user_id"] for m in owner.get("/members").json() if m["role"] == r) for r in ("admin", "owner"))
    assert admin.call("PATCH", f"/members/{me}", json={"role": "owner"}).status_code == 403
    assert admin.call("PATCH", f"/members/{boss}", json={"role": "viewer"}).status_code == 403
    assert admin.call("DELETE", f"/members/{boss}").status_code == 403
    assert admin.post("/invitations", {"email": "pal@x.example", "role": "owner"}).status_code == 403


def test_last_owner_is_protected(owner, join):
    join("admin")
    ids = {m["role"]: m["user_id"] for m in owner.get("/members").json()}
    assert owner.call("PATCH", f"/members/{ids['owner']}", json={"role": "admin"}).status_code == 409
    assert owner.call("DELETE", f"/members/{ids['owner']}").status_code == 409
    assert owner.call("PATCH", f"/members/{ids['admin']}", json={"role": "owner"}).status_code == 204
    assert owner.call("DELETE", f"/members/{ids['owner']}").status_code == 204
    assert owner.get("/organization").status_code == 403


def test_invitation_belongs_to_one_address(owner, signup, jobs):
    owner.post("/invitations", {"email": "invited@x.example", "role": "reviewer"})
    token = jobs.token("invited@x.example")
    other = signup("other@x.example", None)
    assert other.post("/invitations/accept", {"token": token}).status_code == 403
    r = Api().post("/auth/register", {"email": "thief@x.example", "password": PASSWORD, "full_name": "T", "invite_token": token})
    assert r.status_code == 400
    assert Api().post("/invitations/preview", {"token": token}).json()["organization"] == "Acme Books"
    invited = signup("invited@x.example", None)
    assert invited.post("/invitations/accept", {"token": token}).status_code == 200
    assert invited.post("/invitations/accept", {"token": token}).status_code == 400


def test_revoked_invitation_and_removed_member_lose_access(owner, join, jobs):
    row = owner.post("/invitations", {"email": "late@x.example", "role": "viewer"}).json()
    token = jobs.token("late@x.example")
    assert owner.call("DELETE", f"/invitations/{row['id']}").status_code == 204
    assert Api().post("/invitations/preview", {"token": token}).status_code == 400
    viewer = join("viewer")
    uid = next(m["user_id"] for m in owner.get("/members").json() if m["role"] == "viewer")
    assert viewer.get("/documents").status_code == 200
    owner.call("DELETE", f"/members/{uid}")
    assert viewer.get("/documents").status_code == 403


def test_seat_limit(owner, sql):
    sql("UPDATE organizations SET trial_ends_at = now() - interval '1 day'")  # Free: 2 seats
    assert owner.post("/invitations", {"email": "a@x.example", "role": "viewer"}).status_code == 201
    r = owner.post("/invitations", {"email": "b@x.example", "role": "viewer"})
    assert r.status_code == 402 and r.json()["error"]["code"] == "seat_limit"


def test_trial_is_once_per_person(owner):
    assert owner.get("/organization").json()["plan"]["id"] == "trial"
    assert owner.post("/organization/delete", {"name": "Acme Books", "password": PASSWORD}).status_code == 204
    owner.org = None
    owner.org = owner.post("/organizations", {"name": "Again"}).json()["organizations"][0]["id"]
    assert owner.get("/organization").json()["plan"]["id"] == "free"


def test_ai_cannot_be_enabled_when_not_configured(owner):
    r = owner.call("PATCH", "/organization", json={"ai_processing_enabled": True})
    assert r.status_code == 409 and owner.get("/organization").json()["ai_processing_enabled"] is False


def test_settings_reject_null(owner):
    assert owner.call("PATCH", "/organization", json={"name": None}).status_code == 422
    assert owner.call("PATCH", "/organization", json={"retention_days": 30}).json()["retention_days"] == 30
    assert owner.call("PATCH", "/organization", json={"retention_days": None}).json()["retention_days"] is None


def test_owner_can_download_everything(owner, invoice):
    data, d = invoice()
    doc = owner.add(data)
    owner.post(f"/documents/{doc['id']}/comments", {"body": "Checked by phone"})
    r = owner.get("/organization/export")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    names = z.namelist()
    assert z.read(next(n for n in names if "/original-" in n)) == data
    record = json.loads(z.read(f"documents/{doc['id']}/record.json"))
    assert record["invoice_number"] == d.number and Decimal(record["total"]) == d.total and record["comments"][0]["body"] == "Checked by phone"
    assert len(record["line_items"]) == len(d.items) and record["values"]
    everything = b"".join(z.read(n) for n in names if n.endswith(".json")).decode()
    assert owner.email in everything and "organization.exported" in everything
    assert "password" not in everything and "storage_key" not in everything


def test_only_owners_download_everything_and_only_their_own(owner, join, invoice, signup):
    owner.add(invoice()[0])
    assert join("admin").get("/organization/export").status_code == 403
    other = signup("other@y.example", "Other Ltd")
    z = zipfile.ZipFile(io.BytesIO(other.get("/organization/export").content))
    assert not [n for n in z.namelist() if n.startswith("documents/")]
    assert other.http.get("/api/v1/organization/export", headers={"X-Org-Id": owner.org}).status_code == 403
