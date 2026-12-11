"""decay scanner: real-signal columns on decay_items + decay_scans table

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# column name -> (type, server default). Pre-existing rows are the seeded demo rows.
NEW_COLS = {
    "url": (sa.String(), None),
    "source": (sa.String(), "sample"),
    "status": (sa.String(), "open"),
    "score": (sa.Integer(), None),
    "signals": (sa.Text(), None),
    "checked_at": (sa.String(), None),
    "handled_at": (sa.String(), None),
    "handled_by": (sa.String(), None),
    "handled_note": (sa.Text(), None),
}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = {c["name"] for c in insp.get_columns("decay_items")}
    for name, (typ, default) in NEW_COLS.items():
        if name not in existing:  # boot self-heal may have added it already
            op.add_column("decay_items", sa.Column(name, typ, nullable=True,
                                                   server_default=default))
    if "decay_scans" not in insp.get_table_names():
        op.create_table(
            "decay_scans",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("site_id", sa.String(), sa.ForeignKey("sites.id"), nullable=True),
            sa.Column("started_at", sa.String()),
            sa.Column("finished_at", sa.String()),
            sa.Column("discovery", sa.String()),
            sa.Column("pages_discovered", sa.Integer()),
            sa.Column("pages_scanned", sa.Integer()),
            sa.Column("skipped_budget", sa.Integer()),
            sa.Column("skipped_robots", sa.Integer()),
            sa.Column("links_checked", sa.Integer()),
            sa.Column("opened", sa.Integer()),
            sa.Column("resolved", sa.Integer()),
            sa.Column("warnings", sa.Text()),
            sa.Column("created_by", sa.String()),
        )
        op.create_index("ix_decay_scans_id", "decay_scans", ["id"])
        op.create_index("ix_decay_scans_site_id", "decay_scans", ["site_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "decay_scans" in insp.get_table_names():
        op.drop_table("decay_scans")
    existing = {c["name"] for c in insp.get_columns("decay_items")}
    with op.batch_alter_table("decay_items") as batch:
        for name in reversed(list(NEW_COLS)):
            if name in existing:
                batch.drop_column(name)
