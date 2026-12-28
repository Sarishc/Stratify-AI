"""an organization's own monthly AI limit, and consent that names the model

Consent now names each model as well as the company. Organizations that agreed before are asked again, because
the old text did not say which model reads their documents. Nothing is sent until then.
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('organizations', sa.Column('ai_monthly_limit_usd', sa.Numeric(precision=8, scale=2), nullable=True))


def downgrade() -> None:
    op.drop_column('organizations', 'ai_monthly_limit_usd')
