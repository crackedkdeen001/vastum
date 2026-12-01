"""BE-AI-01: weekly demand forecast per item (pure functions, no database)."""
import pytest

from app.services.ai.forecast import HORIZON, forecast


def test_be_ai_01_no_history_gives_no_forecast():
    # Arrange
    history: list[int] = []

    # Act
    result = forecast(history)

    # Assert
    assert result is None


def test_be_ai_01_under_8_weeks_uses_a_4_week_moving_average():
    # Arrange: 5 complete weeks; the last 4 are 10, 10, 10, 20
    history = [100, 10, 10, 10, 20]

    # Act
    result = forecast(history)

    # Assert
    assert result.method == "MOVING_AVG"
    assert result.values == [12.5] * HORIZON == [12.5] * 8


def test_be_ai_01_under_4_weeks_averages_the_weeks_there_are():
    # Arrange
    history = [6, 9, 12]

    # Act
    result = forecast(history)

    # Assert
    assert result.method == "MOVING_AVG"
    assert result.values == [9.0] * 8


def test_be_ai_01_8_weeks_or_more_uses_exponential_smoothing():
    # Arrange
    history = [10] * 8

    # Act
    result = forecast(history)

    # Assert
    assert result.method == "EXP_SMOOTHING"
    assert result.values == [10.0] * 8
    assert 0 < result.params["alpha"] < 1


def test_be_ai_01_smoothing_follows_a_level_shift():
    # Arrange: demand steps from 10 to 30 a week and stays there
    history = [10] * 20 + [30] * 20

    # Act
    result = forecast(history)

    # Assert
    assert result.values[0] == pytest.approx(30, abs=1)


def test_be_ai_01_holt_continues_a_trend_when_configured():
    # Arrange: usage rises by 2 a week
    history = [10 + 2 * week for week in range(30)]  # last week = 68

    # Act
    result = forecast(history, method="holt")

    # Assert
    assert result.method == "EXP_SMOOTHING"
    assert result.params["model"] == "holt"
    assert result.values[0] == pytest.approx(70, abs=0.5)
    assert result.values[7] == pytest.approx(84, abs=0.5)


def test_be_ai_01_forecast_is_never_negative():
    # Arrange: a falling trend that would cross zero
    history = [40 - 5 * week for week in range(9)]  # 40 … 0

    # Act
    result = forecast(history, method="holt")

    # Assert
    assert min(result.values) >= 0


def test_be_ai_01_all_zero_history_forecasts_zero():
    # Arrange
    history = [0] * 12

    # Act
    result = forecast(history)

    # Assert
    assert result.values == [0.0] * 8


def test_be_ai_01_values_are_rounded_to_two_decimals():
    # Arrange
    history = [1, 1, 2]

    # Act
    result = forecast(history)

    # Assert
    assert result.values == [1.33] * 8
