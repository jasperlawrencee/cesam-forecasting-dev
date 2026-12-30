from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from forecasting.models import SalesOrder, SalesOrderItem

MNL = ZoneInfo("Asia/Manila")


def mnl(y, m, d, hh=10, mm=0) -> datetime:
    """A Manila wall-clock time, returned as UTC like Firestore does."""
    return datetime(y, m, d, hh, mm, tzinfo=MNL).astimezone(timezone.utc)


def line(item, qty, price=10.0, cost=6.0, lid="L") -> SalesOrderItem:
    return SalesOrderItem(lid, item, qty, price, cost)


def order(oid, *items, branch="BR-001", ts=None, total=0.0, balance=0.0, voided=False) -> SalesOrder:
    return SalesOrder(oid, branch, ts or mnl(2026, 12, 1), total, balance,
                      items=tuple(items), is_deleted=voided)


@pytest.fixture
def day():
    return date(2026, 12, 1)
