from datetime import date, datetime, timezone

import pytest

from forecasting.dates import business_date, check_branch_id, daily_sales_doc_id, day_bounds_utc
from tests.conftest import mnl


class TestBusinessDate:
    def test_daytime_sale_keeps_its_date(self):
        assert business_date(mnl(2026, 12, 1, 10)) == date(2026, 12, 1)

    def test_late_night_sale_counts_on_the_manila_date(self):
        # 23:30 PH = 15:30 UTC same calendar day
        assert business_date(mnl(2026, 12, 1, 23, 30)) == date(2026, 12, 1)

    def test_after_midnight_sale_is_next_day_even_though_utc_is_previous_day(self):
        ts = mnl(2026, 12, 2, 0, 15)
        assert ts.date() == date(2026, 12, 1)  # UTC still on the 1st
        assert business_date(ts) == date(2026, 12, 2)

    def test_naive_datetime_is_rejected(self):
        with pytest.raises(ValueError):
            business_date(datetime(2026, 12, 1, 10))


class TestDayBounds:
    def test_bounds_cover_exactly_one_manila_day_in_utc(self):
        start, end = day_bounds_utc(date(2026, 12, 1))
        assert start == datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
        assert end == datetime(2026, 12, 1, 16, tzinfo=timezone.utc)

    def test_bounds_are_half_open(self):
        start, end = day_bounds_utc(date(2026, 12, 1))
        assert business_date(start) == date(2026, 12, 1)
        assert business_date(end) == date(2026, 12, 2)


class TestIds:
    def test_daily_sales_doc_id_is_the_date(self):
        assert daily_sales_doc_id(date(2026, 3, 5)) == "2026-03-05"

    def test_valid_branch_id_passes_through(self):
        assert check_branch_id("BR-001") == "BR-001"

    @pytest.mark.parametrize("bad", ["", "BR/001"])
    def test_rejects_branch_ids_that_break_firestore_paths(self, bad):
        with pytest.raises(ValueError):
            check_branch_id(bad)
