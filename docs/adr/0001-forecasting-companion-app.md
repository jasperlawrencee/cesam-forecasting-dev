# ADR: Sales Forecasting as a Separate Companion App

- **Status:** Proposed
- **Date:** 2026-12-12 (output paths updated 2026-12-30 after checking the real POS schema; see `SCHEMA_FINDINGS.md`)
- **Scope:** Windows desktop release (multi-branch, Firebase). Applies to every business type CeSam POS serves, both retail stores and service businesses.

## Context

Branch owners want to see expected demand for the products and services they sell, how much stock that demand will use up, and when they need to reorder. CeSam POS (Windows) keeps sales, inventory and bundle/BOM data in Firestore.

A forecast only needs to *read* history. It does not belong in the POS transaction flow. Running heavy work inside the Windows client is also risky: the native Firebase C++ SDK on Windows has already caused crashes with concurrent transactions, persistent `.snapshots()` listeners and `authStateChanges` streams.

Forecasting needs real statistics libraries for seasonality and smoothing, and Dart has no mature options for this.

## Decision

Build forecasting as a **separate companion app** with three parts:

1. **Daily sales aggregates (a small addition to the existing backend)**
   - A Firestore-triggered Cloud Function on `branches/{branchId}/sales_orders/{orderId}` keeps `branches/{branchId}/daily_sales/{yyyy-MM-dd}` docs up to date with per-item quantity and revenue totals whenever a sale is written, edited or voided. Voided orders (`is_deleted`) are left out, the same rule the POS Reports page and its `branch-sales` function use. "Item" covers products, services and bundles.
   - The POS client code does not change.

2. **Forecasting engine: Python Cloud Function (2nd gen), run nightly by Cloud Scheduler**
   - Libraries: pandas and statsmodels. Start with moving averages plus day-of-week patterns, then move to Holt-Winters once there are about 6 months of data. Prophet is an option later.
   - Reads `daily_sales`, current stock levels and bundle/BOM definitions through the Admin SDK.
   - Writes results to:
     - `branches/{branchId}/forecast_items/{itemId}`: expected units sold (products) or availed (services) per day for the next 7–14 days
     - `branches/{branchId}/forecast_stock/{itemId}`: expected stock usage, combining direct sales of the item and its use as a component of bundles (`inventory_items.bundle_components`), plus days of stock left and a suggested reorder date
   - Every result stores `generatedAt` and `modelVersion`.

3. **Dashboard: Flutter web on Firebase Hosting**
   - Read-only. Owners and managers sign in with their existing Firebase Auth accounts.
   - Reuses the team's Flutter, BLoC and go_router patterns and the shared data models.
   - Uses the Firebase JS SDK, so the native Windows SDK problems do not apply.
   - Opens in any browser, including on phones, with nothing to install.

## Alternatives Considered

| Option | Why rejected |
|---|---|
| Forecasting screen inside the POS | Adds load and risk to the transaction client, brings back the Windows Firebase SDK problems, and puts owner analytics in the same app as cashier workflows. |
| Separate Flutter Windows desktop app | Has the same native SDK problems, and adds a second installer, release pipeline and VC++ redistributable to maintain. |
| Forecasting written in Dart (client-side) | The statistics would have to be written by hand and recomputed on every page load. |
| BigQuery export + Looker Studio | Powerful, but too much setup for a small team, and hard to brand or tailor for each client. |
| Forecasting directly over raw sales docs | Firestore read costs would grow with the whole sales history every night. Aggregates keep it to about one small doc per branch per day. |

## Consequences

**Positive**
- The POS stays untouched and stable. If forecasting fails, sales are not affected.
- Running cost stays low: one nightly job plus cheap aggregate reads.
- Owners can check forecasts from anywhere, and nothing has to be deployed to branch PCs.
- Stock forecasts build on the existing bundle/BOM feature, so component definitions are not duplicated.
- One design covers products, services and bundles. Services have no components in the POS, so they are forecast for demand but use no stock.

**Negative / trade-offs**
- Needs the Firebase **Blaze** (pay-as-you-go) plan for Cloud Scheduler and functions.
- Adds a second language, Python, to the codebase.
- Forecasts become useful only after about 8–12 weeks of clean sales per branch. Until then the dashboard should say "not enough data" rather than show misleading numbers.
- Aggregates need a one-time backfill from existing sales history.
- Firestore security rules must let dashboard users read each branch's `daily_sales`, `forecast_items` and `forecast_stock` and nothing more. They get no write access.

## Rollout Phases

1. **Aggregates:** the trigger function, plus a one-time backfill script for historical sales.
2. **Item forecasts:** the nightly Python job (moving average plus weekday pattern), and a basic dashboard with per-branch demand charts for products and services.
3. **Stock forecasts and reorder alerts:** BOM expansion, days of stock remaining, and reorder dates.
4. **Model upgrade:** Holt-Winters or Prophet, holiday and seasonal-event handling, and accuracy tracking that compares forecasts with actual sales.
