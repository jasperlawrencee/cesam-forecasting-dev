"""Business-day helpers. All branches report in Philippine time.

Same rule as the POS's branch-sales function (functions/branch-sales/sync.js):
an order belongs to the Manila calendar day of its order_date.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

BUSINESS_TZ = ZoneInfo("Asia/Manila")


def business_date(ts: datetime, tz: ZoneInfo = BUSINESS_TZ) -> date:
    """Calendar date of a timestamp in the business time zone.

    Raises ValueError for naive datetimes (Firestore always returns aware ones).
    """
    if ts.tzinfo is None or ts.tzinfo.utcoffset(ts) is None:
        raise ValueError("order_date must be timezone-aware")
    return ts.astimezone(tz).date()


def day_bounds_utc(d: date, tz: ZoneInfo = BUSINESS_TZ) -> tuple[datetime, datetime]:
    """[start, end) of business day `d`, as UTC datetimes for Firestore queries."""
    start = datetime.combine(d, time.min, tzinfo=tz)
    end = start + timedelta(days=1)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def daily_sales_doc_id(d: date) -> str:
    """Doc id under branches/{branchId}/daily_sales."""
    return d.isoformat()


def check_branch_id(branch_id: str) -> str:
    """Reject ids that would break a Firestore path."""
    if not branch_id or "/" in branch_id:
        raise ValueError(f"invalid branch_id: {branch_id!r}")
    return branch_id
