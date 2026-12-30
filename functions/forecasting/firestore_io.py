"""PHASE 1–3 — Firestore reads and writes.

Every function takes a client, so tests point it at the emulator.
All branch data is under branches/{branchId}/... (see models.py).
Tests: tests/integration/test_emulator_pipeline.py
"""
from __future__ import annotations

from datetime import date
from typing import Any

from .models import BomLine, DailySales, SalesOrder, SalesOrderItem


def item_from_map(m: dict[str, Any]) -> SalesOrderItem:
    """Map one entry of an order's `items` array. quantity -> int, money -> float,
    missing unit_cost -> 0.0, missing item_name -> ""."""
    raise NotImplementedError


def order_from_doc(doc_id: str, d: dict[str, Any]) -> SalesOrder:
    """Map a branches/{b}/sales_orders doc to SalesOrder, including its `items`
    (as a tuple) and `is_deleted` (missing -> False)."""
    raise NotImplementedError


def fetch_day(client, branch_id: str, day: date) -> list[SalesOrder]:
    """All orders in branches/{branch_id}/sales_orders on that Manila day,
    voided ones included (build_daily_sales drops them).

    One query on order_date using dates.day_bounds_utc. Single-field range,
    so no composite index is needed. Use dates.check_branch_id.
    """
    raise NotImplementedError


def recompute_daily_sales(client, branch_id: str, day: date) -> DailySales:
    """Rebuild the whole day from source and overwrite
    branches/{branch_id}/daily_sales/{yyyy-MM-dd}. Must be idempotent:
    Firestore triggers can fire more than once for the same write."""
    raise NotImplementedError


def read_item_history(client, branch_id: str, start: date, end: date) -> dict[str, dict[date, float]]:
    """{item_id: {date: quantity}} from branches/{branch_id}/daily_sales,
    start..end inclusive (range on the business_date string field)."""
    raise NotImplementedError


def read_catalog(client) -> tuple[list[BomLine], set[str]]:
    """From inventory_items, skipping is_deleted items:
    - BomLines for every bundle's `bundle_components` ({item_id, quantity})
    - the set of item ids that hold stock (item_type Product, any case).
    Compare item_type with models.item_kind."""
    raise NotImplementedError


def read_stock(client, branch_id: str) -> dict[str, tuple[float, float]]:
    """{item_id: (current_stock, reorder_level)} from
    branches/{branch_id}/branch_inventory (doc id = item id). Missing -> 0."""
    raise NotImplementedError
