"""Tests run against real PostgreSQL (as the restricted role) and real Redis. Only the queue, email and Stripe are stood in for."""
import os
import random
import tempfile
import uuid
from dataclasses import dataclass, field

# Each parallel worker (pytest -n) gets its own database and Redis database.
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "")
SUFFIX, REDIS_DB = (f"_{WORKER}_test", 1 + int(WORKER[2:]) % 14) if WORKER else ("_test", 15)


def _url(variable: str, default: str) -> str:
    return os.environ.get(variable, default).removesuffix("_test") + SUFFIX


OWNER_URL = _url("TEST_MIGRATION_DATABASE_URL", "postgresql+psycopg://stratify:stratify123@127.0.0.1:55432/stratify_test")
# Row-level security hides rows even from the table owner, so tests check stored data as a superuser.
ADMIN_URL = _url("TEST_ADMIN_DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:55432/stratify_test")
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": _url("TEST_DATABASE_URL", "postgresql+psycopg://stratify_app:app_dev@127.0.0.1:55432/stratify_test"),
    "MIGRATION_DATABASE_URL": OWNER_URL,
    "REDIS_URL": os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379") + f"/{REDIS_DB}",
    "ENCRYPTION_KEY": "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",  # fixed test value, used nowhere else
    "STORAGE_DIR": tempfile.mkdtemp(prefix="stratify-test-"),
    "APP_URL": "http://localhost:3000",
    "STRIPE_SECRET_KEY": "sk_test_placeholder", "STRIPE_WEBHOOK_SECRET": "whsec_test_placeholder",
    "STRIPE_PRICE_STARTER_MONTHLY": "price_starter_m", "STRIPE_PRICE_GROWTH_MONTHLY": "price_growth_m",
    "STRIPE_PRICE_BUSINESS_MONTHLY": "price_business_m",
})

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.core.redis import client as redis_client
from app.main import app
from app.models import Base
from app.services import documents
from app.workers import queue
from evals.corpus import classic, make

ORIGIN = {"X-Requested-With": "stratify"}
PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def admin_engine():
    engine = create_engine(ADMIN_URL)
    name, owner = engine.url.database, make_url(OWNER_URL).username
    with create_engine(engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT").connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}):
            c.execute(text(f'CREATE DATABASE "{name}" OWNER "{owner}"'))
    command.upgrade(Config("alembic.ini"), "head")
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean(admin_engine):
    with admin_engine.begin() as c:
        c.execute(text("TRUNCATE " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " CASCADE"))
    redis_client.flushdb()
    s = get_settings()
    s.ai_enabled, s.ai_providers, s.ai_monthly_limit_usd = False, ["anthropic"], 20


@dataclass
class Queue:
    emails: list = field(default_factory=list)
    jobs: list = field(default_factory=list)
    inline: bool = True   # run document jobs at once, with the real pipeline

    def __call__(self, name, args=(), **_):
        if name == "send_email":
            self.emails.append(args)
        elif name == "process_document" and self.inline:
            documents.process(*map(uuid.UUID, args))
        else:
            self.jobs.append((name, args))

    def token(self, to: str) -> str:
        return next(body.split("#token=")[1].split()[0] for addr, _, body in reversed(self.emails) if addr == to and "#token=" in body)


@pytest.fixture(autouse=True)
def jobs(monkeypatch):
    q = Queue()
    monkeypatch.setattr(queue.celery, "send_task", q)
    return q


class Api:
    """A signed-in browser."""

    def __init__(self, email: str = ""):
        self.http = TestClient(app, raise_server_exceptions=False, headers=ORIGIN)
        self.email, self.org = email, None

    def call(self, method: str, path: str, **kw):
        headers = kw.pop("headers", {})
        if self.org:
            headers.setdefault("X-Org-Id", self.org)
        return self.http.request(method, "/api/v1" + path, headers=headers, **kw)

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, json=None, **kw):
        return self.call("POST", path, json=json, **kw)

    def upload(self, *files):
        return self.call("POST", "/documents", files=[("files", f) for f in files])

    def add(self, data: bytes, name="invoice.pdf") -> dict:
        r = self.upload((name, data)).json()[0]
        assert r["outcome"] == "accepted", r
        return self.get(f"/documents/{r['document_id']}").json()


@pytest.fixture
def anon():
    return Api()


@pytest.fixture
def signup(jobs):
    def run(email: str, org: str | None = "Acme Books") -> Api:
        api = Api(email)
        assert api.post("/auth/register", {"email": email, "password": PASSWORD, "full_name": email.split("@")[0].title()}).status_code == 202
        assert api.post("/auth/verify-email", {"token": jobs.token(email), "password": PASSWORD}).status_code == 200
        if org:
            api.org = api.post("/organizations", {"name": org}).json()["organizations"][0]["id"]
        return api
    return run


@pytest.fixture
def owner(signup):
    return signup("owner@acme.example")


@pytest.fixture
def join(owner, jobs):
    """Add a member with a role to the owner's organization."""
    def run(role: str, email: str | None = None) -> Api:
        email = email or f"{role}@acme.example"
        assert owner.post("/invitations", {"email": email, "role": role}).status_code == 201
        api = Api(email)
        r = api.post("/auth/register", {"email": email, "password": PASSWORD, "full_name": role.title(), "invite_token": jobs.token(email)})
        assert r.status_code == 202, r.text
        api.org = owner.org
        return api
    return run


@pytest.fixture
def invoice():
    """A digital invoice with known values: (pdf, Doc)."""
    def run(seed: int = 1, **changes):
        d = make(random.Random(seed), "invoice", "USD", lines=3, plain=True)
        for k, v in changes.items():
            setattr(d, k, v)
        return classic(d), d
    return run


@pytest.fixture
def sql(admin_engine):
    def run(query: str, **params):
        with admin_engine.begin() as c:
            r = c.execute(text(query), params)
            return r.all() if r.returns_rows else None
    return run


