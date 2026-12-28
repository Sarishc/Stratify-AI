"""consent names the AI provider, and a monthly allowance"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('organizations', sa.Column('ai_consent_to', sa.String(length=200), nullable=True))
    op.add_column('organizations', sa.Column('ai_spent_month', sa.Date(), nullable=True))
    op.add_column('organizations', sa.Column('ai_spent_usd', sa.Numeric(precision=12, scale=6), server_default=sa.text('0'), nullable=False))
    # Until now Anthropic was the only provider, and the only one named when an organization agreed.
    op.execute("UPDATE organizations SET ai_consent_to = 'Anthropic' WHERE ai_processing_enabled")


def downgrade() -> None:
    op.drop_column('organizations', 'ai_spent_usd')
    op.drop_column('organizations', 'ai_spent_month')
    op.drop_column('organizations', 'ai_consent_to')
