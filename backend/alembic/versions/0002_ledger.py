"""Phase 2 ledger: batch, stock_event, effective-event view, vw_stock_on_hand.

BE-DM-06, BE-DM-07, BE-RULE-01, BE-VIEW-02, BE-0 (immutability).

Revision ID: 0002_ledger
Revises: 0001_core
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0002_ledger"
down_revision = "0001_core"
branch_labels = None
depends_on = None

EVENT_TYPES = "('STOCK_IN','USAGE','WASTE','COUNT_ADJUST','TRANSFER','REVERSAL')"
WASTE_REASONS = "('EXPIRED','DAMAGED','SPOILED','LOST','OVERSTOCK_DISPOSAL')"


def _fk(name, target, nullable=True, index=False):
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(f"{target}.id"),
                     nullable=nullable, index=index)


def upgrade() -> None:
    op.create_table(
        "batch",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        _fk("facility_id", "facility", nullable=False, index=True),
        _fk("item_id", "item", nullable=False, index=True),
        sa.Column("batch_number", sa.String(100), nullable=False),
        sa.Column("expiry_date", sa.Date),
        sa.Column("unit_cost_kobo", sa.BigInteger, nullable=False),
        _fk("supplier_id", "supplier"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("sync_seq", sa.BigInteger),
        sa.UniqueConstraint("facility_id", "item_id", "batch_number", name="uq_batch_number"),
        sa.CheckConstraint("unit_cost_kobo >= 0", name="ck_batch_cost"),
    )
    op.execute("CREATE INDEX ix_batch_sync_seq ON batch (sync_seq)")
    op.execute("""CREATE TRIGGER trg_batch_sync BEFORE INSERT OR UPDATE ON batch
                  FOR EACH ROW EXECUTE FUNCTION assign_sync_seq()""")

    op.create_table(
        "stock_event",
        # Client-generated UUID (BE-0, BE-RULE-06): no server default on purpose.
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        _fk("facility_id", "facility", nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        _fk("item_id", "item", nullable=False),
        _fk("batch_id", "batch"),
        sa.Column("quantity", sa.Integer, nullable=False),
        _fk("department_id", "department"),
        _fk("to_department_id", "department"),
        sa.Column("waste_reason", sa.String(24)),
        _fk("reverses_event_id", "stock_event"),
        sa.Column("delta_sign", sa.SmallInteger),
        sa.Column("group_id", UUID(as_uuid=True)),
        sa.Column("note", sa.Text),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        _fk("user_id", "app_user", nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="MANUAL"),
        sa.Column("client_device_id", sa.String(100)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reject_reason", sa.String(40)),
        sa.Column("warnings", ARRAY(sa.String(40)), nullable=False,
                  server_default=sa.text("'{}'")),
        sa.Column("sync_seq", sa.BigInteger),
        sa.CheckConstraint(f"type IN {EVENT_TYPES}", name="ck_event_type"),
        sa.CheckConstraint(f"waste_reason IS NULL OR waste_reason IN {WASTE_REASONS}",
                           name="ck_event_waste_reason"),
        sa.CheckConstraint("source IN ('MANUAL','IMPORT','DB_SYNC')", name="ck_event_source"),
        sa.CheckConstraint("status IN ('ACCEPTED','REJECTED')", name="ck_event_status"),
        sa.CheckConstraint("delta_sign IS NULL OR delta_sign IN (-1, 1)",
                           name="ck_event_delta_sign"),
        sa.CheckConstraint("(status = 'REJECTED') = (reject_reason IS NOT NULL)",
                           name="ck_event_reject_reason"),
        # BE-RULE-05 keeps rejected rows whatever their quantity. Accepted rows are
        # positive, except a zero-difference COUNT_ADJUST (BE-RULE-02).
        sa.CheckConstraint(
            "status = 'REJECTED' OR quantity > 0 OR (type = 'COUNT_ADJUST' AND quantity = 0)",
            name="ck_event_quantity"),
        # Accepted movements that change on-hand must name their batch.
        sa.CheckConstraint(
            "status = 'REJECTED' OR batch_id IS NOT NULL OR type = 'TRANSFER'"
            " OR (type = 'COUNT_ADJUST' AND quantity = 0)",
            name="ck_event_batch"),
        sa.CheckConstraint(
            "status = 'REJECTED' OR type <> 'COUNT_ADJUST' OR delta_sign IS NOT NULL",
            name="ck_event_count_sign"),
    )
    op.execute("CREATE INDEX ix_event_facility_time ON stock_event "
               "(facility_id, occurred_at DESC, id DESC)")
    op.execute("CREATE INDEX ix_event_batch ON stock_event (batch_id) WHERE status = 'ACCEPTED'")
    op.execute("CREATE INDEX ix_event_item ON stock_event (item_id, occurred_at)")
    op.execute("CREATE INDEX ix_event_group ON stock_event (group_id) WHERE group_id IS NOT NULL")
    op.execute("CREATE INDEX ix_event_sync_seq ON stock_event (sync_seq)")
    # BE-RULE-08: an event can be reversed at most once (also safe under concurrency).
    op.execute("CREATE UNIQUE INDEX uq_event_reversal ON stock_event (reverses_event_id) "
               "WHERE status = 'ACCEPTED' AND reverses_event_id IS NOT NULL")

    op.execute("""
        CREATE FUNCTION assign_event_sync_seq() RETURNS trigger AS $$
        BEGIN
            NEW.sync_seq := nextval('sync_seq');
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""CREATE TRIGGER trg_stock_event_sync BEFORE INSERT ON stock_event
                  FOR EACH ROW EXECUTE FUNCTION assign_event_sync_seq()""")
    # BE-0: stock events are never updated or deleted; corrections are REVERSALs.
    op.execute("""
        CREATE FUNCTION forbid_stock_event_change() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'stock_event rows are immutable (BE-0); log a REVERSAL instead'
                USING ERRCODE = 'restrict_violation';
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""CREATE TRIGGER trg_stock_event_immutable BEFORE UPDATE OR DELETE ON stock_event
                  FOR EACH ROW EXECUTE FUNCTION forbid_stock_event_change()""")

    # BE-RULE-01: the events that currently count. ACCEPTED, not themselves a
    # REVERSAL, and not cancelled by an ACCEPTED reversal. signed_qty carries direction.
    op.execute("""
        CREATE VIEW ledger_effective_event AS
        SELECT e.*,
               CASE e.type
                   WHEN 'STOCK_IN' THEN e.quantity
                   WHEN 'USAGE' THEN -e.quantity
                   WHEN 'WASTE' THEN -e.quantity
                   WHEN 'COUNT_ADJUST' THEN COALESCE(e.delta_sign, 1) * e.quantity
                   ELSE 0
               END AS signed_qty
        FROM stock_event e
        WHERE e.status = 'ACCEPTED'
          AND e.type <> 'REVERSAL'
          AND NOT EXISTS (
              SELECT 1 FROM stock_event r
              WHERE r.reverses_event_id = e.id AND r.status = 'ACCEPTED')
    """)
    # BE-VIEW-02: one row per batch, including batches with nothing left.
    op.execute("""
        CREATE VIEW vw_stock_on_hand AS
        SELECT b.facility_id,
               b.item_id,
               i.name AS item_name,
               i.category,
               b.id AS batch_id,
               b.batch_number,
               b.expiry_date,
               b.unit_cost_kobo,
               b.received_at,
               COALESCE(s.on_hand, 0)::bigint AS on_hand,
               (COALESCE(s.on_hand, 0) * b.unit_cost_kobo)::bigint AS value_kobo,
               (b.expiry_date - (now() AT TIME ZONE 'Africa/Lagos')::date) AS days_to_expiry
        FROM batch b
        JOIN item i ON i.id = b.item_id
        -- LATERAL so filters on item/facility are applied before summing; each batch
        -- sums only its own events via ix_event_batch.
        LEFT JOIN LATERAL (
            SELECT SUM(e.signed_qty) AS on_hand
            FROM ledger_effective_event e
            WHERE e.batch_id = b.id
        ) s ON true
    """)


def downgrade() -> None:
    op.execute("DROP VIEW vw_stock_on_hand")
    op.execute("DROP VIEW ledger_effective_event")
    op.drop_table("stock_event")
    op.execute("DROP FUNCTION forbid_stock_event_change()")
    op.execute("DROP FUNCTION assign_event_sync_seq()")
    op.drop_table("batch")
