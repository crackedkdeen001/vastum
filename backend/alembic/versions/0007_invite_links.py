"""Invites by link (sent by the admin via mailto): the email outbox is no longer used.

BE-API-05: Vastum no longer sends email, so BE-DM-16 email_outbox is dropped.

Revision ID: 0007_invite_links
Revises: 0006_connections
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0007_invite_links"
down_revision = "0006_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("email_outbox")


def downgrade() -> None:
    # Recreates the Phase 2b table (empty) so earlier revisions still line up.
    op.create_table(
        "email_outbox",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                  nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False, server_default="INVITE"),
        sa.Column("to_email", sa.String(320), nullable=False),
        sa.Column("invitation_id", UUID(as_uuid=True), sa.ForeignKey("invitation.id"),
                  index=True),
        sa.Column("payload_encrypted", sa.Text),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("locked_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text),
        sa.Column("provider_message_id", sa.String(100)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('INVITE')", name="ck_outbox_kind"),
        sa.CheckConstraint(
            "status IN ('PENDING','SENDING','SENT','FAILED','CANCELLED')", name="ck_outbox_status"),
        sa.CheckConstraint(
            "status IN ('PENDING','SENDING') OR payload_encrypted IS NULL",
            name="ck_outbox_payload_wiped"),
    )
    op.execute("CREATE INDEX ix_outbox_due ON email_outbox (next_attempt_at) "
               "WHERE status = 'PENDING'")
    op.execute("""CREATE TRIGGER trg_email_outbox_touch BEFORE UPDATE ON email_outbox
                  FOR EACH ROW EXECUTE FUNCTION touch_row()""")
