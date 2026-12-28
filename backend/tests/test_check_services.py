"""The commands an owner uses to try a new service. The services are stood in for: nothing here shows that a real one works."""
import smtplib

import httpx
import pytest
from botocore.exceptions import ClientError
from pydantic import SecretStr

from app import check_services as check
from app.core import storage
from app.core.config import get_settings


def test_storage_is_tried_and_left_clean():
    root = storage.backend().root
    before = sorted(p for p in root.rglob("*") if p.is_file())
    assert "Stored encrypted" in check.check_storage()
    assert sorted(p for p in root.rglob("*") if p.is_file()) == before


@pytest.mark.parametrize(("code", "hint"), [("NoSuchBucket", "S3_BUCKET"), ("AccessDenied", "listing"), ("Strange", "S3_REGION")])
def test_storage_problems_are_explained(monkeypatch, code, hint):
    def refuse(*_):
        raise ClientError({"Error": {"Code": code}}, "PutObject")
    monkeypatch.setattr(storage, "put", refuse)
    with pytest.raises(check.Wrong, match=hint):
        check.check_storage()


@pytest.mark.parametrize(("error", "hint"), [(smtplib.SMTPAuthenticationError(535, b"no"), "SMTP_PASSWORD"), (TimeoutError(), "2587"),
                                             (smtplib.SMTPRecipientsRefused({}), "verified")])
def test_email_problems_are_explained(monkeypatch, error, hint):
    monkeypatch.setattr(get_settings(), "email_backend", "smtp")

    def fail(*_):
        raise error
    monkeypatch.setattr(check.email, "deliver", fail)
    with pytest.raises(check.Wrong, match=hint):
        check.check_email("someone@example.com")


def test_the_ai_check_only_asks_whether_the_model_exists(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "anthropic_api_key", SecretStr("placeholder"))
    asked = []

    class Client:
        def __init__(self, **_):
            self.models = self

        def retrieve(self, model):
            asked.append(model)
            return type("Model", (), {"id": model})
    monkeypatch.setattr(check.anthropic, "Anthropic", Client)
    assert "nothing was charged" in check.check_ai() and asked == [s.ai_model]


def test_the_domain_check(monkeypatch):
    s = get_settings()
    with pytest.raises(check.Wrong, match="https"):
        check.check_domain()
    monkeypatch.setattr(s, "app_url", "https://app.example.com")
    monkeypatch.setattr(check.httpx, "get", lambda url, **_: httpx.Response(200, headers={"strict-transport-security": "max-age=1"}))
    assert "valid certificate" in check.check_domain()
    monkeypatch.setattr(check.httpx, "get", lambda url, **_: httpx.Response(503))
    with pytest.raises(check.Wrong, match="503"):
        check.check_domain()
