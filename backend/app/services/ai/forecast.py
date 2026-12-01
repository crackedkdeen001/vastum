"""BE-AI-01 weekly demand forecast, in plain Python (no statsmodels on the free tier).

Fewer than 8 complete weeks: the mean of the last 4 (or fewer) weeks. Otherwise exponential
smoothing, as configured until the analyst's DA-MOD settings arrive:
  - "ses":  simple exponential smoothing, flat forecast at the final level;
  - "holt": Holt's linear trend, level + h × trend.
Smoothing constants are fitted per item by grid search on one-step-ahead squared error.
"""
from dataclasses import dataclass, field

HORIZON = 8
MIN_SMOOTHING_WEEKS = 8
MOVING_AVG_WEEKS = 4
FIT_WEEKS = 156  # fit on the last 3 years: enough for seasonality, quick to search
_GRID = [round(0.05 * k, 2) for k in range(1, 20)]  # 0.05 … 0.95


@dataclass
class Forecast:
    method: str  # MOVING_AVG | EXP_SMOOTHING (BE-DM-09)
    values: list[float]
    params: dict = field(default_factory=dict)


def _round(values: list[float]) -> list[float]:
    return [round(max(v, 0.0), 2) + 0.0 for v in values]


def _ses(series: list[float], alpha: float) -> tuple[float, float]:
    """(sum of squared one-step errors, final level)."""
    level, sse = series[0], 0.0
    for y in series[1:]:
        sse += (y - level) ** 2
        level = alpha * y + (1 - alpha) * level
    return sse, level


def _holt(series: list[float], alpha: float, beta: float) -> tuple[float, float, float]:
    """(sum of squared one-step errors, final level, final trend)."""
    level, trend, sse = series[0], series[1] - series[0], 0.0
    for y in series[1:]:
        predicted = level + trend
        sse += (y - predicted) ** 2
        new_level = alpha * y + (1 - alpha) * predicted
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level
    return sse, level, trend


def forecast(history: list[float], method: str = "ses", horizon: int = HORIZON
             ) -> Forecast | None:
    """Forecast `horizon` weeks from complete weekly usage, oldest first."""
    if not history:
        return None
    series = [float(v) for v in history]
    if len(series) < MIN_SMOOTHING_WEEKS:
        recent = series[-MOVING_AVG_WEEKS:]
        mean = sum(recent) / len(recent)
        return Forecast("MOVING_AVG", _round([mean] * horizon), {"window": len(recent)})

    series = series[-FIT_WEEKS:]
    if method == "holt":
        best = min(((_holt(series, a, b), a, b) for a in _GRID for b in _GRID),
                   key=lambda fit: fit[0][0])
        (_, level, trend), alpha, beta = best
        values = [level + h * trend for h in range(1, horizon + 1)]
        return Forecast("EXP_SMOOTHING", _round(values),
                        {"model": "holt", "alpha": alpha, "beta": beta})
    (_, level), alpha = min(((_ses(series, a), a) for a in _GRID), key=lambda fit: fit[0][0])
    return Forecast("EXP_SMOOTHING", _round([level] * horizon), {"model": "ses", "alpha": alpha})
