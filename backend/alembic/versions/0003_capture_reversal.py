"""monetization_captures reversal columns

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _cols(bind):
    return {c["name"] for c in sa.inspect(bind).get_columns("monetization_captures")}


def upgrade() -> None:
    bind = op.get_bind()
    existing = _cols(bind)
    for col in ("reversed_at", "reversed_by"):
        if col not in existing:  # boot self-heal may have added it already
            op.add_column("monetization_captures", sa.Column(col, sa.String(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    existing = _cols(bind)
    with op.batch_alter_table("monetization_captures") as batch:
        for col in ("reversed_by", "reversed_at"):
            if col in existing:
                batch.drop_column(col)
