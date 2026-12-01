"""Phase 4 analytics views (BE-VIEW-01, 03…07, 09) and the analyst's read-only role.

Every view reads ledger_effective_event (ACCEPTED events, reversals netted out, BE-RULE-01)
and reports Africa/Lagos dates (BE-0). Formulas follow DA-MET-01…08. BE-VIEW-02
vw_stock_on_hand is unchanged (0002). BE-VIEW-08 vw_recommendations comes with its table
in Phase 6.

Revision ID: 0008_analytics
Revises: 0007_invite_links
Create Date: 2026-11-30
"""
import logging

from alembic import op

from app.core.config import get_settings
from app.services.analyst_role import provision_analyst_role

revision = "0008_analytics"
down_revision = "0007_invite_links"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

LAGOS_DATE = "((occurred_at AT TIME ZONE 'Africa/Lagos')::date)"
# Monday of the current Lagos week (weeks start on Monday, like date_trunc('week')).
THIS_WEEK = "(date_trunc('week', now() AT TIME ZONE 'Africa/Lagos')::date)"

VIEWS: list[tuple[str, str]] = [
    # BE-VIEW-01: one row per accepted (effective) event, valued at its batch's unit cost
    # (BE-RULE-04). Events without a batch (TRANSFER, zero counts) have no value.
    ("vw_event_valued", """
        SELECT e.id, e.facility_id, e.type, e.item_id,
               i.name AS item_name, i.category, i.base_unit,
               e.batch_id, b.batch_number, b.expiry_date, b.unit_cost_kobo,
               e.quantity, e.signed_qty,
               (e.quantity::bigint * b.unit_cost_kobo) AS value_kobo,
               e.department_id, d.name AS department_name,
               e.to_department_id, td.name AS to_department_name,
               e.waste_reason, e.delta_sign, e.group_id, e.source, e.user_id,
               e.occurred_at, e.recorded_at, e.sync_seq,
               (e.occurred_at AT TIME ZONE 'Africa/Lagos')::date AS lagos_date
        FROM ledger_effective_event e
        JOIN item i ON i.id = e.item_id
        LEFT JOIN batch b ON b.id = e.batch_id
        LEFT JOIN department d ON d.id = e.department_id
        LEFT JOIN department td ON td.id = e.to_department_id
    """),
    # BE-VIEW-03: item × department × Lagos month. DA-MET-01/02/03 inputs.
    ("vw_spend_monthly", """
        SELECT facility_id, item_id, item_name, category, department_id, department_name,
               date_trunc('month', lagos_date::timestamp)::date AS month,
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'STOCK_IN'), 0)::bigint
                   AS spend_kobo,
               COALESCE(SUM(quantity) FILTER (WHERE type = 'USAGE'), 0)::bigint AS usage_qty,
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'USAGE'), 0)::bigint
                   AS usage_value_kobo,
               COALESCE(SUM(quantity) FILTER (WHERE type = 'WASTE'), 0)::bigint AS waste_qty,
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'WASTE'), 0)::bigint
                   AS waste_value_kobo
        FROM vw_event_valued
        WHERE type IN ('STOCK_IN', 'USAGE', 'WASTE')
        GROUP BY facility_id, item_id, item_name, category, department_id, department_name,
                 date_trunc('month', lagos_date::timestamp)
    """),
    # BE-VIEW-04: one row per WASTE event. weight_grams feeds DA-MET-10.
    ("vw_waste_detail", """
        SELECT v.id, v.facility_id, v.item_id, v.item_name, v.category,
               v.department_id, v.department_name, v.waste_reason,
               v.batch_id, v.batch_number, v.expiry_date,
               v.quantity, v.unit_cost_kobo, v.value_kobo,
               (v.quantity * i.waste_weight_grams) AS weight_grams,
               v.occurred_at, v.lagos_date
        FROM vw_event_valued v
        JOIN item i ON i.id = v.item_id
        WHERE v.type = 'WASTE'
    """),
    # BE-VIEW-05: item × Monday-start Lagos week, dense from the week of the item's first
    # event to the current week (zero weeks included: forecasting needs them).
    ("vw_usage_weekly", f"""
        WITH span AS (
            SELECT facility_id, item_id, item_name, category,
                   date_trunc('week', MIN(lagos_date)::timestamp) AS first_week
            FROM vw_event_valued
            GROUP BY facility_id, item_id, item_name, category
        ), used AS (
            SELECT facility_id, item_id,
                   date_trunc('week', lagos_date::timestamp)::date AS week_start,
                   SUM(quantity) AS usage_qty
            FROM vw_event_valued
            WHERE type = 'USAGE'
            GROUP BY facility_id, item_id, date_trunc('week', lagos_date::timestamp)
        )
        SELECT s.facility_id, s.item_id, s.item_name, s.category,
               w.week::date AS week_start,
               COALESCE(u.usage_qty, 0)::bigint AS usage_qty
        FROM span s
        CROSS JOIN LATERAL generate_series(s.first_week, {THIS_WEEK}::timestamp,
                                           interval '1 week') AS w(week)
        LEFT JOIN used u ON u.facility_id = s.facility_id AND u.item_id = s.item_id
                        AND u.week_start = w.week::date
    """),
    # Projected weekly use per item for BE-VIEW-06. Interim (until the Phase 6 forecast):
    # USAGE in the last 8 complete Lagos weeks ÷ 8. Phase 6 replaces only this view (same
    # columns) to read the forecast, so vw_expiry_risk does not change.
    ("vw_weekly_use_projection", f"""
        SELECT i.facility_id, i.id AS item_id, i.name AS item_name,
               (COALESCE(u.qty, 0) / 8.0)::numeric AS weekly_use,
               'AVG_LAST_8_WEEKS'::text AS method
        FROM item i
        LEFT JOIN LATERAL (
            SELECT SUM(e.quantity) AS qty
            FROM ledger_effective_event e
            WHERE e.item_id = i.id AND e.type = 'USAGE'
              AND e.occurred_at >= (({THIS_WEEK} - 56)::timestamp AT TIME ZONE 'Africa/Lagos')
              AND e.occurred_at < ({THIS_WEEK}::timestamp AT TIME ZONE 'Africa/Lagos')
        ) u ON true
    """),
    # BE-VIEW-06 / DA-MET-08: batches with stock and an expiry date. Projected demand up to
    # a batch's expiry D = floor(weekly_use × max(days_to_expiry, 0) ÷ 7) is consumed in FEFO
    # order: cumulative use U_k = min(U_k-1 + on_hand_k, D_k), whose closed form is
    # U_k = H_k + min(0, min_{j≤k}(D_j − H_j)) with H the cumulative on-hand. Expired
    # batches (D = 0) are fully at risk (BE-RULE-09).
    ("vw_expiry_risk", """
        WITH stock AS (
            SELECT s.facility_id, s.item_id, s.item_name, s.category, s.batch_id,
                   s.batch_number, s.expiry_date, s.days_to_expiry, s.received_at,
                   s.unit_cost_kobo, s.on_hand, p.weekly_use, p.method AS projection_method,
                   floor(p.weekly_use * GREATEST(s.days_to_expiry, 0) / 7)::bigint AS demand
            FROM vw_stock_on_hand s
            JOIN vw_weekly_use_projection p ON p.item_id = s.item_id
            WHERE s.on_hand > 0 AND s.expiry_date IS NOT NULL
        ), cumulative AS (
            SELECT *, SUM(on_hand) OVER fefo AS cum_on_hand
            FROM stock
            WINDOW fefo AS (PARTITION BY facility_id, item_id
                            ORDER BY expiry_date, received_at, batch_id)
        ), used AS (
            SELECT *, cum_on_hand + LEAST(0, MIN(demand - cum_on_hand) OVER fefo) AS cum_used
            FROM cumulative
            WINDOW fefo AS (PARTITION BY facility_id, item_id
                            ORDER BY expiry_date, received_at, batch_id)
        ), projected AS (
            SELECT *, cum_used - COALESCE(LAG(cum_used) OVER fefo, 0) AS projected_use
            FROM used
            WINDOW fefo AS (PARTITION BY facility_id, item_id
                            ORDER BY expiry_date, received_at, batch_id)
        )
        SELECT facility_id, item_id, item_name, category, batch_id, batch_number,
               expiry_date, days_to_expiry,
               (expiry_date < (now() AT TIME ZONE 'Africa/Lagos')::date) AS is_expired,
               received_at, on_hand, unit_cost_kobo, weekly_use, projection_method,
               projected_use::bigint AS projected_use_before_expiry,
               (on_hand - projected_use)::bigint AS at_risk_qty,
               ((on_hand - projected_use) * unit_cost_kobo)::bigint AS at_risk_value_kobo
        FROM projected
    """),
    # BE-VIEW-07 / BE-RULE-10: one row per item per Lagos day with a stockout: a USAGE
    # rejected with INSUFFICIENT_STOCK, or an outflow leaving the item's running on-hand
    # (all batches, in occurred_at order) at or below zero. department_* is the department
    # of the day's first triggering event, so each item-day is counted once everywhere.
    ("vw_stockouts", """
        WITH running AS (
            SELECT facility_id, item_id, department_id, occurred_at, sync_seq, signed_qty,
                   SUM(signed_qty) OVER (PARTITION BY facility_id, item_id
                                         ORDER BY occurred_at, sync_seq, id) AS balance
            FROM ledger_effective_event
            WHERE signed_qty <> 0
        ), triggers AS (
            SELECT facility_id, item_id, department_id, occurred_at, sync_seq,
                   false AS rejected, true AS zero
            FROM running
            WHERE signed_qty < 0 AND balance <= 0
            UNION ALL
            SELECT facility_id, item_id, department_id, occurred_at, sync_seq, true, false
            FROM stock_event
            WHERE status = 'REJECTED' AND type = 'USAGE'
              AND reject_reason = 'INSUFFICIENT_STOCK'
        ), days AS (
            SELECT facility_id, item_id,
                   (occurred_at AT TIME ZONE 'Africa/Lagos')::date AS lagos_date,
                   (array_agg(department_id ORDER BY occurred_at, sync_seq))[1]
                       AS department_id,
                   bool_or(rejected) AS rejected_usage,
                   bool_or(zero) AS reached_zero
            FROM triggers
            GROUP BY facility_id, item_id, (occurred_at AT TIME ZONE 'Africa/Lagos')::date
        )
        SELECT d.facility_id, d.item_id, i.name AS item_name, i.category, d.lagos_date,
               d.department_id, dep.name AS department_name,
               d.rejected_usage, d.reached_zero
        FROM days d
        JOIN item i ON i.id = d.item_id
        LEFT JOIN department dep ON dep.id = d.department_id
    """),
    # One row per item with on-hand and reorder level, so DA-MET-07 can be computed from the
    # views alone (the analyst cannot read the item table). Inactive items are never below
    # reorder.
    ("vw_item_stock", """
        SELECT i.facility_id, i.id AS item_id, i.name AS item_name, i.category, i.base_unit,
               i.is_active, i.reorder_level,
               COALESCE(SUM(s.on_hand), 0)::bigint AS on_hand,
               COALESCE(SUM(s.value_kobo), 0)::bigint AS value_kobo,
               MIN(s.expiry_date) FILTER (WHERE s.on_hand > 0) AS earliest_expiry,
               (i.is_active AND i.reorder_level IS NOT NULL
                AND COALESCE(SUM(s.on_hand), 0) <= i.reorder_level) AS below_reorder
        FROM item i
        LEFT JOIN vw_stock_on_hand s ON s.item_id = i.id
        GROUP BY i.id
    """),
    # BE-VIEW-09: item category × department × calendar quarter, keyed to the official
    # dataset by facility.system_code + year_quarter ("2020 Q2").
    ("vw_facility_quarterly", """
        WITH activity AS (
            SELECT facility_id, category, department_id, department_name,
                   date_trunc('quarter', lagos_date::timestamp)::date AS quarter_start,
                   COALESCE(SUM(quantity) FILTER (WHERE type = 'USAGE'), 0) AS usage_qty,
                   COALESCE(SUM(quantity) FILTER (WHERE type = 'WASTE'), 0) AS waste_qty,
                   COALESCE(SUM(value_kobo) FILTER (WHERE type = 'WASTE'), 0)
                       AS waste_value_kobo,
                   COALESCE(SUM(value_kobo) FILTER (WHERE type = 'STOCK_IN'), 0) AS spend_kobo,
                   0 AS stockout_days
            FROM vw_event_valued
            WHERE type IN ('STOCK_IN', 'USAGE', 'WASTE')
            GROUP BY facility_id, category, department_id, department_name,
                     date_trunc('quarter', lagos_date::timestamp)
            UNION ALL
            SELECT facility_id, category, department_id, department_name,
                   date_trunc('quarter', lagos_date::timestamp)::date,
                   0, 0, 0, 0, COUNT(*)
            FROM vw_stockouts
            GROUP BY facility_id, category, department_id, department_name,
                     date_trunc('quarter', lagos_date::timestamp)
        )
        SELECT a.facility_id, f.system_code,
               to_char(a.quarter_start, 'YYYY') || ' Q' || to_char(a.quarter_start, 'Q')
                   AS year_quarter,
               a.quarter_start, a.category, a.department_id, a.department_name,
               SUM(a.usage_qty)::bigint AS usage_qty,
               SUM(a.waste_qty)::bigint AS waste_qty,
               SUM(a.waste_value_kobo)::bigint AS waste_value_kobo,
               SUM(a.spend_kobo)::bigint AS spend_kobo,
               SUM(a.stockout_days)::bigint AS stockout_days
        FROM activity a
        JOIN facility f ON f.id = a.facility_id
        GROUP BY a.facility_id, f.system_code, a.quarter_start, a.category,
                 a.department_id, a.department_name
    """),
]


def upgrade() -> None:
    # Period filters on Lagos dates become index range scans.
    op.execute(f"CREATE INDEX ix_event_facility_lagos_date ON stock_event "
               f"(facility_id, {LAGOS_DATE})")
    for name, body in VIEWS:
        op.execute(f"CREATE VIEW {name} AS {body}")
    password = get_settings().analyst_db_password
    if password and provision_analyst_role(op.get_bind(), password):
        log.info("Analyst role analyst_ro can read the vw_* views")


def downgrade() -> None:
    # Dropping the views drops their grants. The role itself is cluster-wide (other
    # databases may use it), so it is left in place.
    for name, _ in reversed(VIEWS):
        op.execute(f"DROP VIEW {name}")
    op.execute("DROP INDEX ix_event_facility_lagos_date")
