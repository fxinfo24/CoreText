"""baseline: stamp current schema (create_all) + tenancy/encryption columns

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Baseline: create every table from current models (idempotent), so a fresh
    # DB reaches HEAD without legacy seed helpers. Existing DBs already have
    # these tables; create_all is a no-op for them.
    from app import models as _models
    from app.database import engine as _engine
    _models.Base.metadata.create_all(bind=_engine)
    # Tenancy column (also added by init_db._migrate_site_owner on boot).
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("sites")} if "sites" in insp.get_table_names() else set()
    if "owner_id" not in cols and "sites" in insp.get_table_names():
        op.add_column("sites", sa.Column("owner_id", sa.String(), nullable=True))
        try:
            op.create_index("ix_sites_owner_id", "sites", ["owner_id"])
        except Exception:
            pass


def downgrade() -> None:
    # Baseline downgrade is best-effort (fresh DBs use upgrade; prod is stamped
    # forward). Drop index before column; batch mode for SQLite FK tables.
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "sites" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("sites")}
    if "owner_id" not in cols:
        return
    try:
        op.drop_index("ix_sites_owner_id", table_name="sites")
    except Exception:
        pass
    try:
        with op.batch_alter_table("sites") as batch_op:
            batch_op.drop_column("owner_id")
    except Exception:
        # SQLite batch recreate can conflict with reflected indexes; leave column.
        pass
