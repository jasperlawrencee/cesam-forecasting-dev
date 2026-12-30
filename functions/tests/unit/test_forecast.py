from datetime import date, timedelta

import pytest

from forecasting.forecast import MODEL_VERSION, fill_missing_days, forecast_item
from forecasting.models import STATUS_INSUFFICIENT, STATUS_OK

AS_OF = date(2026, 11, 29)  # a Sunday


def history(days: int, qty_for=lambda d: 10.0, end: date = AS_OF) -> dict[date, float]:
    return {end - timedelta(days=i): qty_for(end - timedelta(days=i)) for i in range(days)}


class TestFillMissingDays:
    def test_gaps_become_zero(self):
        h = {date(2026, 1, 1): 5.0, date(2026, 1, 4): 2.0}
        filled = fill_missing_days(h, date(2026, 1, 5))
        assert filled == {
            date(2026, 1, 1): 5.0, date(2026, 1, 2): 0.0, date(2026, 1, 3): 0.0,
            date(2026, 1, 4): 2.0, date(2026, 1, 5): 0.0,
        }

    def test_empty_history(self):
        assert fill_missing_days({}, date(2026, 1, 5)) == {}


class TestInsufficientData:
    def test_new_item_gets_no_numbers(self):
        f = forecast_item("PRD-A", history(30), AS_OF)
        assert f.status == STATUS_INSUFFICIENT
        assert f.daily == []

    def test_no_history_at_all(self):
        assert forecast_item("PRD-A", {}, AS_OF).status == STATUS_INSUFFICIENT

    def test_exactly_the_minimum_is_enough(self):
        assert forecast_item("PRD-A", history(56), AS_OF, min_history_days=56).status == STATUS_OK

    def test_history_span_counts_from_first_sale_not_number_of_sale_days(self):
        # Sold only twice, 60 days apart: span is long enough.
        h = {AS_OF - timedelta(days=59): 1.0, AS_OF: 1.0}
        assert forecast_item("PRD-A", h, AS_OF).status == STATUS_OK


class TestWeekdayMovingAverage:
    def test_flat_demand_forecasts_flat(self):
        f = forecast_item("PRD-A", history(84), AS_OF, horizon_days=14)
        assert f.status == STATUS_OK
        assert f.model_version == MODEL_VERSION
        assert len(f.daily) == 14
        assert all(q == 10.0 for _, q in f.daily)

    def test_dates_start_the_day_after_as_of(self):
        f = forecast_item("PRD-A", history(84), AS_OF, horizon_days=3)
        assert [d for d, _ in f.daily] == [AS_OF + timedelta(days=k) for k in (1, 2, 3)]

    def test_saturdays_forecast_higher_than_weekdays(self):
        h = history(84, qty_for=lambda d: 30.0 if d.weekday() == 5 else 10.0)
        f = dict(forecast_item("PRD-A", h, AS_OF, horizon_days=7).daily)
        sat = next(d for d in f if d.weekday() == 5)
        assert f[sat] == 30.0
        assert all(q == 10.0 for d, q in f.items() if d != sat)

    def test_uses_only_the_last_window_weeks(self):
        # Old Mondays sold 100, the last 4 Mondays sold 20.
        def q(d):
            if d.weekday() != 0:
                return 0.0
            return 20.0 if (AS_OF - d).days < 28 else 100.0
        f = dict(forecast_item("PRD-A", history(84, q), AS_OF, horizon_days=7, window_weeks=4).daily)
        monday = next(d for d in f if d.weekday() == 0)
        assert f[monday] == 20.0

    def test_days_with_no_sales_pull_the_average_down(self):
        # Sold 40 on one of the last 4 Wednesdays, nothing on the others.
        last_wed = AS_OF - timedelta(days=(AS_OF.weekday() - 2) % 7)
        h = history(84, qty_for=lambda d: 0.0)
        h = {d: q for d, q in h.items() if q}  # sparse, like real daily_sales
        h[AS_OF - timedelta(days=83)] = 1.0     # first sale long ago
        h[last_wed] = 40.0
        f = dict(forecast_item("PRD-A", h, AS_OF, horizon_days=7).daily)
        wed = next(d for d in f if d.weekday() == 2)
        assert f[wed] == 10.0

    def test_ignores_history_after_as_of(self):
        h = history(84)
        h[AS_OF + timedelta(days=1)] = 9999.0
        f = forecast_item("PRD-A", h, AS_OF, horizon_days=7)
        assert max(q for _, q in f.daily) == 10.0

    def test_forecast_is_never_negative_and_rounded(self):
        h = history(84, qty_for=lambda d: 1 / 3)
        f = forecast_item("PRD-A", h, AS_OF, horizon_days=7)
        assert all(q >= 0 for _, q in f.daily)
        assert all(q == round(q, 2) for _, q in f.daily)

    @pytest.mark.parametrize("kw", [{"horizon_days": 0}, {"window_weeks": 0}])
    def test_rejects_bad_parameters(self, kw):
        with pytest.raises(ValueError):
            forecast_item("PRD-A", history(84), AS_OF, **kw)
