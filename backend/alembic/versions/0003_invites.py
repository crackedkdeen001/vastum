"""Phase 2b: invitation and email_outbox (BE-DM-15, BE-DM-16, BE-MAIL).

Revision ID: 0003_invites
Revises: 0002_ledger
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0003_invites"
down_revision = "0002_ledger"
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
        "invitation", *_base(),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("full_name", sa.String(200)),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invited_by", UUID(as_uuid=True), sa.ForeignKey("app_user.id"),
                  nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("accepted_user_id", UUID(as_uuid=True), sa.ForeignKey("app_user.id")),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("role IN ('admin','logger','viewer')", name="ck_invitation_role"),
        sa.CheckConstraint("email = lower(email)", name="ck_invitation_email_lower"),
    )
    # BE-DM-15: at most one pending invitation per email.
    op.execute("CREATE UNIQUE INDEX uq_invitation_pending_email ON invitation (email) "
               "WHERE accepted_at IS NULL AND revoked_at IS NULL")

    op.create_table(
        "email_outbox", *_base(),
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
        # Secrets are wiped once the row is finished (BE-DM-16).
        sa.CheckConstraint(
            "status IN ('PENDING','SENDING') OR payload_encrypted IS NULL",
            name="ck_outbox_payload_wiped"),
    )
    op.execute("CREATE INDEX ix_outbox_due ON email_outbox (next_attempt_at) "
               "WHERE status = 'PENDING'")
    for table in ("invitation", "email_outbox"):
        op.execute(f"""CREATE TRIGGER trg_{table}_touch BEFORE UPDATE ON {table}
                       FOR EACH ROW EXECUTE FUNCTION touch_row()""")


def downgrade() -> None:
    op.drop_table("email_outbox")
    op.drop_table("invitation")
