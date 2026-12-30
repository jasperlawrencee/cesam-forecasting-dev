"""End-to-end against the Firestore emulator.

Skipped unless FIRESTORE_EMULATOR_HOST is set. Easiest way to run:

    firebase emulators:exec --only firestore --project demo-cesam "pytest -m emulator"
"""
from __future__ import annotations

import os
import urllib.request
from datetime import date, timedelta

import pytest

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not os.environ.get("FIRESTORE_EMULATOR_HOST"),
                       reason="Firestore emulator not running"),
]

PROJECT = "demo-cesam"
START = date(2026, 8, 3)  # a Monday
DAYS = 70


def _wipe():
    host = os.environ["FIRESTORE_EMULATOR_HOST"]
    req = urllib.request.Request(
        f"http://{host}/emulator/v1/projects/{PROJECT}/databases/(default)/documents",
        method="DELETE")
    urllib.request.urlopen(req).read()


@pytest.fixture(scope="module")
def seeded():
    from google.cloud import firestore
    from seed.generate import generate_dataset

    _wipe()
    client = firestore.Client(project=PROJECT)
    data = generate_dataset(START, DAYS, seed=11)
    batch, n = client.batch(), 0
    for path, docs in data.items():
        for doc_id, body in docs:
            batch.set(client.collection(path).document(doc_id), body)
            n += 1
            if n % 400 == 0:
                batch.commit()
                batch = client.batch()
    batch.commit()
    yield client, data
    _wipe()


def _orders(data, branch):
    from forecasting.firestore_io import order_from_doc
    from seed.generate import orders_path
    return [order_from_doc(i, d) for i, d in data[orders_path(branch)]]


def first_saturday():
    d = START
    while d.weekday() != 5:
        d += timedelta(days=1)
    return d


def test_fetch_day_returns_the_branch_day_including_voids(seeded):
    from forecasting.dates import business_date
    from forecasting.firestore_io import fetch_day
    client, data = seeded
    day = first_saturday()
    expected = {o.id for o in _orders(data, "BR-001") if business_date(o.order_date) == day}
    got = fetch_day(client, "BR-001", day)
    assert {o.id for o in got} == expected
    assert all(o.items for o in got)


def test_recompute_matches_in_memory_aggregation(seeded):
    from forecasting.aggregate import build_daily_sales
    from forecasting.firestore_io import recompute_daily_sales
    client, data = seeded
    day = first_saturday()
    for branch in ("BR-001", "BR-002"):
        expected = build_daily_sales(branch, day, _orders(data, branch))
        assert recompute_daily_sales(client, branch, day) == expected


def test_voided_orders_are_not_in_daily_sales(seeded):
    from forecasting.dates import business_date
    from forecasting.firestore_io import recompute_daily_sales
    client, data = seeded
    voided = next(o for o in _orders(data, "BR-001") if o.is_deleted)
    day = business_date(voided.order_date)
    counted = [o for o in _orders(data, "BR-001")
               if business_date(o.order_date) == day and not o.is_deleted]
    assert recompute_daily_sales(client, "BR-001", day).order_count == len(counted)


def test_late_night_orders_land_on_the_manila_date(seeded):
    from forecasting.dates import business_date
    from forecasting.firestore_io import fetch_day
    client, data = seeded
    late = next(o for o in _orders(data, "BR-001")
                if business_date(o.order_date) != o.order_date.date())
    got = fetch_day(client, "BR-001", business_date(late.order_date))
    assert late.id in {o.id for o in got}


def test_recompute_is_idempotent_and_written_under_the_branch(seeded):
    from forecasting.firestore_io import recompute_daily_sales
    client, _ = seeded
    day = START + timedelta(days=10)
    ref = client.collection("branches/BR-001/daily_sales").document(day.isoformat())
    recompute_daily_sales(client, "BR-001", day)
    first = ref.get().to_dict()
    recompute_daily_sales(client, "BR-001", day)
    second = ref.get().to_dict()
    first.pop("updated_at"), second.pop("updated_at")
    assert first == second


def test_read_catalog_skips_deleted_items_and_reads_embedded_bundles(seeded):
    from forecasting.firestore_io import read_catalog
    from forecasting.models import BomLine
    client, _ = seeded
    bom, stocked = read_catalog(client)
    assert BomLine("BND-SCHOOL-KIT", "PRD-NOTEBOOK", 3) in bom
    assert "PRD-PAPER-REAM" in stocked
    assert "SRV-REPAIR" not in stocked and "BND-SCHOOL-KIT" not in stocked
    assert "PRD-OLD-CABLE" not in stocked


def test_read_stock(seeded):
    from forecasting.firestore_io import read_stock
    from seed.generate import inventory_path
    client, data = seeded
    stock = read_stock(client, "BR-001")
    doc_id, d = data[inventory_path("BR-001")][0]
    assert stock[doc_id] == (d["current_stock"], d["reorder_level"])


def test_history_then_forecast_end_to_end(seeded):
    from forecasting.firestore_io import read_item_history, recompute_daily_sales
    from forecasting.forecast import forecast_item
    from forecasting.models import STATUS_OK
    client, _ = seeded
    end = START + timedelta(days=DAYS - 1)
    d = START
    while d <= end:
        recompute_daily_sales(client, "BR-001", d)
        d += timedelta(days=1)
    hist = read_item_history(client, "BR-001", START, end)
    assert "SRV-PRINT-PG" in hist and "PRD-NOTEBOOK" in hist
    f = forecast_item("SRV-PRINT-PG", hist["SRV-PRINT-PG"], end, horizon_days=7)
    assert f.status == STATUS_OK
    by_wd = {day.weekday(): q for day, q in f.daily}
    assert by_wd[5] > by_wd[6]  # Saturday busier than Sunday, as seeded
