"""PHASE 1 — build one `daily_sales` document from a day's sales orders.

Tests: tests/unit/test_aggregate.py
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Iterable

from .models import DailySales, SalesOrder


def build_daily_sales(branch_id: str, day: date, orders: Iterable[SalesOrder]) -> DailySales:
    """Aggregate per-item totals for one branch on one Manila business day.

    Same counting rule as the POS's Reports page and branch-sales function:
    - Only orders for `branch_id` whose order_date falls on `day` in
      Asia/Manila time (use dates.business_date).
    - Voided orders (is_deleted=True) are left out completely, including
      from order_count.
    - Credit sales count the same as paid sales.
    - Line items come from each order's `items`. Lines with quantity <= 0
      are ignored.
    - revenue = qty * unit_price, cost = qty * unit_cost, both rounded to
      2 decimal places.
    - order_count = number of counted orders.
    - Pure function: same input, same output.
    """
    raise NotImplementedError


def to_firestore(ds: DailySales, now: datetime | None = None) -> dict[str, Any]:
    """Serialize for `branches/{branch_id}/daily_sales/{yyyy-MM-dd}`.

    Shape:
        {"branch_id", "business_date": "YYYY-MM-DD" (string),
         "order_count", "items": {item_id: {"quantity", "revenue", "cost"}},
         "updated_at": now or current UTC time}
    """
    raise NotImplementedError


def from_firestore(data: dict[str, Any]) -> DailySales:
    """Inverse of to_firestore (ignores updated_at)."""
    raise NotImplementedError
