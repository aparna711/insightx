"""SQLAlchemy ORM models for the InsightX MySQL relational schema."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

MYSQL_TABLE_ARGS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


class Branch(Base):
    """Physical Indian supermarket store branch."""

    __tablename__ = "branches"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    branch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    branch_name: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    store_format: Mapped[str] = mapped_column(String(40), nullable=False)
    floor_area_sqft: Mapped[int] = mapped_column(Integer, nullable=False)
    opening_date: Mapped[date] = mapped_column(Date, nullable=False)
    manager_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    sales: Mapped[list[Sale]] = relationship(back_populates="branch")
    sale_items: Mapped[list[SaleItem]] = relationship(back_populates="branch")
    inventory_records: Mapped[list[Inventory]] = relationship(back_populates="branch")
    wastage_records: Mapped[list[Wastage]] = relationship(back_populates="branch")
    complaints: Mapped[list[Complaint]] = relationship(back_populates="branch")
    replacements: Mapped[list[Replacement]] = relationship(back_populates="branch")
    users: Mapped[list[User]] = relationship(back_populates="assigned_branch")


class Product(Base):
    """Master SKU catalog with baseline COGS, pricing, and perishability."""

    __tablename__ = "products"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    product_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sku: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    product_name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    sub_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    brand: Mapped[str] = mapped_column(String(80), nullable=False)
    unit_of_measure: Mapped[str] = mapped_column(String(24), nullable=False)
    cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gst_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("5.00")
    )
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    sale_items: Mapped[list[SaleItem]] = relationship(back_populates="product")
    inventory_records: Mapped[list[Inventory]] = relationship(back_populates="product")
    wastage_records: Mapped[list[Wastage]] = relationship(back_populates="product")
    complaints: Mapped[list[Complaint]] = relationship(back_populates="product")
    replacements: Mapped[list[Replacement]] = relationship(back_populates="product")


class Sale(Base):
    """POS transaction basket header."""

    __tablename__ = "sales"
    __table_args__ = (
        Index("ix_sales_branch_timestamp", "branch_id", "sale_timestamp"),
        MYSQL_TABLE_ARGS,
    )

    sale_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    sale_timestamp: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, index=True
    )
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_segment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    branch: Mapped[Branch] = relationship(back_populates="sales")
    items: Mapped[list[SaleItem]] = relationship(back_populates="sale")
    complaints: Mapped[list[Complaint]] = relationship(back_populates="sale")
    replacements: Mapped[list[Replacement]] = relationship(back_populates="sale")


class SaleItem(Base):
    """POS line-item sales record carrying realized price and unit COGS."""

    __tablename__ = "sale_items"
    __table_args__ = (
        Index("ix_sale_items_branch_date", "branch_id", "sale_date"),
        Index("ix_sale_items_product_date", "product_id", "sale_date"),
        MYSQL_TABLE_ARGS,
    )

    sale_item_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sale_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sales.sale_id"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("products.product_id"), nullable=False, index=True
    )
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    net_revenue: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cogs: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    sale: Mapped[Sale] = relationship(back_populates="items")
    branch: Mapped[Branch] = relationship(back_populates="sale_items")
    product: Mapped[Product] = relationship(back_populates="sale_items")


class Inventory(Base):
    """Branch-product periodic inventory ledger snapshot."""

    __tablename__ = "inventory"
    __table_args__ = (
        Index(
            "ix_inventory_branch_prod_date",
            "branch_id",
            "product_id",
            "snapshot_date",
        ),
        MYSQL_TABLE_ARGS,
    )

    inventory_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("products.product_id"), nullable=False, index=True
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    opening_stock: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    received_qty: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    sold_qty: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    wasted_qty: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    closing_stock: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    stock_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    branch: Mapped[Branch] = relationship(back_populates="inventory_records")
    product: Mapped[Product] = relationship(back_populates="inventory_records")


class Wastage(Base):
    """Shrinkage, expiry, and spoilage write-off log valued at unit cost."""

    __tablename__ = "wastage"
    __table_args__ = (
        Index("ix_wastage_branch_date", "branch_id", "wastage_date"),
        MYSQL_TABLE_ARGS,
    )

    wastage_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("products.product_id"), nullable=False, index=True
    )
    wastage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity_wasted: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    wastage_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    branch: Mapped[Branch] = relationship(back_populates="wastage_records")
    product: Mapped[Product] = relationship(back_populates="wastage_records")


class Complaint(Base):
    """Customer complaint ticket optionally tied to a product and sale."""

    __tablename__ = "complaints"
    __table_args__ = (
        Index("ix_complaints_branch_date", "branch_id", "complaint_date"),
        MYSQL_TABLE_ARGS,
    )

    complaint_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    product_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("products.product_id"), nullable=True, index=True
    )
    sale_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("sales.sale_id"), nullable=True, index=True
    )
    complaint_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    issue_category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    resolution_hours: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    branch: Mapped[Branch] = relationship(back_populates="complaints")
    product: Mapped[Product | None] = relationship(back_populates="complaints")
    sale: Mapped[Sale | None] = relationship(back_populates="complaints")
    replacements: Mapped[list[Replacement]] = relationship(back_populates="complaint")


class Replacement(Base):
    """Customer product replacement log with wastage overlap flag."""

    __tablename__ = "replacements"
    __table_args__ = (
        Index("ix_replacements_branch_date", "branch_id", "replacement_date"),
        MYSQL_TABLE_ARGS,
    )

    replacement_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("products.product_id"), nullable=False, index=True
    )
    sale_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("sales.sale_id"), nullable=True, index=True
    )
    complaint_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("complaints.complaint_id"), nullable=True, index=True
    )
    replacement_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity_replaced: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    replacement_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    also_logged_as_wastage: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    upload_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    branch: Mapped[Branch] = relationship(back_populates="replacements")
    product: Mapped[Product] = relationship(back_populates="replacements")
    sale: Mapped[Sale | None] = relationship(back_populates="replacements")
    complaint: Mapped[Complaint | None] = relationship(back_populates="replacements")


class UploadBatch(Base):
    """Metadata and aggregate counters for each CSV upload job."""

    __tablename__ = "upload_batches"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    batch_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cleaned_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    records: Mapped[list[UploadBatchRecord]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class UploadBatchRecord(Base):
    """Row-level audit trail storing original, cleaned, and rejected payloads."""

    __tablename__ = "upload_batch_records"
    __table_args__ = (
        Index("ix_batch_records_batch_status", "batch_id", "record_status"),
        MYSQL_TABLE_ARGS,
    )

    record_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    batch_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("upload_batches.batch_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    record_status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    target_record_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    original_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    cleaned_payload: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    rejection_reasons: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    transformations_applied: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    batch: Mapped[UploadBatch] = relationship(back_populates="records")


USER_ROLES = ("admin", "regional_manager", "branch_manager", "analyst")


class User(Base):
    """Authenticated platform user with role and optional branch assignment."""

    __tablename__ = "users"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        SAEnum(
            *USER_ROLES,
            name="user_role",
            native_enum=False,
            length=32,
        ),
        nullable=False,
        default="analyst",
        index=True,
    )
    assigned_branch_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("branches.branch_id"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    assigned_branch: Mapped[Branch | None] = relationship(back_populates="users")
