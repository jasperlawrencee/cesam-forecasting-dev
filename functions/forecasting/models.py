"""Data contracts shared by the aggregation, forecasting and stock modules.

These mirror how CeSam POS (cesam_pos, lib/data/models/models.dart) stores
data in Firestore. See SCHEMA_FINDINGS.md. This file is complete; change it
only if the POS schema changes.

Firestore layout (POS writes, companion app reads):

    inventory_items/{itemId}                      name, item_type, bundle_components[], is_deleted
    branches/{branchId}                           branch_name, location, is_active
    branches/{branchId}/branch_inventory/{itemId} item_id, current_stock, reorder_level
    branches/{branchId}/sales_orders/{orderId}    order_date, items[], is_deleted, ...

Companion app writes (POS never touches these):

    branches/{branchId}/daily_sales/{yyyy-MM-dd}
    branches/{branchId}/forecast_items/{itemId}
    branches/{branchId}/forecast_stock/{itemId}
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

# Collection names. Branch-scoped ones are subcollections of branches/{branchId}.
BRANCHES = "branches"
INVENTORY_ITEMS = "inventory_items"
SALES_ORDERS = "sales_orders"          # under a branch
BRANCH_INVENTORY = "branch_inventory"  # under a branch, doc id = item id
DAILY_SALES = "daily_sales"            # under a branch, doc id = yyyy-MM-dd
FORECAST_ITEMS = "forecast_items"      # under a branch, doc id = item id
FORECAST_STOCK = "forecast_stock"      # under a branch, doc id = item id

# The POS writes "Product" / "Service" / "Bundle" and compares them ignoring
# case. Always compare through item_kind().
KIND_PRODUCT = "product"
KIND_SERVICE = "service"
KIND_BUNDLE = "bundle"


def item_kind(item_type: Optional[str]) -> str:
    """Normalized item type: 'product', 'service', 'bundle' (or '' if missing)."""
    return (item_type or "").strip().lower()


@dataclass(frozen=True)
class SalesOrderItem:
    """One entry of a sales order's `items` array."""
    id: str
    item_id: str
    quantity: int
    unit_price: float
    unit_cost: float = 0.0
    item_name: str = ""


@dataclass(frozen=True)
class SalesOrder:
    id: str
    branch_id: str
    order_date: datetime  # must be timezone-aware
    total_amount: float
    balance: float = 0.0
    items: tuple[SalesOrderItem, ...] = ()
    is_deleted: bool = False  # voided
    customer_id: Optional[str] = None
    invoice_number: Optional[str] = None
    terms: Optional[str] = None  # "full" | "credit"
    due_date: Optional[datetime] = None


@dataclass(frozen=True)
class BomLine:
    """One component of a bundle (from inventory_items.bundle_components)."""
    bundle_item_id: str
    component_item_id: str
    quantity: float


@dataclass(frozen=True)
class DailyItemTotal:
    item_id: str
    quantity: float
    revenue: float
    cost: float


@dataclass
class DailySales:
    branch_id: str
    business_date: date
    order_count: int = 0
    items: dict[str, DailyItemTotal] = field(default_factory=dict)


@dataclass(frozen=True)
class ItemForecast:
    item_id: str
    status: str  # "ok" | "insufficient_data"
    model_version: str
    daily: list[tuple[date, float]]  # empty when status != "ok"


STATUS_OK = "ok"
STATUS_INSUFFICIENT = "insufficient_data"
