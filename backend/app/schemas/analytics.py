"""Pydantic schemas for InsightX business intelligence and analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class AnalyticsFilters(BaseModel):
    """Echoed query filter parameters applied to an analytics response."""

    start_date: date | None = None
    end_date: date | None = None
    branch_id: str | None = None
    category: str | None = None
    product_id: str | None = None
    allowed_branch_ids: list[str] | None = Field(default=None, exclude=True)


class CoreKpiMetrics(BaseModel):
    """Core financial and operational KPI values for a period."""

    total_revenue: float = Field(description="Net revenue after discounts (INR)")
    cogs: float = Field(description="Cost of goods sold (INR)")
    gross_profit: float = Field(
        description="Total net revenue minus COGS (never labeled Net Profit)"
    )
    gross_margin_pct: float
    sales_transactions: int
    units_sold: float
    average_transaction_value: float
    wastage_value: float
    replacement_value: float
    incremental_replacement_loss: float
    operational_loss: float = Field(
        description="Wastage value plus non-overlapping replacement loss"
    )
    total_complaints: int
    complaint_rate_pct: float
    wastage_rate_pct: float


class KpiPercentageChanges(BaseModel):
    """Period-over-period percentage changes (None when previous value is 0)."""

    total_revenue_pct: float | None = None
    gross_profit_pct: float | None = None
    sales_transactions_pct: float | None = None
    units_sold_pct: float | None = None
    wastage_value_pct: float | None = None
    replacement_value_pct: float | None = None
    operational_loss_pct: float | None = None
    total_complaints_pct: float | None = None
    complaint_rate_pct_delta: float | None = None
    wastage_rate_pct_delta: float | None = None


class DashboardKpisResponse(BaseModel):
    """Response for GET /api/dashboard/kpis."""

    filters: AnalyticsFilters
    current_period: CoreKpiMetrics
    comparison_start_date: date | None = None
    comparison_end_date: date | None = None
    previous_period: CoreKpiMetrics | None = None
    percentage_changes: KpiPercentageChanges | None = None


class RevenueTrendPoint(BaseModel):
    """Single period point in revenue and gross profit trend."""

    period: str
    net_revenue: float
    cogs: float
    gross_profit: float
    gross_margin_pct: float
    sales_transactions: int
    units_sold: float
    cumulative_revenue: float


class RevenueTrendResponse(BaseModel):
    """Response for GET /api/dashboard/revenue-trend."""

    filters: AnalyticsFilters
    granularity: str
    series: list[RevenueTrendPoint]


class CategoryPerformanceItem(BaseModel):
    """Category-level financial and wastage performance."""

    category: str
    net_revenue: float
    cogs: float
    gross_profit: float
    gross_margin_pct: float
    units_sold: float
    wastage_value: float
    wastage_qty: float
    wastage_rate_pct: float
    revenue_share_pct: float


class CategoryPerformanceResponse(BaseModel):
    """Response for GET /api/analytics/category-performance."""

    filters: AnalyticsFilters
    categories: list[CategoryPerformanceItem]


class ProductPerformanceItem(BaseModel):
    """Product-level revenue, gross profit, units sold, and wastage metrics."""

    product_id: str
    sku: str
    product_name: str
    category: str
    net_revenue: float
    cogs: float
    gross_profit: float
    gross_margin_pct: float
    units_sold: float
    wastage_value: float
    rank: int


class TopProductsResponse(BaseModel):
    """Response for GET /api/analytics/top-products."""

    filters: AnalyticsFilters
    sort_by: str
    limit: int
    top_products: list[ProductPerformanceItem]
    bottom_products: list[ProductPerformanceItem]


class BranchPerformanceItem(BaseModel):
    """Branch-level sales, profitability, shrinkage, and service metrics."""

    branch_id: str
    branch_name: str
    city: str
    region: str
    store_format: str
    net_revenue: float
    cogs: float
    gross_profit: float
    gross_margin_pct: float
    sales_transactions: int
    average_transaction_value: float
    units_sold: float
    wastage_value: float
    wastage_rate_pct: float
    operational_loss: float
    total_complaints: int
    complaint_rate_pct: float
    revenue_rank: int


class BranchPerformanceResponse(BaseModel):
    """Response for GET /api/analytics/branch-performance."""

    filters: AnalyticsFilters
    branches: list[BranchPerformanceItem]


class InventorySummary(BaseModel):
    """Aggregate inventory health counters across latest snapshots."""

    total_skus_tracked: int
    total_closing_stock: float
    total_stock_value: float
    low_stock_count: int
    out_of_stock_count: int
    high_stock_low_sales_count: int


class InventoryItemAlert(BaseModel):
    """Latest branch-product inventory status record."""

    branch_id: str
    branch_name: str
    city: str
    product_id: str
    product_name: str
    category: str
    snapshot_date: date
    closing_stock: float
    reorder_level: float
    sold_qty: float
    stock_value: float
    deficit_qty: float


class InventoryBreakdownItem(BaseModel):
    """Inventory valuation and low-stock count grouped by category or branch."""

    label: str
    secondary_label: str | None = None
    sku_count: int
    closing_stock: float
    stock_value: float
    low_stock_count: int


class InventoryAnalyticsResponse(BaseModel):
    """Response for GET /api/analytics/inventory."""

    filters: AnalyticsFilters
    summary: InventorySummary
    low_stock_items: list[InventoryItemAlert]
    category_breakdown: list[InventoryBreakdownItem]
    branch_breakdown: list[InventoryBreakdownItem]
    high_stock_low_sales: list[InventoryItemAlert]


class WastageSummary(BaseModel):
    """Aggregate wastage and replacement metrics."""

    total_wastage_value: float
    total_quantity_wasted: float
    total_wastage_events: int
    total_replacement_value: float
    total_quantity_replaced: float
    incremental_replacement_loss: float
    operational_loss: float


class WastageByProductItem(BaseModel):
    product_id: str
    product_name: str
    category: str
    quantity_wasted: float
    wastage_value: float
    event_count: int


class WastageByBranchItem(BaseModel):
    branch_id: str
    branch_name: str
    city: str
    quantity_wasted: float
    wastage_value: float
    replacement_value: float
    operational_loss: float


class WastageByReasonItem(BaseModel):
    reason: str
    quantity_wasted: float
    wastage_value: float
    event_count: int
    share_pct: float


class WastageTrendPoint(BaseModel):
    period: str
    wastage_value: float
    quantity_wasted: float
    replacement_value: float
    quantity_replaced: float


class WastageAnalyticsResponse(BaseModel):
    """Response for GET /api/analytics/wastage."""

    filters: AnalyticsFilters
    granularity: str
    summary: WastageSummary
    by_product: list[WastageByProductItem]
    by_branch: list[WastageByBranchItem]
    by_reason: list[WastageByReasonItem]
    trend: list[WastageTrendPoint]


class ComplaintsSummary(BaseModel):
    """Aggregate customer complaint indicators."""

    total_complaints: int
    open_complaints: int
    resolved_complaints: int
    escalated_complaints: int
    avg_resolution_hours: float | None = None
    complaint_rate_pct: float


class ComplaintGroupItem(BaseModel):
    label: str
    count: int
    share_pct: float
    avg_resolution_hours: float | None = None


class ComplaintByBranchItem(BaseModel):
    branch_id: str
    branch_name: str
    city: str
    total_complaints: int
    unresolved_complaints: int
    sales_transactions: int
    complaint_rate_pct: float


class ComplaintTrendPoint(BaseModel):
    period: str
    total_complaints: int
    resolved_complaints: int
    avg_resolution_hours: float | None = None


class ComplaintsAnalyticsResponse(BaseModel):
    """Response for GET /api/analytics/complaints."""

    filters: AnalyticsFilters
    granularity: str
    summary: ComplaintsSummary
    by_type: list[ComplaintGroupItem]
    by_branch: list[ComplaintByBranchItem]
    by_status: list[ComplaintGroupItem]
    by_severity: list[ComplaintGroupItem]
    trend: list[ComplaintTrendPoint]


class TransactionBucketItem(BaseModel):
    bucket: str
    transaction_count: int
    total_revenue: float
    share_pct: float


class PaymentMethodItem(BaseModel):
    payment_method: str
    transaction_count: int
    total_revenue: float
    average_transaction_value: float
    share_pct: float


class DayOfWeekSalesItem(BaseModel):
    day_index: int
    day_name: str
    transaction_count: int
    total_revenue: float
    average_transaction_value: float


class HourlySalesItem(BaseModel):
    hour: int
    hour_label: str
    transaction_count: int
    total_revenue: float


class SalesDistributionResponse(BaseModel):
    """Response for GET /api/analytics/sales-distribution."""

    filters: AnalyticsFilters
    total_transactions: int
    transaction_buckets: list[TransactionBucketItem]
    payment_methods: list[PaymentMethodItem]
    day_of_week: list[DayOfWeekSalesItem]
    hourly_breakdown: list[HourlySalesItem]


class ExplorerColumnMeta(BaseModel):
    """Column metadata for the Data Explorer table."""

    key: str
    label: str
    data_type: str  # "string" | "currency" | "number" | "date" | "datetime" | "boolean"


class ExplorerResponse(BaseModel):
    """Paginated, searchable, sortable table records for GET /api/analytics/explorer."""

    dataset: str
    filters: AnalyticsFilters
    columns: list[ExplorerColumnMeta]
    rows: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    total_pages: int
    sort_by: str
    sort_dir: str
