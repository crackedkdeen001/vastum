"""BE-AI-02…05: recommendation rules as pure functions, with hand-computed numbers."""
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from app.services.ai.rules import (
    BatchStock,
    allocate_fefo,
    expiry_risk,
    overstock,
    reorder,
    waste_anomaly,
    weekly_use,
)

AS_OF = date(2025, 1, 1)


def batch(number: str, on_hand: int, cost: int, expiry: date | None,
          received: datetime = datetime(2024, 6, 1, tzinfo=UTC)) -> BatchStock:
    return BatchStock(batch_id=uuid.uuid5(uuid.NAMESPACE_OID, number), batch_number=number,
                      expiry_date=expiry, received_at=received, on_hand=on_hand,
                      unit_cost_kobo=cost)


# ---- weekly forecast used by every rule ---------------------------------------------

def test_weekly_use_is_the_forecast_mean_rounded_half_up_to_two_decimals():
    # Arrange
    values = [1.0, 1.0, 1.01, 1.0]  # mean 1.0025

    # Act
    result = weekly_use(values)

    # Assert
    assert result == Decimal("1.00")
    assert weekly_use([0.125] * 8) == Decimal("0.13")


# ---- BE-AI-02 reorder ---------------------------------------------------------------

def reorder_case(**overrides):
    args = {"weekly_forecast": Decimal(10), "recent_usage": [8, 12, 8, 12],
            "history_weeks": 30, "on_hand": 20, "lead_time_days": 14, "pack_size": 10}
    return reorder(**{**args, **overrides})


def test_be_ai_02_reorder_point_safety_stock_and_pack_rounding():
    # Arrange: sd(8,12,8,12) = 2.309; safety = ⌈1.65 × 2.309 × √2⌉ = ⌈5.39⌉ = 6
    #          reorder point = ⌈10 × 14/7 + 6⌉ = 26; on hand 20 ≤ 26
    #          need = 10 × (2 + 4) + 6 − 20 = 46 → pack of 10 → 50

    # Act
    finding = reorder_case()

    # Assert
    assert finding.saving_kobo is None
    assert finding.evidence == {
        "on_hand": 20, "weekly_forecast": 10.0, "lead_time_days": 14, "safety_stock": 6,
        "reorder_point": 26, "order_qty": 50, "pack_size": 10, "weeks_of_cover": 2.0}


def test_be_ai_02_no_reorder_above_the_reorder_point():
    # Arrange
    on_hand = 27

    # Act
    finding = reorder_case(on_hand=on_hand)

    # Assert
    assert finding is None


def test_be_ai_02_without_a_pack_size_the_order_is_in_units():
    # Act
    finding = reorder_case(pack_size=None)

    # Assert
    assert finding.evidence["order_qty"] == 46


def test_be_ai_02_items_with_under_4_weeks_of_history_are_skipped():
    # Act
    finding = reorder_case(history_weeks=3)

    # Assert
    assert finding is None


def test_be_ai_02_no_demand_means_no_reorder():
    # Act
    finding = reorder_case(weekly_forecast=Decimal(0), recent_usage=[0] * 26, on_hand=0)

    # Assert
    assert finding is None


# ---- BE-AI-03 expiry risk -----------------------------------------------------------

def test_be_ai_03_fefo_allocation_puts_leftovers_at_risk_including_expired_stock():
    # Arrange: 7 a week = 1 a day. FEFO order: C (expired), A (10 days), B (30 days)
    #   C: demand 0          → 5 at risk × 20,000 = 100,000
    #   A: demand 10         → uses 10, 20 at risk × 50,000 = 1,000,000
    #   B: demand 30 in all  → uses 10 more, none at risk
    batches = [batch("A", 30, 50_000, date(2025, 1, 11)),
               batch("B", 10, 50_000, date(2025, 1, 31)),
               batch("C", 5, 20_000, date(2024, 12, 25)),
               batch("N", 99, 1_000, None)]  # no expiry date: never at risk

    # Act
    rows = allocate_fefo(batches, Decimal(7), AS_OF)
    finding = expiry_risk(batches, Decimal(7), AS_OF)

    # Assert
    assert [(r["batch_number"], r["projected_use"], r["at_risk_qty"], r["at_risk_value_kobo"])
            for r in rows] == [("C", 0, 5, 100_000), ("A", 10, 20, 1_000_000),
                               ("B", 10, 0, 0)]
    assert finding.saving_kobo == 1_100_000
    assert finding.evidence["at_risk_value_kobo"] == 1_100_000
    assert finding.evidence["at_risk_qty"] == 25
    assert finding.evidence["weekly_forecast"] == 7.0
    assert [b["batch_number"] for b in finding.evidence["batches"]] == ["C", "A"]
    assert finding.evidence["batches"][0]["expired"] is True


def test_be_ai_03_below_ten_thousand_naira_is_not_recommended():
    # Arrange: 19 left over × ₦500 = ₦9,500
    batches = [batch("A", 29, 50_000, date(2025, 1, 11))]

    # Act
    finding = expiry_risk(batches, Decimal(7), AS_OF)

    # Assert
    assert finding is None


def test_be_ai_03_demand_is_rounded_down_to_whole_units():
    # Arrange: 1.5 a week × 10 days ÷ 7 = 2.14 → 2
    batches = [batch("A", 3, 1_000, date(2025, 1, 11))]

    # Act
    rows = allocate_fefo(batches, Decimal("1.5"), AS_OF)

    # Assert
    assert rows[0]["projected_use"] == 2 and rows[0]["at_risk_qty"] == 1


# ---- BE-AI-04 overstock -------------------------------------------------------------

def test_be_ai_04_overstock_values_the_excess_above_8_weeks_from_the_last_batches_used():
    # Arrange: in-date on hand 130 > 12 × 10. Keep ⌈8 × 10⌉ = 80, excess 50,
    #          taken from the latest-expiring batches: Y 30 × 2,000 + X 20 × 1,000
    batches = [batch("X", 100, 1_000, date(2025, 3, 1)),
               batch("Y", 30, 2_000, date(2025, 6, 1)),
               batch("Z", 50, 9_000, date(2024, 12, 1))]  # expired: not counted

    # Act
    finding = overstock(batches, Decimal(10), history_weeks=30, as_of=AS_OF)

    # Assert
    assert finding.saving_kobo == 80_000
    assert finding.evidence == {"on_hand": 130, "weekly_forecast": 10.0,
                                "weeks_of_cover": 13.0, "keep_qty": 80, "excess_qty": 50,
                                "excess_value_kobo": 80_000}


def test_be_ai_04_twelve_weeks_or_less_is_not_overstock():
    # Arrange
    batches = [batch("X", 120, 1_000, date(2025, 3, 1))]

    # Act
    finding = overstock(batches, Decimal(10), history_weeks=30, as_of=AS_OF)

    # Assert
    assert finding is None


def test_be_ai_04_stock_with_no_forecast_demand_is_all_excess():
    # Arrange
    batches = [batch("X", 40, 1_000, None)]

    # Act
    finding = overstock(batches, Decimal(0), history_weeks=10, as_of=AS_OF)

    # Assert
    assert finding.saving_kobo == 40_000
    assert finding.evidence["weeks_of_cover"] is None
    assert finding.evidence["excess_qty"] == 40


def test_be_ai_04_new_items_are_not_flagged():
    # Arrange
    batches = [batch("X", 500, 1_000, None)]

    # Act
    finding = overstock(batches, Decimal(1), history_weeks=3, as_of=AS_OF)

    # Assert
    assert finding is None


# ---- BE-AI-05 waste anomaly ---------------------------------------------------------

PREVIOUS = [1_000_000, 1_200_000, 800_000, 1_000_000, 1_000_000, 1_200_000, 800_000,
            1_000_000]  # mean 1,000,000; sample sd 151,186


def test_be_ai_05_z_score_of_two_or_more_is_an_anomaly():
    # Arrange: (1,400,000 − 1,000,000) / 151,186 = 2.65

    # Act
    finding = waste_anomaly(1_400_000, PREVIOUS, week_start=date(2024, 12, 23))

    # Assert
    assert finding.saving_kobo == 400_000
    assert finding.evidence == {"week_start": "2024-12-23", "waste_value_kobo": 1_400_000,
                                "previous_mean_kobo": 1_000_000, "previous_sd_kobo": 151_186,
                                "z_score": 2.65, "weeks_compared": 8}


def test_be_ai_05_below_two_is_not_an_anomaly():
    # Arrange: (1,300,000 − 1,000,000) / 151,186 = 1.98

    # Act
    finding = waste_anomaly(1_300_000, PREVIOUS, week_start=date(2024, 12, 23))

    # Assert
    assert finding is None


def test_be_ai_05_under_five_thousand_naira_is_ignored():
    # Act
    finding = waste_anomaly(400_000, [0] * 8, week_start=date(2024, 12, 23))

    # Assert
    assert finding is None


def test_be_ai_05_waste_after_eight_clean_weeks_is_an_anomaly():
    # Arrange: std dev 0, so no z-score (decision 5)

    # Act
    finding = waste_anomaly(600_000, [0] * 8, week_start=date(2024, 12, 23))

    # Assert
    assert finding.saving_kobo == 600_000
    assert finding.evidence["z_score"] is None


def test_be_ai_05_flat_history_at_the_same_value_is_not_an_anomaly():
    # Act
    finding = waste_anomaly(500_000, [500_000] * 8, week_start=date(2024, 12, 23))

    # Assert
    assert finding is None
