"""FastAPI router for InsightX dashboard KPIs and business intelligence analytics."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.analytics import (
    AnalyticsFilters,
    BranchPerformanceResponse,
    CategoryPerformanceResponse,
    ComplaintsAnalyticsResponse,
    DashboardKpisResponse,
    ExplorerResponse,
    InventoryAnalyticsResponse,
    RevenueTrendResponse,
    SalesDistributionResponse,
    TopProductsResponse,
    WastageAnalyticsResponse,
)
from app.services import analytics_service
from app.services.auth_service import (
    get_current_user,
    resolve_allowed_branch_ids,
    resolve_branch_scope,
)

router = APIRouter(prefix="/api")


def get_analytics_filters(
    start_date: date | None = Query(
        default=None, description="Inclusive start date (YYYY-MM-DD)."
    ),
    end_date: date | None = Query(
        default=None, description="Inclusive end date (YYYY-MM-DD)."
    ),
    branch_id: str | None = Query(
        default=None, description="Filter by branch ID (e.g., BR001)."
    ),
    category: str | None = Query(
        default=None, description="Filter by product category (e.g., Dairy & Eggs)."
    ),
    product_id: str | None = Query(
        default=None, description="Filter by product ID (e.g., PRD0001)."
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsFilters:
    """Validate and package shared analytics query filters with branch-level RBAC."""
    scoped_branch_id = resolve_branch_scope(current_user, branch_id, db=db)
    allowed_branch_ids = (
        resolve_allowed_branch_ids(current_user, db)
        if scoped_branch_id is None
        else None
    )
    return analytics_service.validate_filters(
        start_date=start_date,
        end_date=end_date,
        branch_id=scoped_branch_id,
        category=category,
        product_id=product_id,
        allowed_branch_ids=allowed_branch_ids,
    )


@router.get(
    "/dashboard/kpis",
    response_model=DashboardKpisResponse,
    tags=["dashboard"],
)
def dashboard_kpis(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> DashboardKpisResponse:
    """Return executive KPIs, non-double-counted operational loss, and prior-period deltas."""
    return analytics_service.get_dashboard_kpis(db=db, filters=filters)


@router.get(
    "/dashboard/revenue-trend",
    response_model=RevenueTrendResponse,
    tags=["dashboard"],
)
def dashboard_revenue_trend(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    granularity: Literal["day", "week", "month"] = Query(
        default="month", description="Time bucket granularity: day, week, or month."
    ),
    db: Session = Depends(get_db),
) -> RevenueTrendResponse:
    """Return daily, weekly, or monthly net revenue and gross profit trend series."""
    return analytics_service.get_revenue_trend(
        db=db, filters=filters, granularity=granularity
    )


@router.get(
    "/analytics/category-performance",
    response_model=CategoryPerformanceResponse,
    tags=["analytics"],
)
def category_performance(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> CategoryPerformanceResponse:
    """Return net revenue, gross profit, units sold, and wastage aggregated by category."""
    return analytics_service.get_category_performance(db=db, filters=filters)


@router.get(
    "/analytics/top-products",
    response_model=TopProductsResponse,
    tags=["analytics"],
)
def top_products(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    sort_by: Literal["revenue", "profit", "units"] = Query(
        default="revenue", description="Ranking metric: revenue, profit, or units."
    ),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> TopProductsResponse:
    """Return top N and bottom N products ranked by revenue, gross profit, or units."""
    return analytics_service.get_top_products(
        db=db, filters=filters, sort_by=sort_by, limit=limit
    )


@router.get(
    "/analytics/branch-performance",
    response_model=BranchPerformanceResponse,
    tags=["analytics"],
)
def branch_performance(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> BranchPerformanceResponse:
    """Return branch-wise revenue, gross profit, wastage, complaints, and avg ticket size."""
    return analytics_service.get_branch_performance(db=db, filters=filters)


@router.get(
    "/analytics/inventory",
    response_model=InventoryAnalyticsResponse,
    tags=["analytics"],
)
def inventory_analytics(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> InventoryAnalyticsResponse:
    """Return latest stock levels, low-stock alerts, breakdowns, and slow-moving stock."""
    return analytics_service.get_inventory_analytics(db=db, filters=filters)


@router.get(
    "/analytics/wastage",
    response_model=WastageAnalyticsResponse,
    tags=["analytics"],
)
def wastage_analytics(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    granularity: Literal["day", "week", "month"] = Query(
        default="month", description="Trend granularity: day, week, or month."
    ),
    db: Session = Depends(get_db),
) -> WastageAnalyticsResponse:
    """Return wastage by product, branch, and reason plus trends and replacement metrics."""
    return analytics_service.get_wastage_analytics(
        db=db, filters=filters, granularity=granularity
    )


@router.get(
    "/analytics/complaints",
    response_model=ComplaintsAnalyticsResponse,
    tags=["analytics"],
)
def complaints_analytics(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    granularity: Literal["day", "week", "month"] = Query(
        default="month", description="Trend granularity: day, week, or month."
    ),
    db: Session = Depends(get_db),
) -> ComplaintsAnalyticsResponse:
    """Return complaints by type, branch, status, severity, and time trend."""
    return analytics_service.get_complaints_analytics(
        db=db, filters=filters, granularity=granularity
    )


@router.get(
    "/analytics/sales-distribution",
    response_model=SalesDistributionResponse,
    tags=["analytics"],
)
def sales_distribution(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> SalesDistributionResponse:
    """Return transaction value histogram buckets, payment mix, and day/hour sales breakdown."""
    return analytics_service.get_sales_distribution(db=db, filters=filters)


@router.get(
    "/analytics/explorer",
    response_model=ExplorerResponse,
    tags=["analytics"],
)
def data_explorer(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    dataset: Literal[
        "branches",
        "products",
        "sales",
        "sale_items",
        "inventory",
        "wastage",
        "complaints",
        "replacements",
    ] = Query(default="sale_items", description="Target table to explore."),
    search: str | None = Query(
        default=None, description="Case-insensitive search across text and ID columns."
    ),
    sort_by: str | None = Query(default=None, description="Column name to sort by."),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=100),
    db: Session = Depends(get_db),
) -> ExplorerResponse:
    """Return paginated, searchable, sortable records for Data Explorer."""
    return analytics_service.get_explorer_records(
        db=db,
        filters=filters,
        dataset=dataset,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
