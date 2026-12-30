"""PHASE 2 — same-weekday moving average.

Tests: tests/unit/test_forecast.py
"""
from __future__ import annotations

from datetime import date

from .models import ItemForecast

MODEL_VERSION = "weekday-ma-v1"


def fill_missing_days(history: dict[date, float], end: date) -> dict[date, float]:
    """Return every day from the first day in `history` through `end`
    (inclusive), with 0.0 for days that had no sales. Empty in, empty out."""
    raise NotImplementedError


def forecast_item(
    item_id: str,
    history: dict[date, float],
    as_of: date,
    horizon_days: int = 14,
    window_weeks: int = 4,
    min_history_days: int = 56,
) -> ItemForecast:
    """Forecast daily quantity for as_of+1 .. as_of+horizon_days.

    - Ignore history after as_of.
    - If the span from the first sale to as_of (inclusive) is shorter than
      min_history_days, return status "insufficient_data" with no numbers.
    - Otherwise each target day = mean of the same weekday over the last
      `window_weeks` weeks (on or before as_of), with no-sale days as 0.
    - Values are >= 0 and rounded to 2 dp.
    - ValueError if horizon_days < 1 or window_weeks < 1.
    """
    raise NotImplementedError
