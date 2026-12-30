# Schema check: kit assumptions vs the real POS (cesam_pos @ b39225d, 2026-12-29)

Checked against `lib/data/sources/firestore_source.dart`, `lib/data/models/models.dart`,
`lib/data/repositories/sales_repository_impl.dart` and `functions/branch-sales/`.

| # | Kit assumption | Real POS | Verdict |
|---|---|---|---|
| A1 | `sales_order_items` is a top-level collection | No such collection. Line items are an **`items` array inside each order doc**. Orders live at **`branches/{branchId}/sales_orders/{orderId}`** (subcollection) | WRONG |
| A2 | `order_date` is a Timestamp | Timestamp | OK |
| A3 | Numbers; quantity may be fractional | `quantity` is an **int**; `unit_price`, `unit_cost`, `total_amount`, `balance` are num | PARTLY (no fractional qty) |
| A4 | BOM in a `bundle_components` collection | **`bundle_components` array on the `inventory_items` doc**: `[{item_id, quantity (int), item_name?}]`. Only bundles have one; services have no supplies list | WRONG |
| A5 | `item_type` ∈ product/service/bundle | `"Product"` / `"Service"` / `"Bundle"`, compared **case-insensitively** | CASE DIFFERS |
| A6 | `branch_inventory` doc ID `{branchId}_{itemId}` | Subcollection **`branches/{branchId}/branch_inventory`** | WRONG |
| A7 | No voids/refunds | **Voids exist: `is_deleted: true` on the order.** Must be excluded (same rule as `branch-sales` and the Reports page) | WRONG |
| A8 | Order + lines written together | Moot: one document per sale | N/A |

## Other things found

- Order fields also include `needs_review`, `review_reasons`, `serials_pending`, `terms` = `"full"` / `"credit"`.
  Line items carry `id`, `item_name`, `note`, `serial_numbers`, `component_serials`.
- Inventory items can be soft-deleted (`is_deleted: true`).
- There is already a Functions codebase **`branch-sales`** (Node 22, region `asia-southeast1`) in the POS's
  `firebase.json`. It computes per-branch daily totals for Notion using the same rules
  (Manila day, credit counts, voids excluded). The Python `forecasting` codebase can live next to it
  in the same Firebase project; deploy each with `--only functions:<codebase>`.
- Firebase project: `cesam-pos-36ef9`.

## What this changes in the kit

1. One trigger instead of two: `branches/{branchId}/sales_orders/{orderId}` (written). No line-item trigger,
   no `order_id in [...]` chunking.
2. `fetch_day` becomes a single query on the branch's `sales_orders` by `order_date` (single-field index; no composite index).
3. Aggregation must skip `is_deleted` orders.
4. BOM is read from `inventory_items.bundle_components`; only bundles expand.
5. Seed data and tests need the new paths, field names, item_type casing, voided orders and int quantities.
6. Outputs are stored per branch to match the POS's layout (decided 2026-12-30):
   `branches/{branchId}/daily_sales/{yyyy-MM-dd}`, `branches/{branchId}/forecast_items/{itemId}`,
   `branches/{branchId}/forecast_stock/{itemId}`. The kit has been updated to all of the above.
