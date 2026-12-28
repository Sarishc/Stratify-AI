from alembic import context
from sqlalchemy import create_engine

from app import models  # noqa: F401  (registers every table)
from app.core.config import get_settings
from app.core.db import Base

settings = get_settings()
engine = create_engine(settings.migration_database_url or settings.database_url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
