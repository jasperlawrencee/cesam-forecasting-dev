from datetime import datetime, timezone

from forecasting.aggregate import build_daily_sales, from_firestore, to_firestore
from tests.conftest import line, mnl, order


def test_sums_quantity_revenue_and_cost_per_item(day):
    orders = [
        order("O1", line("PRD-A", 2, price=10, cost=6)),
        order("O2", line("PRD-A", 3, price=10, cost=6), line("SRV-B", 1, price=500, cost=0)),
    ]
    ds = build_daily_sales("BR-001", day, orders)
    assert ds.order_count == 2
    assert ds.items["PRD-A"].quantity == 5
    assert ds.items["PRD-A"].revenue == 50.0
    assert ds.items["PRD-A"].cost == 30.0
    assert ds.items["SRV-B"].revenue == 500.0


def test_services_products_and_bundles_are_all_counted(day):
    ds = build_daily_sales("BR-001", day, [order(
        "O1", line("SRV-PRINT-PG", 40, price=5, cost=0), line("PRD-PAPER-REAM", 1, price=280),
        line("BND-SCHOOL-KIT", 1, price=160))])
    assert set(ds.items) == {"SRV-PRINT-PG", "PRD-PAPER-REAM", "BND-SCHOOL-KIT"}


def test_the_same_item_on_two_lines_of_one_order_adds_up(day):
    ds = build_daily_sales("BR-001", day, [order("O1", line("PRD-A", 1), line("PRD-A", 2))])
    assert ds.items["PRD-A"].quantity == 3


def test_voided_orders_are_left_out_entirely(day):
    orders = [order("O1", line("PRD-A", 1)), order("O2", line("PRD-A", 9), voided=True)]
    ds = build_daily_sales("BR-001", day, orders)
    assert ds.items["PRD-A"].quantity == 1
    assert ds.order_count == 1


def test_a_day_with_only_voided_orders_is_empty(day):
    ds = build_daily_sales("BR-001", day, [order("O1", line("PRD-A", 4), voided=True)])
    assert ds.order_count == 0 and ds.items == {}


def test_ignores_other_branches(day):
    orders = [order("O1", line("PRD-A", 1)), order("O2", line("PRD-A", 7), branch="BR-002")]
    ds = build_daily_sales("BR-001", day, orders)
    assert ds.items["PRD-A"].quantity == 1
    assert ds.order_count == 1


def test_ignores_orders_from_other_manila_days(day):
    orders = [
        order("O1", line("PRD-A", 1), ts=mnl(2026, 12, 1, 23, 50)),  # counts
        order("O2", line("PRD-A", 1), ts=mnl(2026, 12, 2, 0, 10)),   # next day in PH
        order("O3", line("PRD-A", 1), ts=mnl(2026, 11, 30, 23, 59)),  # previous day
    ]
    ds = build_daily_sales("BR-001", day, orders)
    assert ds.order_count == 1
    assert ds.items["PRD-A"].quantity == 1


def test_credit_sales_count_as_demand(day):
    """An unpaid balance doesn't matter: the goods or service still left the branch."""
    ds = build_daily_sales("BR-001", day, [order("O1", line("PRD-A", 10), total=100, balance=100)])
    assert ds.items["PRD-A"].quantity == 10


def test_zero_and_negative_quantities_are_ignored(day):
    ds = build_daily_sales("BR-001", day, [order(
        "O1", line("PRD-A", 0), line("PRD-A", -2), line("PRD-B", 1))])
    assert "PRD-A" not in ds.items
    assert ds.items["PRD-B"].quantity == 1


def test_an_order_with_no_lines_still_counts_as_an_order(day):
    ds = build_daily_sales("BR-001", day, [order("O1")])
    assert ds.order_count == 1 and ds.items == {}


def test_money_is_rounded_to_centavos(day):
    ds = build_daily_sales("BR-001", day, [order("O1", line("PRD-A", 3, price=0.1, cost=0.07))])
    assert ds.items["PRD-A"].revenue == 0.3
    assert ds.items["PRD-A"].cost == 0.21


def test_empty_day_produces_a_valid_empty_document(day):
    ds = build_daily_sales("BR-001", day, [])
    assert ds.order_count == 0 and ds.items == {}


def test_rebuilding_is_idempotent(day):
    orders = [order("O1", line("PRD-A", 2))]
    assert build_daily_sales("BR-001", day, orders) == build_daily_sales("BR-001", day, orders)


def test_firestore_round_trip(day):
    ds = build_daily_sales("BR-001", day, [order("O1", line("PRD-A", 2))])
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    doc = to_firestore(ds, now=now)
    assert doc["business_date"] == "2026-12-01"  # string so range queries sort correctly
    assert doc["branch_id"] == "BR-001"
    assert doc["updated_at"] == now
    assert doc["items"]["PRD-A"] == {"quantity": 2, "revenue": 20.0, "cost": 12.0}
    assert from_firestore(doc) == ds
