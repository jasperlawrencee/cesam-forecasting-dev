"""Cloud Functions entry points (thin glue; logic lives in `forecasting/`).

Codebase "forecasting" (Python). It sits next to the POS's existing
"branch-sales" codebase (Node) in the same Firebase project; deploy with
`firebase deploy --only functions:forecasting`.

Not covered by unit tests. Test it by running the Functions + Firestore
emulators and writing sales docs (see README).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from firebase_admin import firestore, initialize_app
from firebase_functions import firestore_fn, scheduler_fn
from google.cloud.firestore_v1.base_query import FieldFilter

from forecasting.dates import BUSINESS_TZ, business_date
from forecasting.firestore_io import read_item_history, recompute_daily_sales
from forecasting.forecast import forecast_item
from forecasting.models import BRANCHES, FORECAST_ITEMS, STATUS_OK

initialize_app()
REGION = "asia-southeast1"  # same region as branch-sales
HISTORY_DAYS = 16 * 7


def _order_day(order: dict | None) -> set[date]:
    if not order or "order_date" not in order:
        return set()
    return {business_date(order["order_date"])}


# ---- Phase 1: keep daily_sales current -------------------------------------

@firestore_fn.on_document_written(document="branches/{branchId}/sales_orders/{orderId}",
                                  region=REGION)
def on_sales_order_written(event: firestore_fn.Event) -> None:
    """Rebuild the affected day(s) when a sale is created, edited, voided or
    deleted. Both before and after are checked so a backdated order fixes
    its old day as well as its new one."""
    client = firestore.client()
    branch_id = event.params["branchId"]
    before = event.data.before.to_dict() if event.data.before is not None else None
    after = event.data.after.to_dict() if event.data.after is not None else None
    for day in _order_day(before) | _order_day(after):
        recompute_daily_sales(client, branch_id, day)


# ---- Phase 2: nightly item forecasts ----------------------------------------

@scheduler_fn.on_schedule(schedule="30 1 * * *", timezone=scheduler_fn.Timezone("Asia/Manila"),
                          region=REGION)
def nightly_forecast(event: scheduler_fn.ScheduledEvent) -> None:
    client = firestore.client()
    as_of = datetime.now(BUSINESS_TZ).date() - timedelta(days=1)
    now = datetime.now(timezone.utc)
    active = client.collection(BRANCHES).where(filter=FieldFilter("is_active", "==", True))
    for b in active.stream():
        hist = read_item_history(client, b.id, as_of - timedelta(days=HISTORY_DAYS - 1), as_of)
        out = b.reference.collection(FORECAST_ITEMS)
        batch, n = client.batch(), 0
        for item_id, h in hist.items():
            f = forecast_item(item_id, h, as_of)
            batch.set(out.document(item_id), {
                "status": f.status,
                "model_version": f.model_version,
                "as_of": as_of.isoformat(),
                "generated_at": now,
                "daily": [{"date": d.isoformat(), "quantity": q} for d, q in f.daily]
                if f.status == STATUS_OK else [],
            })
            n += 1
            if n % 400 == 0:
                batch.commit()
                batch = client.batch()
        batch.commit()
        # Phase 3: firestore_io.read_catalog + read_stock, stock.expand_usage over
        # each forecast day, then write branches/{b}/forecast_stock/{itemId}
        # with days_of_stock and reorder_date.
