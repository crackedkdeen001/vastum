"""Phase 7 file import: import_job (BE-DM-08).

Revision ID: 0005_imports
Revises: 0004_sync
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0005_imports"
down_revision = "0004_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_job",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                  nullable=False, index=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("app_user.id"),
                  nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(8), nullable=False),
        sa.Column("file_hash", sa.String(64), nullable=False),
        # The host's disk is not persistent (Render free tier), so the upload lives here
        # until the import completes.
        sa.Column("file_data", sa.LargeBinary),
        sa.Column("sheet_name", sa.String(255)),
        sa.Column("header_row", sa.Integer),
        sa.Column("columns", JSONB, nullable=False, server_default=sa.text("'[]'")),
        sa.Column("column_mapping", JSONB, nullable=False, server_default=sa.text("'{}'")),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("rows_total", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_imported", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_rejected", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_duplicate", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_warned", sa.Integer, nullable=False, server_default="0"),
        sa.Column("errors", JSONB, nullable=False, server_default=sa.text("'[]'")),
        sa.Column("warnings", JSONB, nullable=False, server_default=sa.text("'[]'")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('PENDING','PREVIEWED','COMPLETED','FAILED')",
                           name="ck_import_status"),
        sa.CheckConstraint("file_type IN ('csv','xlsx','xls','xlsb','ods')",
                           name="ck_import_file_type"),
    )
    op.execute("""CREATE TRIGGER trg_import_job_touch BEFORE UPDATE ON import_job
                  FOR EACH ROW EXECUTE FUNCTION touch_row()""")


def downgrade() -> None:
    op.drop_table("import_job")
