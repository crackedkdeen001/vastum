"""Phase 1 core tables: facility, app_user, department, item, supplier + sync_seq.

BE-DM-01..05, BE-DM-12.

Revision ID: 0001_core
Revises: 0000_initial
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0001_core"
down_revision = "0000_initial"
branch_labels = None
depends_on = None

SYNC_TABLES = ("department", "item", "supplier")


def _base_cols():
    return [
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    ]


def _facility_fk():
    return sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                     nullable=False, index=True)


def _sync_cols():
    return [
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("sync_seq", sa.BigInteger),
    ]


def upgrade() -> None:
    # BE-DM-12: one global, monotonically increasing cursor for pull sync.
    op.execute("CREATE SEQUENCE sync_seq AS bigint")
    op.execute("""
        CREATE FUNCTION touch_row() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN NEW.updated_at := now(); END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE FUNCTION assign_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            IF TG_OP = 'UPDATE' THEN NEW.updated_at := now(); END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)

    op.create_table(
        "facility", *_base_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("state", sa.String(100)),
        sa.Column("lga", sa.String(100)),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Africa/Lagos"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="NGN"),
        sa.Column("system_code", sa.String(32)),
    )

    op.create_table(
        "app_user", *_base_cols(), _facility_fk(),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.CheckConstraint("role IN ('admin','logger','viewer')", name="ck_user_role"),
    )
    op.execute("CREATE UNIQUE INDEX uq_app_user_email ON app_user (lower(email))")

    op.create_table(
        "department", *_base_cols(), _facility_fk(), *_sync_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
    )

    op.create_table(
        "item", *_base_cols(), _facility_fk(), *_sync_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("base_unit", sa.String(32), nullable=False),
        sa.Column("pack_size", sa.Integer),
        sa.Column("reorder_level", sa.Integer),
        sa.Column("lead_time_days", sa.Integer, nullable=False, server_default="7"),
        sa.Column("shelf_life_days", sa.Integer),
        sa.Column("waste_weight_grams", sa.Float),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.CheckConstraint(
            "category IN ('drug','consumable','reagent','equipment','other')",
            name="ck_item_category"),
        sa.CheckConstraint("pack_size IS NULL OR pack_size > 0", name="ck_item_pack_size"),
        sa.CheckConstraint("reorder_level IS NULL OR reorder_level >= 0",
                           name="ck_item_reorder_level"),
        sa.CheckConstraint("lead_time_days >= 0", name="ck_item_lead_time"),
    )

    op.create_table(
        "supplier", *_base_cols(), _facility_fk(), *_sync_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(32)),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
    )

    for table in SYNC_TABLES:
        # Names are matched case-insensitively within a facility (BE-IMP-03).
        op.execute(f"CREATE UNIQUE INDEX uq_{table}_name ON {table} (facility_id, lower(name))")
        op.execute(f"CREATE INDEX ix_{table}_sync_seq ON {table} (sync_seq)")
        op.execute(f"""CREATE TRIGGER trg_{table}_sync BEFORE INSERT OR UPDATE ON {table}
                       FOR EACH ROW EXECUTE FUNCTION assign_sync_seq()""")
    for table in ("facility", "app_user"):
        op.execute(f"""CREATE TRIGGER trg_{table}_touch BEFORE UPDATE ON {table}
                       FOR EACH ROW EXECUTE FUNCTION touch_row()""")


def downgrade() -> None:
    for table in ("supplier", "item", "department", "app_user", "facility"):
        op.drop_table(table)
    op.execute("DROP FUNCTION assign_sync_seq()")
    op.execute("DROP FUNCTION touch_row()")
    op.execute("DROP SEQUENCE sync_seq")
