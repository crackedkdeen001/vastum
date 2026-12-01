"""Phase 6 AI job: forecast (BE-DM-09), recommendation (BE-DM-10), ai_job (gap G4),
vw_recommendations (BE-VIEW-08), and vw_weekly_use_projection now reading the forecast
(BE-VIEW-10, so vw_expiry_risk projects with it).

Revision ID: 0009_ai
Revises: 0008_analytics
Create Date: 2026-12-01
"""
import logging

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op
from app.core.config import get_settings
from app.services.analyst_role import provision_analyst_role

revision = "0009_ai"
down_revision = "0008_analytics"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

THIS_WEEK = "(date_trunc('week', now() AT TIME ZONE 'Africa/Lagos')::date)"

# The 8-week average used until an item has a forecast (and the 0008 definition).
_RECENT_USAGE = f"""
        LEFT JOIN LATERAL (
            SELECT SUM(e.quantity) AS qty
            FROM ledger_effective_event e
            WHERE e.item_id = i.id AND e.type = 'USAGE'
              AND e.occurred_at >= (({THIS_WEEK} - 56)::timestamp AT TIME ZONE 'Africa/Lagos')
              AND e.occurred_at < ({THIS_WEEK}::timestamp AT TIME ZONE 'Africa/Lagos')
        ) u ON true"""

PROJECTION_0008 = f"""
        SELECT i.facility_id, i.id AS item_id, i.name AS item_name,
               (COALESCE(u.qty, 0) / 8.0)::numeric AS weekly_use,
               'AVG_LAST_8_WEEKS'::text AS method
        FROM item i{_RECENT_USAGE}
"""

# BE-VIEW-10: the forecast's weekly mean (2 decimals, as the AI rules use it), else the
# 8-week average. Same columns as 0008, so vw_expiry_risk is unchanged.
PROJECTION = f"""
        SELECT i.facility_id, i.id AS item_id, i.name AS item_name,
               COALESCE(f.weekly_use, (COALESCE(u.qty, 0) / 8.0)::numeric) AS weekly_use,
               COALESCE(f.method, 'AVG_LAST_8_WEEKS')::text AS method
        FROM item i
        LEFT JOIN LATERAL (
            SELECT ROUND(AVG(fc.forecast_qty), 2) AS weekly_use, MIN(fc.method) AS method
            FROM forecast fc
            WHERE fc.item_id = i.id
            HAVING COUNT(*) > 0
        ) f ON true{_RECENT_USAGE}
"""

RECOMMENDATIONS_VIEW = """
        SELECT r.id, r.facility_id, r.type, r.item_id, i.name AS item_name, i.category,
               r.department_id, d.name AS department_name, r.title, r.explanation,
               r.evidence, r.estimated_saving_kobo, r.status, r.generated_at,
               r.resolved_at, r.created_at, r.updated_at
        FROM recommendation r
        LEFT JOIN item i ON i.id = r.item_id
        LEFT JOIN department d ON d.id = r.department_id
"""


def _id():
    return sa.Column("id", UUID(as_uuid=True), primary_key=True,
                     server_default=sa.text("gen_random_uuid()"))


def _facility():
    return sa.Column("facility_id", UUID(as_uuid=True), sa.ForeignKey("facility.id"),
                     nullable=False, index=True)


def upgrade() -> None:
    op.create_table(
        "forecast", _id(), _facility(),
        sa.Column("item_id", UUID(as_uuid=True), sa.ForeignKey("item.id"), nullable=False),
        sa.Column("week_start", sa.Date, nullable=False),
        sa.Column("forecast_qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("item_id", "week_start", name="uq_forecast_item_week"),
        sa.CheckConstraint("method IN ('MOVING_AVG','EXP_SMOOTHING')", name="ck_forecast_method"),
        sa.CheckConstraint("forecast_qty >= 0", name="ck_forecast_qty"),
    )
    op.create_table(
        "recommendation", _id(),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        _facility(),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("item_id", UUID(as_uuid=True), sa.ForeignKey("item.id")),
        sa.Column("department_id", UUID(as_uuid=True), sa.ForeignKey("department.id")),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("explanation", sa.String(300), nullable=False),
        sa.Column("evidence", JSONB, nullable=False),
        sa.Column("estimated_saving_kobo", sa.BigInteger),
        sa.Column("status", sa.String(10), nullable=False, server_default="OPEN"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_by", UUID(as_uuid=True), sa.ForeignKey("app_user.id")),
        sa.CheckConstraint("type IN ('REORDER','EXPIRY_RISK','WASTE_ANOMALY','OVERSTOCK')",
                           name="ck_recommendation_type"),
        sa.CheckConstraint("status IN ('OPEN','DONE','DISMISSED')",
                           name="ck_recommendation_status"),
    )
    # BE-AI-07: one OPEN recommendation per (type, item, department); NULLs count as equal.
    op.execute("CREATE UNIQUE INDEX uq_recommendation_open ON recommendation "
               "(facility_id, type, item_id, department_id) NULLS NOT DISTINCT "
               "WHERE status = 'OPEN'")
    op.execute("CREATE INDEX ix_recommendation_list ON recommendation "
               "(facility_id, status, (COALESCE(estimated_saving_kobo, -1)) DESC, id DESC)")
    op.execute("""CREATE TRIGGER trg_recommendation_touch BEFORE UPDATE ON recommendation
                  FOR EACH ROW EXECUTE FUNCTION touch_row()""")

    op.create_table(
        "ai_job", _id(), _facility(),
        sa.Column("trigger", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("started_by", UUID(as_uuid=True), sa.ForeignKey("app_user.id")),
        sa.Column("as_of", sa.Date),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("items_forecast", sa.Integer, nullable=False, server_default="0"),
        sa.Column("recommendations_created", sa.Integer, nullable=False, server_default="0"),
        sa.Column("recommendations_updated", sa.Integer, nullable=False, server_default="0"),
        sa.Column("explained_by_model", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error", sa.Text),
        sa.CheckConstraint("trigger IN ('SCHEDULED','MANUAL')", name="ck_ai_job_trigger"),
        sa.CheckConstraint("status IN ('RUNNING','SUCCEEDED','FAILED')",
                           name="ck_ai_job_status"),
    )
    # One run at a time per facility.
    op.execute("CREATE UNIQUE INDEX uq_ai_job_running ON ai_job (facility_id) "
               "WHERE status = 'RUNNING'")

    op.execute(f"CREATE OR REPLACE VIEW vw_weekly_use_projection AS {PROJECTION}")
    op.execute(f"CREATE VIEW vw_recommendations AS {RECOMMENDATIONS_VIEW}")
    password = get_settings().analyst_db_password
    if password and provision_analyst_role(op.get_bind(), password):
        log.info("Analyst role analyst_ro can read vw_recommendations")


def downgrade() -> None:
    op.execute("DROP VIEW vw_recommendations")
    op.execute(f"CREATE OR REPLACE VIEW vw_weekly_use_projection AS {PROJECTION_0008}")
    op.drop_table("ai_job")
    op.drop_table("recommendation")
    op.drop_table("forecast")
