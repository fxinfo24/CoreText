"""monetization_captures ledger table

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "monetization_captures" in sa.inspect(bind).get_table_names():
        return  # created by boot create_all on existing deployments
    op.create_table(
        "monetization_captures",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("site_id", sa.String(), sa.ForeignKey("sites.id"), nullable=True),
        sa.Column("rec_type", sa.String()),
        sa.Column("target_article", sa.String()),
        sa.Column("monthly_gain", sa.Integer()),
        sa.Column("asset_delta", sa.Integer()),
        sa.Column("captured_by", sa.String()),
        sa.Column("captured_at", sa.String()),
    )
    op.create_index("ix_monetization_captures_id", "monetization_captures", ["id"])
    op.create_index("ix_monetization_captures_site_id", "monetization_captures", ["site_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if "monetization_captures" in sa.inspect(bind).get_table_names():
        op.drop_table("monetization_captures")
