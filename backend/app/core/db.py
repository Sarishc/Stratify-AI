"""Database engine and tenant-scoped sessions.

Every transaction that touches customer data runs with `app.org_id` set, and PostgreSQL
row-level security filters on it. A query that forgets its WHERE clause returns nothing
from another organization, instead of leaking it.
"""
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

_s = get_settings()
engine = create_engine(
    _s.database_url, hide_parameters=True,  # an error message must not carry document text into the log
    pool_pre_ping=True, pool_size=_s.db_pool_size, max_overflow=5, pool_recycle=1800,
    connect_args={"options": "-c statement_timeout=30000 -c idle_in_transaction_session_timeout=60000"},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, _tx, connection) -> None:
    # Transaction-local, so a pooled connection never carries one tenant into the next request.
    org_id = session.info.get("org_id")
    if org_id is not None:
        connection.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(org_id)})


def set_tenant(session: Session, org_id: uuid.UUID) -> None:
    session.info["org_id"] = org_id
    if session.in_transaction():
        session.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(org_id)})


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@contextmanager
def tenant_session(org_id: uuid.UUID) -> Iterator[Session]:
    with SessionLocal() as session:
        set_tenant(session, org_id)
        yield session
