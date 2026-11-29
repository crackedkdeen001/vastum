"""Phase 3 sync: transaction ids for the pull cursor, clock_skew, alert table.

BE-SYNC-02 (cursor), BE-SYNC-06 (clock_skew), BE-RULE-07 / BE-DM-11 (alerts).

Revision ID: 0004_sync
Revises: 0003_invites
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0004_sync"
down_revision = "0003_invites"
branch_labels = None
depends_on = None

SYNCED = ("department", "item", "supplier", "batch", "stock_event")


def upgrade() -> None:
    # BE-SYNC-02: each synced row records the transaction that last wrote it, so a pull
    # can find rows whose transaction was still in flight at the previous pull.
    for table in SYNCED:
        op.execute(f"ALTER TABLE {table} ADD COLUMN sync_xid xid8 NOT NULL DEFAULT '0'")
        op.execute(f"CREATE INDEX ix_{table}_sync_xid ON {table} (sync_xid)")
    op.execute("""
        CREATE OR REPLACE FUNCTION assign_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            NEW.sync_xid := pg_current_xact_id();
            IF TG_OP = 'UPDATE' THEN NEW.updated_at := now(); END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION assign_event_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            NEW.sync_xid := pg_current_xact_id();
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    for table in SYNCED:
        op.execute(f"CREATE INDEX ix_{table}_facility_seq ON {table} (facility_id, sync_seq)")

    # BE-SYNC-06. A column default fills existing rows without an UPDATE, which the
    # immutability trigger on stock_event would refuse.
    op.add_column("stock_event", sa.Column("clock_skew", sa.Boolean, nullable=False,
                                           server_default=sa.false()))

    # BE-DM-11. connection_id gets its foreign key in Phase 8 with db_connection.
    op.create_table(
        "alert",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                  nullable=False),
        sa.Column("type", sa.String(24), nullable=False),
        sa.Column("item_id", UUID(as_uuid=True), sa.ForeignKey("item.id")),
        sa.Column("connection_id", UUID(as_uuid=True)),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.CheckConstraint(
            "type IN ('LOW_STOCK','NEAR_EXPIRY','WASTE_SPIKE','CONNECTION_FAILING',"
            "'STOCK_CONFLICT')", name="ck_alert_type"),
    )
    op.execute("CREATE INDEX ix_alert_facility_time ON alert "
               "(facility_id, created_at DESC, id DESC)")
    # BE-RULE-07: at most one unread alert of a type per item.
    op.execute("CREATE UNIQUE INDEX uq_alert_unread_item ON alert (facility_id, type, item_id) "
               "WHERE NOT is_read AND item_id IS NOT NULL")
    op.execute("""CREATE TRIGGER trg_alert_touch BEFORE UPDATE ON alert
                  FOR EACH ROW EXECUTE FUNCTION touch_row()""")


def downgrade() -> None:
    op.drop_table("alert")
    op.drop_column("stock_event", "clock_skew")
    op.execute("""
        CREATE OR REPLACE FUNCTION assign_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            IF TG_OP = 'UPDATE' THEN NEW.updated_at := now(); END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION assign_event_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    for table in SYNCED:
        op.execute(f"DROP INDEX ix_{table}_facility_seq")
        op.execute(f"DROP INDEX ix_{table}_sync_xid")
        op.execute(f"ALTER TABLE {table} DROP COLUMN sync_xid")
