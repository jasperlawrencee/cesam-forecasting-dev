"""PHASE 3 — turn item forecasts into stock usage and reorder dates.

Tests: tests/unit/test_stock.py
"""
from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

from .models import BomLine


def build_bom(lines: Iterable[BomLine]) -> dict[str, list[tuple[str, float]]]:
    """{bundle_or_service_id: [(component_id, qty_per_unit), ...]} in input order.
    ValueError if any quantity <= 0."""
    raise NotImplementedError


def expand_usage(
    item_qty: dict[str, float],
    bom: dict[str, list[tuple[str, float]]],
    stocked_item_ids: set[str],
) -> dict[str, float]:
    """Stock consumed when `item_qty` is sold.

    - An item with a BOM consumes its components (recursively), not itself.
    - An item without a BOM consumes itself only if it is in stocked_item_ids
      (services have no components in the POS, so they consume nothing).
    - Usage from several sources adds up. Round to 4 dp.
    - ValueError mentioning "cycle" if the BOM loops.
    """
    raise NotImplementedError


def days_of_stock(current_stock: float, daily_usage: list[float]) -> Optional[float]:
    """Days until stock reaches 0, fractional within the day it runs out
    (25 stock at 10/day -> 2.5). 0.0 if already <= 0. None if it lasts past
    the forecast horizon. Round to 2 dp."""
    raise NotImplementedError


def reorder_date(
    as_of: date,
    current_stock: float,
    reorder_level: float,
    daily_usage: list[float],
    lead_time_days: int = 0,
) -> Optional[date]:
    """daily_usage[0] is as_of + 1 day. Return the first day projected stock is
    <= reorder_level, minus lead_time_days, but never before as_of. Return as_of
    if already at/below the level, None if not reached within the horizon."""
    raise NotImplementedError
