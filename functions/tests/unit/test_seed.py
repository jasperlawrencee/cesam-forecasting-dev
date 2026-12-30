"""The seed data is the dev environment's ground truth, so it has its own tests."""
from datetime import date

import pytest

from forecasting.dates import business_date
from forecasting.models import item_kind
from seed.generate import BRANCHES, generate_dataset, inventory_path, orders_path
from seed.seed_emulator import check_safe

START = date(2026, 8, 1)


@pytest.fixture(scope="module")
def data():
    return generate_dataset(START, 28, seed=7)


def all_orders(data):
    return [o for bid, *_ in BRANCHES for _, o in data[orders_path(bid)]]


def test_is_deterministic():
    assert generate_dataset(START, 7, seed=1) == generate_dataset(START, 7, seed=1)


def test_orders_live_under_their_branch(data):
    for bid, *_ in BRANCHES:
        docs = data[orders_path(bid)]
        assert docs and all(o["branch_id"] == bid for _, o in docs)


def test_orders_match_the_pos_shape(data):
    _, o = data[orders_path("BR-001")][0]
    assert {"branch_id", "customer_id", "order_date", "total_amount", "balance",
            "invoice_number", "terms", "due_date", "items"} <= set(o)
    assert o["order_date"].tzinfo is not None
    assert o["terms"] in {"full", "credit"}
    line = o["items"][0]
    assert set(line) == {"id", "item_id", "item_name", "quantity", "unit_price", "unit_cost"}
    assert isinstance(line["quantity"], int)


def test_line_totals_match_order_totals(data):
    for o in all_orders(data):
        assert round(sum(i["quantity"] * i["unit_price"] for i in o["items"]), 2) == o["total_amount"]


def test_catalog_uses_pos_item_types(data):
    types = {d["item_type"] for _, d in data["inventory_items"]}
    assert types == {"Product", "Service", "Bundle"}
    assert {item_kind(t) for t in types} == {"product", "service", "bundle"}


def test_bundles_embed_their_components(data):
    bundles = [d for _, d in data["inventory_items"] if item_kind(d["item_type"]) == "bundle"]
    assert bundles
    for b in bundles:
        assert b["bundle_components"]
        assert all({"item_id", "quantity"} <= set(c) for c in b["bundle_components"])


def test_includes_a_deleted_catalog_item(data):
    assert any(d.get("is_deleted") for _, d in data["inventory_items"])


def test_branch_inventory_is_keyed_by_item_id(data):
    for doc_id, d in data[inventory_path("BR-001")]:
        assert doc_id == d["item_id"]


def test_includes_voided_orders(data):
    assert any(o.get("is_deleted") for o in all_orders(data))


def test_includes_late_night_orders_for_timezone_edge_cases(data):
    assert any(business_date(o["order_date"]) != o["order_date"].date() for o in all_orders(data))


def test_saturdays_outsell_sundays(data):
    by_wd = [0] * 7
    for o in all_orders(data):
        by_wd[business_date(o["order_date"]).weekday()] += 1
    assert by_wd[5] > by_wd[6] * 2


def test_credit_sales_carry_a_balance(data):
    credit = [o for o in all_orders(data) if o["terms"] == "credit"]
    assert credit and all(o["balance"] == o["total_amount"] for o in credit)


class TestSafety:
    def test_refuses_without_emulator(self):
        with pytest.raises(SystemExit):
            check_safe({}, "demo-cesam")

    def test_refuses_real_projects(self):
        with pytest.raises(SystemExit):
            check_safe({"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080"}, "cesam-pos-36ef9")

    def test_allows_emulator_demo_project(self):
        check_safe({"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080"}, "demo-cesam")
