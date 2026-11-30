"""Phase 8 direct database link: db_connection, sync_run (BE-DM-13, BE-DM-14).

Revision ID: 0006_connections
Revises: 0005_imports
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0006_connections"
down_revision = "0005_imports"
branch_labels = None
depends_on = None


def _base():
    return [
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                  nullable=False, index=True),
    ]


def upgrade() -> None:
    op.create_table(
        "db_connection", *_base(),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("app_user.id"),
                  nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("db_type", sa.String(16), nullable=False),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("port", sa.Integer, nullable=False),
        sa.Column("database_name", sa.String(255), nullable=False),
        sa.Column("username", sa.String(255), nullable=False),
        sa.Column("password_encrypted", sa.Text, nullable=False),
        sa.Column("source_table", sa.String(255), nullable=False),
        sa.Column("column_mapping", JSONB, nullable=False),
        sa.Column("key_columns", JSONB, nullable=False),
        sa.Column("cursor_column", sa.String(255), nullable=False),
        sa.Column("last_cursor", JSONB),
        sa.Column("sync_interval_minutes", sa.Integer, nullable=False, server_default="360"),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text),
        sa.CheckConstraint("db_type IN ('POSTGRESQL','MYSQL')", name="ck_connection_db_type"),
        sa.CheckConstraint("status IN ('ACTIVE','PAUSED','FAILING')", name="ck_connection_status"),
        sa.CheckConstraint("sync_interval_minutes >= 60", name="ck_connection_interval"),
        sa.CheckConstraint("port BETWEEN 1 AND 65535", name="ck_connection_port"),
    )
    op.create_table(
        "sync_run", *_base(),
        sa.Column("connection_id", UUID(as_uuid=True), sa.ForeignKey("db_connection.id"),
                  nullable=False),
        sa.Column("trigger", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="RUNNING"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("rows_read", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_imported", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_rejected", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_duplicate", sa.Integer, nullable=False, server_default="0"),
        sa.Column("errors", JSONB, nullable=False, server_default=sa.text("'[]'")),
        sa.CheckConstraint("trigger IN ('SCHEDULED','MANUAL')", name="ck_sync_run_trigger"),
        sa.CheckConstraint("status IN ('RUNNING','SUCCEEDED','FAILED')", name="ck_sync_run_status"),
    )
    op.execute("CREATE INDEX ix_sync_run_connection_time ON sync_run "
               "(connection_id, started_at DESC, id DESC)")
    # BE-IMP-10: syncs never overlap for one connection (across server instances too).
    op.execute("CREATE UNIQUE INDEX uq_sync_run_running ON sync_run (connection_id) "
               "WHERE status = 'RUNNING'")
    # BE-DM-11: alerts can point at a connection; one unread CONNECTION_FAILING per connection.
    op.create_foreign_key("fk_alert_connection", "alert", "db_connection", ["connection_id"],
                          ["id"])
    op.execute("CREATE UNIQUE INDEX uq_alert_unread_connection ON alert "
               "(facility_id, type, connection_id) WHERE NOT is_read AND connection_id IS NOT NULL")
    for table in ("db_connection", "sync_run"):
        op.execute(f"""CREATE TRIGGER trg_{table}_touch BEFORE UPDATE ON {table}
                       FOR EACH ROW EXECUTE FUNCTION touch_row()""")


def downgrade() -> None:
    op.execute("DROP INDEX uq_alert_unread_connection")
    op.drop_constraint("fk_alert_connection", "alert", type_="foreignkey")
    op.drop_table("sync_run")
    op.drop_table("db_connection")
