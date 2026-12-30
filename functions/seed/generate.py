"""Deterministic fake CeSam POS data for the emulator and tests.

Shapes follow the real POS (cesam_pos lib/data/models/models.dart):
orders live under branches/{branchId}/sales_orders with an `items` array,
bundles carry `bundle_components`, item_type is "Product"/"Service"/"Bundle".
Same seed = same data, so tests can rely on exact values.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Manila")

Doc = tuple[str, dict[str, Any]]

BRANCHES = [
    ("BR-001", "Main Branch", "Cebu City"),
    ("BR-002", "North Branch", "Mandaue City"),
]

# id, name, item_type, price, unit cost, base daily demand
CATALOG = [
    ("PRD-PAPER-REAM", "Bond Paper A4 (ream)", "Product", 280.0, 210.0, 6),
    ("PRD-INK-BLK", "Printer Ink Black", "Product", 350.0, 240.0, 2),
    ("PRD-USB-32", "USB Flash Drive 32GB", "Product", 390.0, 260.0, 1.5),
    ("PRD-PEN", "Ballpen", "Product", 12.0, 7.0, 10),
    ("PRD-NOTEBOOK", "Notebook 80 leaves", "Product", 45.0, 28.0, 8),
    ("SRV-PRINT-PG", "Printing per page", "Service", 5.0, 0.0, 150),
    ("SRV-REPAIR", "Device Repair", "Service", 800.0, 0.0, 0.8),
    ("BND-SCHOOL-KIT", "School Kit Bundle", "Bundle", 160.0, 0.0, 2),
]

# Embedded on the bundle's inventory_items doc, as the POS stores it.
BUNDLE_COMPONENTS = {
    "BND-SCHOOL-KIT": [("PRD-NOTEBOOK", 3), ("PRD-PEN", 2)],
}

STOCKED = {c[0] for c in CATALOG if c[2] == "Product"}

# Monday=0 ... Sunday=6
WEEKDAY_FACTOR = [1.0, 0.9, 0.95, 1.0, 1.15, 1.6, 0.4]
BRANCH_FACTOR = {"BR-001": 1.0, "BR-002": 0.6}
VOID_RATE = 0.02
CREDIT_RATE = 0.15


def orders_path(branch_id: str) -> str:
    return f"branches/{branch_id}/sales_orders"


def inventory_path(branch_id: str) -> str:
    return f"branches/{branch_id}/branch_inventory"


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, lam ** 0.5)))
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def generate_dataset(start: date, days: int, seed: int = 42) -> dict[str, list[Doc]]:
    """Return {collection_path: [(doc_id, data), ...]}.

    Paths: "branches", "inventory_items", "customers",
    "branches/{id}/branch_inventory", "branches/{id}/sales_orders".
    """
    rng = random.Random(seed)
    out: dict[str, list[Doc]] = {"branches": [], "inventory_items": [], "customers": []}
    for bid, name, loc in BRANCHES:
        out["branches"].append((bid, {"branch_name": name, "location": loc, "is_active": True}))
        out[inventory_path(bid)] = []
        out[orders_path(bid)] = []
    names = {c[0]: c[1] for c in CATALOG}
    for iid, name, itype, price, cost, _ in CATALOG:
        doc: dict[str, Any] = {
            "name": name, "item_type": itype,
            "income_account": "Service Income" if itype == "Service" else "Sales",
        }
        if iid in BUNDLE_COMPONENTS:
            doc["bundle_components"] = [
                {"item_id": c, "quantity": q, "item_name": names[c]} for c, q in BUNDLE_COMPONENTS[iid]
            ]
        out["inventory_items"].append((iid, doc))
    # A deleted product: must be ignored by read_catalog.
    out["inventory_items"].append(("PRD-OLD-CABLE", {
        "name": "Old Cable", "item_type": "Product", "is_deleted": True}))
    for bid, *_ in BRANCHES:
        for iid, _, itype, price, *_ in CATALOG:
            if itype == "Bundle":
                continue
            out[inventory_path(bid)].append((iid, {
                "item_id": iid,
                "current_stock": rng.randint(20, 120) if iid in STOCKED else 0,
                "reorder_level": 15 if iid in STOCKED else 0,
                "branch_specific_price": price,
            }))
    for n in range(1, 21):
        out["customers"].append((f"CUS-{n:03d}", {
            "customer_name": f"Customer {n}", "contact_number": f"0917{n:07d}",
        }))

    prices = {c[0]: (c[3], c[4]) for c in CATALOG}
    order_no = 0
    for d_i in range(days):
        day = start + timedelta(days=d_i)
        trend = 1 + 0.002 * d_i
        for bid, *_ in BRANCHES:
            lines: list[tuple[str, int]] = []
            for iid, _, _, _, _, base in CATALOG:
                lam = base * WEEKDAY_FACTOR[day.weekday()] * BRANCH_FACTOR[bid] * trend
                q = _poisson(rng, lam)
                if iid == "SRV-PRINT-PG":  # printing comes in jobs of several pages
                    while q > 0:
                        job = min(q, rng.randint(5, 40))
                        lines.append((iid, job))
                        q -= job
                else:
                    lines.extend((iid, 1) for _ in range(q))
            rng.shuffle(lines)
            while lines:
                take = rng.randint(1, 3)
                basket, lines = lines[:take], lines[take:]
                merged: dict[str, int] = {}
                for iid, q in basket:
                    merged[iid] = merged.get(iid, 0) + q
                order_no += 1
                oid = f"SO-{order_no:06d}"
                # ~3% late-night orders to exercise the Manila-vs-UTC boundary
                # (00:xx PH is 16:xx UTC on the previous day).
                if rng.random() < 0.03:
                    t = time(rng.choice([0, 23]), rng.randint(0, 59))
                else:
                    t = time(rng.randint(8, 19), rng.randint(0, 59))
                ts = datetime.combine(day, t, tzinfo=TZ).astimezone(timezone.utc)
                items, total = [], 0.0
                for k, (iid, q) in enumerate(sorted(merged.items()), 1):
                    price, cost = prices[iid]
                    total += price * q
                    items.append({"id": f"{oid}-L{k}", "item_id": iid, "item_name": names[iid],
                                  "quantity": q, "unit_price": price, "unit_cost": cost})
                credit = rng.random() < CREDIT_RATE
                doc = {
                    "branch_id": bid,
                    "customer_id": f"CUS-{rng.randint(1, 20):03d}",
                    "order_date": ts,
                    "total_amount": round(total, 2),
                    "balance": round(total, 2) if credit else 0.0,
                    "invoice_number": f"INV-{order_no:06d}",
                    "terms": "credit" if credit else "full",
                    "due_date": ts + timedelta(days=30) if credit else None,
                    "items": items,
                }
                if rng.random() < VOID_RATE:
                    doc["is_deleted"] = True
                out[orders_path(bid)].append((oid, doc))
    return out
