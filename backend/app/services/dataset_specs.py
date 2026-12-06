"""Authoritative dataset specifications matching ORM models and sample CSVs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.models import (
    Branch,
    Complaint,
    Inventory,
    Product,
    Replacement,
    Sale,
    SaleItem,
    Wastage,
)


@dataclass(frozen=True)
class ForeignKeySpec:
    """Foreign key relationship checked against parent tables."""

    column: str
    target_model: type[Any]
    target_column: str
    target_table: str
    required: bool = True


@dataclass(frozen=True)
class ColumnSpec:
    """Validation and typing specification for a single column."""

    name: str
    dtype: str  # "str" | "int" | "decimal" | "bool" | "date" | "datetime"
    required: bool = True
    max_length: int | None = None
    min_value: float | None = None
    max_value: float | None = None
    strictly_positive: bool = False
    canonical_values: dict[str, str] | None = None
    check_outliers: bool = False


@dataclass(frozen=True)
class DatasetSpec:
    """Full schema and ingestion metadata for a business entity table."""

    name: str
    model: type[Any]
    primary_key: str
    upload_order: int
    description: str
    dependencies: list[str]
    columns: list[ColumnSpec]
    foreign_keys: list[ForeignKeySpec] = field(default_factory=list)
    unique_columns: list[str] = field(default_factory=list)

    @property
    def expected_columns(self) -> list[str]:
        return [col.name for col in self.columns]

    @property
    def required_columns(self) -> list[str]:
        return [col.name for col in self.columns if col.required]

    @property
    def column_map(self) -> dict[str, ColumnSpec]:
        return {col.name: col for col in self.columns}


def _canon(values: list[str]) -> dict[str, str]:
    """Build case-insensitive canonical lookup mapping."""
    return {v.casefold(): v for v in values}


DATASET_SPECS: dict[str, DatasetSpec] = {
    "branches": DatasetSpec(
        name="branches",
        model=Branch,
        primary_key="branch_id",
        upload_order=1,
        description="Physical Indian supermarket store branches across Mumbai, Pune, Delhi, and Bengaluru.",
        dependencies=[],
        columns=[
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("branch_name", "str", required=True, max_length=120),
            ColumnSpec(
                "city",
                "str",
                required=True,
                max_length=64,
                canonical_values=_canon(["Mumbai", "Pune", "Delhi", "Bengaluru"]),
            ),
            ColumnSpec(
                "region",
                "str",
                required=True,
                max_length=64,
                canonical_values=_canon(["West", "North", "South", "East"]),
            ),
            ColumnSpec(
                "store_format",
                "str",
                required=True,
                max_length=40,
                canonical_values=_canon(["Hypermarket", "Supermarket", "Express"]),
            ),
            ColumnSpec(
                "floor_area_sqft",
                "int",
                required=True,
                min_value=1,
                strictly_positive=True,
                check_outliers=True,
            ),
            ColumnSpec("opening_date", "date", required=True),
            ColumnSpec("manager_name", "str", required=False, max_length=100),
            ColumnSpec("is_active", "bool", required=True),
        ],
    ),
    "products": DatasetSpec(
        name="products",
        model=Product,
        primary_key="product_id",
        upload_order=2,
        description="Master SKU catalog with baseline COGS, selling price, GST rate, and perishability.",
        dependencies=[],
        unique_columns=["sku"],
        columns=[
            ColumnSpec("product_id", "str", required=True, max_length=32),
            ColumnSpec("sku", "str", required=True, max_length=64),
            ColumnSpec("product_name", "str", required=True, max_length=180),
            ColumnSpec(
                "category",
                "str",
                required=True,
                max_length=80,
                canonical_values=_canon(
                    [
                        "Dairy & Eggs",
                        "Fresh Produce",
                        "Staples & Grains",
                        "Beverages",
                        "Snacks & Packaged",
                        "Bakery",
                        "Personal Care",
                        "Household & Cleaning",
                    ]
                ),
            ),
            ColumnSpec("sub_category", "str", required=False, max_length=80),
            ColumnSpec("brand", "str", required=True, max_length=80),
            ColumnSpec(
                "unit_of_measure",
                "str",
                required=True,
                max_length=24,
                canonical_values=_canon(["kg", "litre", "pack", "piece", "bottle"]),
            ),
            ColumnSpec("cost_price", "decimal", required=True, min_value=0),
            ColumnSpec(
                "selling_price",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec("gst_rate", "decimal", required=True, min_value=0, max_value=100),
            ColumnSpec("is_perishable", "bool", required=True),
            ColumnSpec("shelf_life_days", "int", required=False, min_value=1),
        ],
    ),
    "sales": DatasetSpec(
        name="sales",
        model=Sale,
        primary_key="sale_id",
        upload_order=3,
        description="POS transaction basket headers with payment method, discounts, and net revenue.",
        dependencies=["branches"],
        foreign_keys=[
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True)
        ],
        columns=[
            ColumnSpec("sale_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("sale_timestamp", "datetime", required=True),
            ColumnSpec(
                "payment_method",
                "str",
                required=True,
                max_length=32,
                canonical_values=_canon(["UPI", "Card", "Cash", "Wallet"]),
            ),
            ColumnSpec(
                "customer_segment",
                "str",
                required=False,
                max_length=32,
                canonical_values=_canon(["Regular", "Loyalty", "Walk-in", "Bulk"]),
            ),
            ColumnSpec("gross_amount", "decimal", required=True, min_value=0),
            ColumnSpec("discount_amount", "decimal", required=True, min_value=0),
            ColumnSpec(
                "net_amount",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec("total_items", "int", required=True, min_value=0),
        ],
    ),
    "sale_items": DatasetSpec(
        name="sale_items",
        model=SaleItem,
        primary_key="sale_item_id",
        upload_order=4,
        description="Line-item POS sales carrying unit price, unit COGS, discounts, and net revenue.",
        dependencies=["branches", "products", "sales"],
        foreign_keys=[
            ForeignKeySpec("sale_id", Sale, "sale_id", "sales", required=True),
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True),
            ForeignKeySpec(
                "product_id", Product, "product_id", "products", required=True
            ),
        ],
        columns=[
            ColumnSpec("sale_item_id", "str", required=True, max_length=36),
            ColumnSpec("sale_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("product_id", "str", required=True, max_length=32),
            ColumnSpec("sale_date", "date", required=True),
            ColumnSpec(
                "quantity",
                "decimal",
                required=True,
                min_value=0.001,
                strictly_positive=True,
                check_outliers=True,
            ),
            ColumnSpec("unit_price", "decimal", required=True, min_value=0),
            ColumnSpec("unit_cost", "decimal", required=True, min_value=0),
            ColumnSpec("discount_amount", "decimal", required=True, min_value=0),
            ColumnSpec(
                "net_revenue",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec("cogs", "decimal", required=True, min_value=0),
        ],
    ),
    "inventory": DatasetSpec(
        name="inventory",
        model=Inventory,
        primary_key="inventory_id",
        upload_order=5,
        description="Periodic branch-product stock ledger snapshots and reorder thresholds.",
        dependencies=["branches", "products"],
        foreign_keys=[
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True),
            ForeignKeySpec(
                "product_id", Product, "product_id", "products", required=True
            ),
        ],
        columns=[
            ColumnSpec("inventory_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("product_id", "str", required=True, max_length=32),
            ColumnSpec("snapshot_date", "date", required=True),
            ColumnSpec("opening_stock", "decimal", required=True, min_value=0),
            ColumnSpec("received_qty", "decimal", required=True, min_value=0),
            ColumnSpec("sold_qty", "decimal", required=True, min_value=0),
            ColumnSpec("wasted_qty", "decimal", required=True, min_value=0),
            ColumnSpec("closing_stock", "decimal", required=True, min_value=0),
            ColumnSpec("reorder_level", "decimal", required=True, min_value=0),
            ColumnSpec(
                "stock_value",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
        ],
    ),
    "wastage": DatasetSpec(
        name="wastage",
        model=Wastage,
        primary_key="wastage_id",
        upload_order=6,
        description="Shrinkage, expiry, spoilage, and handling loss events valued at unit cost.",
        dependencies=["branches", "products"],
        foreign_keys=[
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True),
            ForeignKeySpec(
                "product_id", Product, "product_id", "products", required=True
            ),
        ],
        columns=[
            ColumnSpec("wastage_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("product_id", "str", required=True, max_length=32),
            ColumnSpec("wastage_date", "date", required=True),
            ColumnSpec(
                "quantity_wasted",
                "decimal",
                required=True,
                min_value=0.001,
                strictly_positive=True,
                check_outliers=True,
            ),
            ColumnSpec("unit_cost", "decimal", required=True, min_value=0),
            ColumnSpec(
                "wastage_value",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec(
                "reason",
                "str",
                required=True,
                max_length=64,
                canonical_values=_canon(
                    [
                        "Expired",
                        "Damaged",
                        "Spoilage",
                        "Handling Loss",
                        "Quality Rejection",
                    ]
                ),
            ),
            ColumnSpec("recorded_by", "str", required=False, max_length=100),
        ],
    ),
    "complaints": DatasetSpec(
        name="complaints",
        model=Complaint,
        primary_key="complaint_id",
        upload_order=7,
        description="Customer complaint tickets linked to branches and optionally to products and sales.",
        dependencies=["branches", "products", "sales"],
        foreign_keys=[
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True),
            ForeignKeySpec(
                "product_id", Product, "product_id", "products", required=False
            ),
            ForeignKeySpec("sale_id", Sale, "sale_id", "sales", required=False),
        ],
        columns=[
            ColumnSpec("complaint_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("product_id", "str", required=False, max_length=32),
            ColumnSpec("sale_id", "str", required=False, max_length=36),
            ColumnSpec("complaint_date", "date", required=True),
            ColumnSpec(
                "issue_category",
                "str",
                required=True,
                max_length=64,
                canonical_values=_canon(
                    [
                        "Expired Item",
                        "Damaged Packaging",
                        "Billing Discrepancy",
                        "Missing Item",
                        "Quality Issue",
                        "Staff Behaviour",
                    ]
                ),
            ),
            ColumnSpec(
                "severity",
                "str",
                required=True,
                max_length=24,
                canonical_values=_canon(["Low", "Medium", "High", "Critical"]),
            ),
            ColumnSpec(
                "status",
                "str",
                required=True,
                max_length=24,
                canonical_values=_canon(["Open", "In Progress", "Resolved", "Escalated"]),
            ),
            ColumnSpec(
                "channel",
                "str",
                required=True,
                max_length=32,
                canonical_values=_canon(["In-Store", "App", "Phone", "Email"]),
            ),
            ColumnSpec(
                "resolution_hours",
                "decimal",
                required=False,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec("description", "str", required=False),
        ],
    ),
    "replacements": DatasetSpec(
        name="replacements",
        model=Replacement,
        primary_key="replacement_id",
        upload_order=8,
        description="Customer product replacements with wastage overlap tracking to prevent double-counting.",
        dependencies=["branches", "products", "sales", "complaints"],
        foreign_keys=[
            ForeignKeySpec("branch_id", Branch, "branch_id", "branches", required=True),
            ForeignKeySpec(
                "product_id", Product, "product_id", "products", required=True
            ),
            ForeignKeySpec("sale_id", Sale, "sale_id", "sales", required=False),
            ForeignKeySpec(
                "complaint_id", Complaint, "complaint_id", "complaints", required=False
            ),
        ],
        columns=[
            ColumnSpec("replacement_id", "str", required=True, max_length=36),
            ColumnSpec("branch_id", "str", required=True, max_length=32),
            ColumnSpec("product_id", "str", required=True, max_length=32),
            ColumnSpec("sale_id", "str", required=False, max_length=36),
            ColumnSpec("complaint_id", "str", required=False, max_length=36),
            ColumnSpec("replacement_date", "date", required=True),
            ColumnSpec(
                "quantity_replaced",
                "decimal",
                required=True,
                min_value=0.001,
                strictly_positive=True,
            ),
            ColumnSpec("unit_cost", "decimal", required=True, min_value=0),
            ColumnSpec("unit_price", "decimal", required=True, min_value=0),
            ColumnSpec(
                "replacement_value",
                "decimal",
                required=True,
                min_value=0,
                check_outliers=True,
            ),
            ColumnSpec(
                "reason",
                "str",
                required=True,
                max_length=64,
                canonical_values=_canon(
                    [
                        "Defective",
                        "Expired on Purchase",
                        "Wrong Item",
                        "Damaged in Transit",
                    ]
                ),
            ),
            ColumnSpec("also_logged_as_wastage", "bool", required=True),
        ],
    ),
}

ORDERED_DATASET_NAMES: list[str] = [
    spec.name
    for spec in sorted(DATASET_SPECS.values(), key=lambda s: s.upload_order)
]


def get_dataset_spec(dataset_name: str) -> DatasetSpec | None:
    """Lookup dataset specification by normalized table/entity name."""
    normalized = dataset_name.strip().lower()
    return DATASET_SPECS.get(normalized)
