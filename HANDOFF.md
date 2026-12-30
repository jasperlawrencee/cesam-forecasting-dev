# Handoff: CeSam POS Forecasting Companion App

**For:** Claude Code
**From:** planning session in claude.ai (2026-12-12)
**Owner:** Jasper (developer and technical lead)

---

## 1. What this is

CeSam POS (also called **FinDesk**) is a Flutter point-of-sale app built for
retail stores and service businesses in general. It uses BLoC and go_router,
and its backend is Firebase (Firestore and Auth). The main deployment is the
Windows desktop app running across several branches.

We're adding **sales forecasting as a separate companion app**. It covers only
the **Windows desktop release**. The cafe Android terminal is out of scope.

> Keep all naming and docs generic: products, services, stock items, bundles.
> Don't use cafe terms such as menu, ingredients or recipes. Those belong only
> to the separate cafe Android branch.

## 2. Decisions already made (don't revisit without asking Jasper)

These come from `ADR - Forecasting Companion App.md`, which is in the
claude.ai project and should be copied into `docs/adr/`.

| Area | Decision |
|---|---|
| Architecture | Separate companion app. The POS client is **not modified**, and nothing runs on branch PCs. |
| Aggregation | A Firestore trigger on `branches/{branchId}/sales_orders/{orderId}` keeps `branches/{branchId}/daily_sales/{yyyy-MM-dd}` up to date, rebuilding the whole day each time so a repeated trigger does no harm. Voided orders are excluded. |
| Forecast engine | Python Cloud Functions (2nd gen), run nightly by Cloud Scheduler at 01:30 Asia/Manila, region `asia-southeast1`. |
| Model | Phase 2 uses a same-weekday moving average (`weekday-ma-v1`). Holt-Winters or Prophet come only in Phase 4. |
| Output | `branches/{branchId}/forecast_items/{itemId}` and `branches/{branchId}/forecast_stock/{itemId}` (under each branch, like the POS's own data) |
| Dashboard | Flutter web on Firebase Hosting, read-only, owners and managers only, using the Firebase **JS SDK**. A Windows desktop build was rejected because of the native C++ SDK crashes. |
| Timezone | All business days are **Asia/Manila**. Firestore timestamps are UTC, so always convert with `forecasting/dates.py`. |
| Rejected | A forecasting screen inside the POS, a Flutter Windows companion app, statistics written in Dart, BigQuery with Looker Studio, and reading raw sales on every run. |

## 3. Current state

There is a dev kit, `cesam-forecasting-dev/`, delivered as a zip. Its README
is in the claude.ai project as `Forecasting Dev Environment README.md`.

```
cesam-forecasting-dev/
├── firebase.json            # emulators (firestore 8080, functions 5001, auth 9099, ui 4000); functions codebase "forecasting"
├── .firebaserc              # default project = demo-cesam (emulator only)
└── functions/
    ├── main.py              # Cloud Functions glue: 2 Firestore triggers + nightly_forecast (UNTESTED)
    ├── forecasting/
    │   ├── models.py        # DONE: data contracts + collection names
    │   ├── dates.py         # DONE: Manila business-day helpers
    │   ├── aggregate.py     # STUB: Phase 1
    │   ├── firestore_io.py  # STUB: Phase 1–2
    │   ├── forecast.py      # STUB: Phase 2
    │   └── stock.py         # STUB: Phase 3
    ├── seed/                # DONE: deterministic fake data + emulator loader (refuses non-emulator / non-demo- projects)
    └── tests/
        ├── unit/            # 68 tests
        └── integration/     # 5 tests, marker `emulator`, skipped unless FIRESTORE_EMULATOR_HOST is set
```

**Test status:** against the stubs, 25 unit tests pass (dates and seed) and the rest fail
or error with `NotImplementedError`; the 8 integration tests skip without the emulator. That is expected. The stubs' docstrings
are the spec.

**What has been checked:** a reference implementation passed all 75 unit
tests. The 8 integration tests passed only against an in-memory fake, because
the real Firestore emulator couldn't be downloaded in the planning
environment. **Run them against the real emulator first.** The reference
implementation isn't in the kit, so implement from the tests.

## 4. Schema check: DONE (2026-12-30)

The kit's original schema guesses were checked against the real POS code
(`cesam_pos` at `b39225d`) and five were wrong. The kit has been updated to
match. Read **`SCHEMA_FINDINGS.md`** for the details. In short:

- Orders live at `branches/{branchId}/sales_orders`, with line items in an
  embedded `items` array. There is no `sales_order_items` collection.
- Voided orders are `is_deleted: true` and must be excluded.
- Bundle components are embedded in `inventory_items.bundle_components`.
  Services have none.
- `item_type` is "Product" / "Service" / "Bundle" (compare with `models.item_kind`).
- Quantities are whole numbers.
- The POS's Firebase project (`cesam-pos-36ef9`) already has a Node
  Functions codebase, `branch-sales`, with the same counting rules.

If the POS schema changes later, update `models.py`, `seed/generate.py` and
the tests first.

## 5. Work order

1. Read `SCHEMA_FINDINGS.md`. Run the unit tests (expect red), then `firebase emulators:exec --only firestore --project demo-cesam "pytest -m emulator"`.
2. **Phase 1:** `aggregate.py`, then `firestore_io.py`. Both unit and integration tests must be green.
3. Test the `main.py` trigger in the emulator: seed the data, edit or void an order in the UI, and confirm that the branch's `daily_sales` updates.
4. **Phase 2:** `forecast.py`. Then run `nightly_forecast` in the emulator and inspect the `forecasts/` output.
5. **Phase 3:** `stock.py` and `firestore_io.read_catalog` / `read_stock`, plus the `forecast_stock` writer in `main.py` (marked with a TODO).
6. Write a backfill script that loops `recompute_daily_sales` over every branch and day.
7. **Dashboard:** create a new Flutter web project that reuses the POS's BLoC and go_router conventions and shared models where that's practical.

## 6. Guardrails

- **Never** point the seed script or tests at a real project. The default stays `demo-cesam`.
- Don't commit a `firestore.rules` or `firestore.indexes.json` that would
  **replace** the POS's own files. Merge the snippets in README §5 into the
  main app's files instead.
- Deploy only with `firebase deploy --only functions:forecasting`.
- Don't modify the POS client. If something seems to require it, stop and ask Jasper.
- When test behavior and a docstring disagree, the tests win. If a test looks
  wrong, flag it; don't quietly change it.
- Python 3.12 runtime. Add pandas and statsmodels only when Phase 4 starts.

## 7. Known risks

- Production needs the **Blaze plan**. The project already runs scheduled
  `branch-sales` functions, so it probably is on Blaze, but confirm it.
- Editing an order's date (backdating) moves it between days. The trigger
  rebuilds both the old and the new day; test this in the emulator.
- Forecasts need about 8 weeks of history per item. Before that the status is
  `insufficient_data`, and the dashboard must show that instead of numbers.
- No composite indexes are needed: every query is a single-field range inside
  one branch's subcollection.

## 8. Reference docs (in the claude.ai "CeSam POS" project)

- `ADR - Forecasting Companion App.md`: the decision, alternatives and rollout phases
- `Forecasting Dev Environment README.md`: setup, schema notes, assumptions, production checklist
- `CeSam PoS Class Diagram.mmd` / `CeSam PoS Flowchart.mmd`: data model and app flows
