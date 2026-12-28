"""time spent reviewing a document, and what an hour of work costs the organization"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('documents', sa.Column('review_seconds', sa.Integer(), nullable=True))
    op.add_column('organizations', sa.Column('labour_usd_per_hour', sa.Numeric(precision=7, scale=2), nullable=True))


def downgrade() -> None:
    op.drop_column('organizations', 'labour_usd_per_hour')
    op.drop_column('documents', 'review_seconds')
