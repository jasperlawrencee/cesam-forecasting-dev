from datetime import date

import pytest

from forecasting.models import BomLine
from forecasting.stock import build_bom, days_of_stock, expand_usage, reorder_date

STOCKED = {"PRD-PAPER-REAM", "PRD-NOTEBOOK", "PRD-PEN", "PRD-USB-32"}
BOM_LINES = [
    BomLine("BND-SCHOOL-KIT", "PRD-NOTEBOOK", 3),
    BomLine("BND-SCHOOL-KIT", "PRD-PEN", 2),
]


@pytest.fixture
def bom():
    return build_bom(BOM_LINES)


class TestBuildBom:
    def test_groups_lines_by_bundle(self, bom):
        assert bom["BND-SCHOOL-KIT"] == [("PRD-NOTEBOOK", 3), ("PRD-PEN", 2)]

    @pytest.mark.parametrize("q", [0, -1])
    def test_rejects_non_positive_quantities(self, q):
        with pytest.raises(ValueError):
            build_bom([BomLine("B", "C", q)])


class TestExpandUsage:
    def test_product_sold_directly_uses_itself(self, bom):
        assert expand_usage({"PRD-USB-32": 4}, bom, STOCKED) == {"PRD-USB-32": 4}

    def test_bundle_uses_its_components_not_itself(self, bom):
        assert expand_usage({"BND-SCHOOL-KIT": 2}, bom, STOCKED) == {
            "PRD-NOTEBOOK": 6, "PRD-PEN": 4,
        }

    def test_services_use_no_stock(self, bom):
        """POS services have no components, so they never consume stock."""
        assert expand_usage({"SRV-REPAIR": 3, "SRV-PRINT-PG": 500}, bom, STOCKED) == {}

    def test_direct_and_bundle_usage_add_up(self, bom):
        usage = expand_usage({"PRD-NOTEBOOK": 4, "BND-SCHOOL-KIT": 1}, bom, STOCKED)
        assert usage["PRD-NOTEBOOK"] == 7

    def test_forecast_quantities_can_be_fractional(self, bom):
        # Item forecasts are averages, e.g. 1.5 kits a day.
        assert expand_usage({"BND-SCHOOL-KIT": 1.5}, bom, STOCKED) == {
            "PRD-NOTEBOOK": 4.5, "PRD-PEN": 3,
        }

    def test_nested_bundles(self):
        bom = build_bom([BomLine("BIG", "KIT", 2), BomLine("KIT", "PRD-NOTEBOOK", 3)])
        assert expand_usage({"BIG": 1}, bom, STOCKED) == {"PRD-NOTEBOOK": 6}

    def test_cycle_raises(self):
        bom = build_bom([BomLine("A", "B", 1), BomLine("B", "A", 1)])
        with pytest.raises(ValueError, match="cycle"):
            expand_usage({"A": 1}, bom, STOCKED)


class TestDaysOfStock:
    def test_runs_out_part_way_through_a_day(self):
        assert days_of_stock(25, [10, 10, 10, 10]) == 2.5

    def test_runs_out_exactly_at_end_of_day(self):
        assert days_of_stock(20, [10, 10, 10]) == 2.0

    def test_not_depleted_within_horizon(self):
        assert days_of_stock(100, [10, 10, 10]) is None

    def test_zero_usage_days_are_skipped(self):
        assert days_of_stock(10, [0, 0, 10]) == 3.0

    @pytest.mark.parametrize("stock", [0, -5])
    def test_already_out(self, stock):
        assert days_of_stock(stock, [10]) == 0.0


class TestReorderDate:
    AS_OF = date(2026, 12, 1)

    def test_first_day_projected_stock_hits_reorder_level(self):
        # 50 -> 40 -> 30 -> 20 (<= 20 on day 3)
        assert reorder_date(self.AS_OF, 50, 20, [10] * 7) == date(2026, 12, 4)

    def test_lead_time_moves_the_date_earlier(self):
        assert reorder_date(self.AS_OF, 50, 20, [10] * 7, lead_time_days=2) == date(2026, 12, 2)

    def test_never_earlier_than_today(self):
        assert reorder_date(self.AS_OF, 50, 20, [10] * 7, lead_time_days=10) == self.AS_OF

    def test_already_at_or_below_reorder_level(self):
        assert reorder_date(self.AS_OF, 15, 20, [10] * 7) == self.AS_OF

    def test_no_reorder_needed_within_horizon(self):
        assert reorder_date(self.AS_OF, 500, 20, [10] * 7) is None
