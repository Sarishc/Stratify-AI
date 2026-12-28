"""Documents in a real S3-compatible service. Nothing is stood in for: upload, read, page pictures, key change, deletion.

    S3_TEST_ENDPOINT=http://127.0.0.1:59000 AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... pytest tests/live/test_object_storage.py

Works against any service. Tried with SeaweedFS in a container, with and without encryption by the service. It makes one bucket and removes it.
"""
import os
import uuid

import boto3
import pytest

from app import admin, verify_storage
from app.core import storage
from app.core.config import get_settings

ENDPOINT = os.environ.get("S3_TEST_ENDPOINT")
pytestmark = pytest.mark.skipif(not ENDPOINT, reason="needs an S3-compatible service")


@pytest.fixture
def bucket(monkeypatch):
    name, s = f"stratify-test-{uuid.uuid4().hex[:12]}", get_settings()
    for key, value in {"storage_backend": "s3", "s3_bucket": name, "s3_region": os.environ.get("S3_TEST_REGION", "us-east-1"), "s3_endpoint_url": ENDPOINT}.items():
        monkeypatch.setattr(s, key, value)
    monkeypatch.setattr(storage, "_backend", None)
    s3 = boto3.resource("s3", endpoint_url=ENDPOINT, region_name=s.s3_region)
    b = s3.create_bucket(Bucket=name)
    yield b
    b.objects.all().delete()
    b.delete()


def test_documents_live_in_the_bucket(bucket, owner, invoice, signup, anon):
    data, truth = invoice(3)
    doc = owner.add(data)
    assert doc["status"] in ("ready", "needs_review")
    objects = list(bucket.objects.all())
    assert len(objects) == 2                                                               # the file and the picture of its page
    assert not any(b"%PDF" in o.get()["Body"].read() or b"PNG" in o.get()["Body"].read()[:8] for o in objects)  # encrypted by us before they left
    assert owner.get(f"/documents/{doc['id']}/file").content == data
    assert owner.get(f"/documents/{doc['id']}/pages/1").status_code == 200
    assert signup("eve@rival.example", "Rival Ltd").get(f"/documents/{doc['id']}/file").status_code == 404
    assert anon.get(f"/documents/{doc['id']}/file").status_code == 401
    assert verify_storage.main() == 0 and admin.reencrypt()[1] == 0 and verify_storage.main() == 0
    assert owner.call("DELETE", f"/documents/{doc['id']}").status_code == 204
    assert list(bucket.objects.all()) == []


def test_a_missing_file_is_a_clear_answer(bucket, owner, invoice):
    doc = owner.add(invoice(4)[0])
    bucket.objects.all().delete()
    assert owner.get(f"/documents/{doc['id']}/file").status_code == 404
    assert verify_storage.main() == 1


def test_outage_of_the_store(bucket, owner, invoice, monkeypatch):
    monkeypatch.setattr(storage, "_backend", None)
    monkeypatch.setattr(get_settings(), "s3_endpoint_url", "http://127.0.0.1:9")
    r = owner.upload(("invoice.pdf", invoice(5)[0]))
    assert r.status_code >= 500 or r.json()[0]["outcome"] != "accepted"
    assert owner.get("/documents").json()["total"] == 0                                    # no record without its file
