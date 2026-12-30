# CeSam POS Forecasting: Dev Environment

This is the starter kit for the forecasting companion app described in
`ADR - Forecasting Companion App.md`. The tests define the expected behavior.
Your job is to implement the stubbed modules until every test passes.

Everything runs against the **Firebase Emulator Suite** under the `demo-cesam`
project. No real CeSam POS data is touched.

---

## 1. How sales data is stored in Firestore

This was checked against the real POS code (`cesam_pos` at `b39225d`). The
details are in `SCHEMA_FINDINGS.md`.

```
inventory_items/{itemId}                        name, item_type ("Product" | "Service" | "Bundle"),
                                                bundle_components: [{item_id, quantity, item_name}],
                                                is_deleted
branches/{branchId}                             branch_name, location, is_active
branches/{branchId}/branch_inventory/{itemId}   item_id, current_stock, reorder_level, branch_specific_price
branches/{branchId}/sales_orders/{orderId}      branch_id, customer_id, order_date, total_amount, balance,
                                                invoice_number, terms ("full" | "credit"), due_date,
                                                is_deleted, needs_review, review_reasons,
                                                items: [{id, item_id, item_name, quantity (int),
                                                         unit_price, unit_cost, note?, serial_numbers?}]
```

What this means for forecasting:

- **One sale is one document.** Its line items are an `items` array inside the
  order, and each branch keeps its own orders. A day's sales for a branch
  therefore take one query on `order_date`.
- **Counting rule** (the same as the POS Reports page and the `branch-sales`
  function): an order counts on its Manila `order_date`, credit sales count in
  full, and **voided orders (`is_deleted: true`) are left out**.
- **Firestore stores timestamps in UTC; the business runs on Manila time.**
  A sale at 00:15 in Manila has a UTC date of the previous day.
  `forecasting/dates.py` takes care of this. Always use it.
- **`item_type` is capitalized** ("Product"). The POS compares it ignoring
  case, so always go through `models.item_kind()`.
- **Bundles list their components on the item itself.** Services have no
  components, so they never use up stock.

The companion app writes only to its own collections, which the POS never
reads:

```
branches/{branchId}/daily_sales/{yyyy-MM-dd}
branches/{branchId}/forecast_items/{itemId}
branches/{branchId}/forecast_stock/{itemId}     (Phase 3)
```

---

## 2. Setup

Requirements: Python 3.12, Node 20+, Java 17+ (the Firestore emulator needs it).

```bash
npm i -g firebase-tools
cd functions
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
```

## 3. Running

```bash
cd functions

# Unit tests (no emulator needed). These are what you'll iterate on.
pytest tests/unit

# Integration tests: starts the emulator, runs, shuts it down
firebase emulators:exec --only firestore --project demo-cesam "pytest -m emulator"

# Full playground with UI at http://localhost:4000
firebase emulators:start --project demo-cesam
# in another terminal:
export FIRESTORE_EMULATOR_HOST=127.0.0.1:8080
python -m seed.seed_emulator --days 120
```

The seed loads two branches with about 120 days of sales. The catalog has
products, services (printing per page, repairs), a bundle with its components
embedded, and one deleted item. The sales have weekday patterns, a slight
upward trend, 15% credit sales, 2% voided orders, and some late-night orders
that cross the Manila/UTC date boundary. The seed script **refuses to run**
unless `FIRESTORE_EMULATOR_HOST` is set and the project starts with `demo-`.

---

## 4. Work order

The tests start red. Implement in this order:

| Phase | File | Tests |
|---|---|---|
| 1 | `forecasting/aggregate.py` | `tests/unit/test_aggregate.py` |
| 1 | `forecasting/firestore_io.py` (`order_from_doc` … `read_item_history`) | `tests/integration/test_emulator_pipeline.py` |
| 2 | `forecasting/forecast.py` | `tests/unit/test_forecast.py` |
| 3 | `forecasting/stock.py`, `firestore_io.read_catalog` / `read_stock` | `tests/unit/test_stock.py`, integration |

Already done, so leave these as they are: `models.py`, `dates.py` and `seed/`.

After the modules pass, `main.py` connects them to Cloud Functions:

- `on_sales_order_written` (`branches/{branchId}/sales_orders/{orderId}`)
  rebuilds the affected day or days. It rebuilds the whole day rather than add
  to it, so a trigger that fires twice does no harm. It also covers voids and
  backdated orders.
- `nightly_forecast` runs at 01:30 Manila time and writes
  `branches/{b}/forecast_items/{itemId}`. Phase 3 adds `forecast_stock`.

To try the trigger locally, run `firebase emulators:start`, seed the data,
then edit or void an order in the emulator UI and watch that branch's
`daily_sales` update.

---

## 5. Production checklist (not needed for local dev)

The real project is `cesam-pos-36ef9`. Its `firebase.json` and rules live in
the **POS repo**, which already has a Node Functions codebase, `branch-sales`.

**Indexes:** none needed. Every query is a single-field range inside one
branch's subcollection.

**Security rules** (merge into the POS repo's `firestore.rules`; don't replace them):

```
match /branches/{branchId}/daily_sales/{id}    { allow read: if isManagerOrOwner(); allow write: if false; }
match /branches/{branchId}/forecast_items/{id} { allow read: if isManagerOrOwner(); allow write: if false; }
match /branches/{branchId}/forecast_stock/{id} { allow read: if isManagerOrOwner(); allow write: if false; }
```

Cloud Functions use the Admin SDK and bypass rules, so client writes stay blocked.

**Other steps:**

- The project must be on the Blaze plan. It already runs scheduled functions,
  so check whether it is.
- Deploy with `firebase deploy --only functions:forecasting` so `branch-sales`
  is untouched.
- One-time backfill: loop `recompute_daily_sales` over every branch and day
  since the first sale.
