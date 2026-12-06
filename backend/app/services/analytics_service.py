"""Database-side SQLAlchemy analytics engine for InsightX BI endpoints."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import (
    Date,
    Integer,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session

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
from app.schemas.analytics import (
    AnalyticsFilters,
    BranchPerformanceItem,
    BranchPerformanceResponse,
    CategoryPerformanceItem,
    CategoryPerformanceResponse,
    ComplaintByBranchItem,
    ComplaintGroupItem,
    ComplaintsAnalyticsResponse,
    ComplaintsSummary,
    ComplaintTrendPoint,
    CoreKpiMetrics,
    DashboardKpisResponse,
    DayOfWeekSalesItem,
    ExplorerColumnMeta,
    ExplorerResponse,
    HourlySalesItem,
    InventoryAnalyticsResponse,
    InventoryBreakdownItem,
    InventoryItemAlert,
    InventorySummary,
    KpiPercentageChanges,
    PaymentMethodItem,
    ProductPerformanceItem,
    RevenueTrendPoint,
    RevenueTrendResponse,
    SalesDistributionResponse,
    TopProductsResponse,
    TransactionBucketItem,
    WastageAnalyticsResponse,
    WastageByBranchItem,
    WastageByProductItem,
    WastageByReasonItem,
    WastageSummary,
    WastageTrendPoint,
)

DAY_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def _f(val: Any, ndigits: int = 2) -> float:
    """Safely convert Decimal/Numeric/None to rounded float."""
    if val is None:
        return 0.0
    if isinstance(val, Decimal):
        return round(float(val), ndigits)
    return round(float(val), ndigits)


def _i(val: Any) -> int:
    """Safely convert DB scalar/None to int."""
    return int(val) if val is not None else 0


def _pct(numerator: float, denominator: float) -> float:
    """Zero-safe percentage computation rounded to 2 decimals."""
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 2)


def _pct_change(current: float, previous: float) -> float | None:
    """Compute period-over-period percentage change, returning None if previous == 0."""
    if previous == 0:
        return None
    return round(((current - previous) / abs(previous)) * 100.0, 2)


def _is_sqlite(db: Session) -> bool:
    """Check whether the active SQLAlchemy session targets SQLite."""
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "sqlite"


def _period_expr(
    db: Session, col: Any, granularity: Literal["day", "week", "month"]
) -> Any:
    """Dialect-portable SQL expression grouping dates/timestamps by day, week, or month."""
    sqlite = _is_sqlite(db)
    if granularity == "day":
        return func.strftime("%Y-%m-%d", col) if sqlite else func.date_format(col, "%Y-%m-%d")
    if granularity == "week":
        # Monday start date (YYYY-MM-DD) across both SQLite and MySQL
        if sqlite:
            return func.date(col, "weekday 0", "-6 days")
        return func.date_format(
            func.subdate(func.date(col), func.weekday(col)), "%Y-%m-%d"
        )
    # month
    return func.strftime("%Y-%m", col) if sqlite else func.date_format(col, "%Y-%m")


def _hour_expr(db: Session, col: Any) -> Any:
    """Dialect-portable SQL expression extracting hour (0..23) from DATETIME."""
    if _is_sqlite(db):
        return cast(func.strftime("%H", col), Integer)
    return func.hour(col)


def _weekday_expr(db: Session, col: Any) -> Any:
    """Dialect-portable SQL expression extracting weekday index (0=Mon .. 6=Sun)."""
    if _is_sqlite(db):
        return (cast(func.strftime("%w", col), Integer) + 6) % 7
    return func.weekday(col)


def validate_filters(
    start_date: date | None,
    end_date: date | None,
    branch_id: str | None,
    category: str | None,
    product_id: str | None,
    allowed_branch_ids: list[str] | None = None,
) -> AnalyticsFilters:
    """Validate query filter combinations and return normalized AnalyticsFilters."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date cannot be after end_date.",
        )
    return AnalyticsFilters(
        start_date=start_date,
        end_date=end_date,
        branch_id=branch_id.strip() if branch_id and branch_id.strip() else None,
        category=category.strip() if category and category.strip() else None,
        product_id=product_id.strip() if product_id and product_id.strip() else None,
        allowed_branch_ids=allowed_branch_ids,
    )


def _sale_timestamp_conditions(filters: AnalyticsFilters) -> list[Any]:
    conds: list[Any] = []
    if filters.start_date:
        conds.append(Sale.sale_timestamp >= datetime.combine(filters.start_date, time.min))
    if filters.end_date:
        next_day = filters.end_date + timedelta(days=1)
        conds.append(Sale.sale_timestamp < datetime.combine(next_day, time.min))
    if filters.branch_id:
        conds.append(Sale.branch_id == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        conds.append(Sale.branch_id.in_(filters.allowed_branch_ids))
    return conds


def _date_and_branch_conditions(
    date_col: Any, branch_col: Any, filters: AnalyticsFilters
) -> list[Any]:
    conds: list[Any] = []
    if filters.start_date:
        conds.append(date_col >= filters.start_date)
    if filters.end_date:
        conds.append(date_col <= filters.end_date)
    if filters.branch_id:
        conds.append(branch_col == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        conds.append(branch_col.in_(filters.allowed_branch_ids))
    return conds


def _product_filter_conditions(
    product_id_col: Any, filters: AnalyticsFilters
) -> list[Any]:
    conds: list[Any] = []
    if filters.product_id:
        conds.append(product_id_col == filters.product_id)
    if filters.category:
        conds.append(Product.category == filters.category)
    return conds


def _sale_ids_matching_product_filters(filters: AnalyticsFilters) -> Any:
    """Subquery of distinct sale_ids matching category/product_id filters."""
    stmt = select(SaleItem.sale_id).distinct()
    if filters.category:
        stmt = stmt.join(Product, SaleItem.product_id == Product.product_id).where(
            Product.category == filters.category
        )
    if filters.product_id:
        stmt = stmt.where(SaleItem.product_id == filters.product_id)
    return stmt


def _compute_period_kpis(db: Session, filters: AnalyticsFilters) -> CoreKpiMetrics:
    """Compute core financial and operational KPIs using isolated CTEs (no JOIN multiplication)."""
    has_product_scope = bool(filters.category or filters.product_id)

    # 1. SaleItem aggregation (COGS, units sold, line net revenue, distinct sales if product-filtered)
    item_conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
    item_stmt = select(
        literal(1).label("k"),
        func.coalesce(func.sum(SaleItem.net_revenue), 0).label("item_net_revenue"),
        func.coalesce(func.sum(SaleItem.cogs), 0).label("cogs"),
        func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
        func.count(func.distinct(SaleItem.sale_id)).label("item_tx_count"),
    )
    if filters.category:
        item_stmt = item_stmt.join(Product, SaleItem.product_id == Product.product_id)
    item_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
    if item_conds:
        item_stmt = item_stmt.where(*item_conds)
    items_cte = item_stmt.cte("items_kpi_cte")

    # 2. Sale aggregation (transaction-level net_amount applies basket discount ONCE)
    sale_conds = _sale_timestamp_conditions(filters)
    sale_stmt = select(
        literal(1).label("k"),
        func.count(Sale.sale_id).label("tx_count"),
        func.coalesce(func.sum(Sale.net_amount), 0).label("tx_net_revenue"),
    )
    if sale_conds:
        sale_stmt = sale_stmt.where(*sale_conds)
    sales_cte = sale_stmt.cte("sales_kpi_cte")

    # 3. Wastage aggregation
    wastage_conds = _date_and_branch_conditions(
        Wastage.wastage_date, Wastage.branch_id, filters
    )
    wastage_stmt = select(
        literal(1).label("k"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("wastage_value"),
    )
    if filters.category:
        wastage_stmt = wastage_stmt.join(Product, Wastage.product_id == Product.product_id)
    wastage_conds.extend(_product_filter_conditions(Wastage.product_id, filters))
    if wastage_conds:
        wastage_stmt = wastage_stmt.where(*wastage_conds)
    wastage_cte = wastage_stmt.cte("wastage_kpi_cte")

    # 4. Replacements aggregation (separating already-wasted replacements to avoid double-counting)
    rep_conds = _date_and_branch_conditions(
        Replacement.replacement_date, Replacement.branch_id, filters
    )
    rep_stmt = select(
        literal(1).label("k"),
        func.coalesce(func.sum(Replacement.replacement_value), 0).label("replacement_value"),
        func.coalesce(
            func.sum(
                case(
                    (Replacement.also_logged_as_wastage.is_(False), Replacement.replacement_value),
                    else_=0,
                )
            ),
            0,
        ).label("incremental_replacement_loss"),
    )
    if filters.category:
        rep_stmt = rep_stmt.join(Product, Replacement.product_id == Product.product_id)
    rep_conds.extend(_product_filter_conditions(Replacement.product_id, filters))
    if rep_conds:
        rep_stmt = rep_stmt.where(*rep_conds)
    rep_cte = rep_stmt.cte("replacements_kpi_cte")

    # 5. Complaints aggregation
    cmp_conds = _date_and_branch_conditions(
        Complaint.complaint_date, Complaint.branch_id, filters
    )
    cmp_stmt = select(
        literal(1).label("k"),
        func.count(Complaint.complaint_id).label("total_complaints"),
    )
    if filters.category:
        cmp_stmt = cmp_stmt.join(Product, Complaint.product_id == Product.product_id)
    cmp_conds.extend(_product_filter_conditions(Complaint.product_id, filters))
    if cmp_conds:
        cmp_stmt = cmp_stmt.where(*cmp_conds)
    cmp_cte = cmp_stmt.cte("complaints_kpi_cte")

    row = db.execute(
        select(
            sales_cte.c.tx_count,
            sales_cte.c.tx_net_revenue,
            items_cte.c.item_net_revenue,
            items_cte.c.cogs,
            items_cte.c.units_sold,
            items_cte.c.item_tx_count,
            wastage_cte.c.wastage_value,
            rep_cte.c.replacement_value,
            rep_cte.c.incremental_replacement_loss,
            cmp_cte.c.total_complaints,
        ).select_from(
            sales_cte.join(items_cte, sales_cte.c.k == items_cte.c.k)
            .join(wastage_cte, sales_cte.c.k == wastage_cte.c.k)
            .join(rep_cte, sales_cte.c.k == rep_cte.c.k)
            .join(cmp_cte, sales_cte.c.k == cmp_cte.c.k)
        )
    ).one()

    if has_product_scope:
        total_revenue = _f(row.item_net_revenue)
        sales_transactions = _i(row.item_tx_count)
    else:
        tx_count = _i(row.tx_count)
        tx_rev = _f(row.tx_net_revenue)
        item_rev = _f(row.item_net_revenue)
        total_revenue = tx_rev if tx_count > 0 else item_rev
        sales_transactions = tx_count if tx_count > 0 else _i(row.item_tx_count)

    cogs = _f(row.cogs)
    gross_profit = round(total_revenue - cogs, 2)
    units_sold = _f(row.units_sold, 3)
    wastage_value = _f(row.wastage_value)
    replacement_value = _f(row.replacement_value)
    incremental_replacement_loss = _f(row.incremental_replacement_loss)
    operational_loss = round(wastage_value + incremental_replacement_loss, 2)
    total_complaints = _i(row.total_complaints)

    return CoreKpiMetrics(
        total_revenue=total_revenue,
        cogs=cogs,
        gross_profit=gross_profit,
        gross_margin_pct=_pct(gross_profit, total_revenue),
        sales_transactions=sales_transactions,
        units_sold=units_sold,
        average_transaction_value=round(total_revenue / sales_transactions, 2)
        if sales_transactions > 0
        else 0.0,
        wastage_value=wastage_value,
        replacement_value=replacement_value,
        incremental_replacement_loss=incremental_replacement_loss,
        operational_loss=operational_loss,
        total_complaints=total_complaints,
        complaint_rate_pct=_pct(float(total_complaints), float(sales_transactions)),
        wastage_rate_pct=_pct(wastage_value, cogs + wastage_value),
    )


def get_dashboard_kpis(db: Session, filters: AnalyticsFilters) -> DashboardKpisResponse:
    """Return current KPIs plus previous-period comparison when a date range is supplied."""
    current = _compute_period_kpis(db, filters)

    if not filters.start_date or not filters.end_date:
        return DashboardKpisResponse(
            filters=filters,
            current_period=current,
        )

    period_days = (filters.end_date - filters.start_date).days + 1
    prev_end = filters.start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=period_days - 1)
    prev_filters = AnalyticsFilters(
        start_date=prev_start,
        end_date=prev_end,
        branch_id=filters.branch_id,
        category=filters.category,
        product_id=filters.product_id,
    )
    previous = _compute_period_kpis(db, prev_filters)

    changes = KpiPercentageChanges(
        total_revenue_pct=_pct_change(current.total_revenue, previous.total_revenue),
        gross_profit_pct=_pct_change(current.gross_profit, previous.gross_profit),
        sales_transactions_pct=_pct_change(
            float(current.sales_transactions), float(previous.sales_transactions)
        ),
        units_sold_pct=_pct_change(current.units_sold, previous.units_sold),
        wastage_value_pct=_pct_change(current.wastage_value, previous.wastage_value),
        replacement_value_pct=_pct_change(
            current.replacement_value, previous.replacement_value
        ),
        operational_loss_pct=_pct_change(
            current.operational_loss, previous.operational_loss
        ),
        total_complaints_pct=_pct_change(
            float(current.total_complaints), float(previous.total_complaints)
        ),
        complaint_rate_pct_delta=round(
            current.complaint_rate_pct - previous.complaint_rate_pct, 2
        ),
        wastage_rate_pct_delta=round(
            current.wastage_rate_pct - previous.wastage_rate_pct, 2
        ),
    )

    return DashboardKpisResponse(
        filters=filters,
        current_period=current,
        comparison_start_date=prev_start,
        comparison_end_date=prev_end,
        previous_period=previous,
        percentage_changes=changes,
    )


def get_revenue_trend(
    db: Session,
    filters: AnalyticsFilters,
    granularity: Literal["day", "week", "month"] = "month",
) -> RevenueTrendResponse:
    """Return daily, weekly, or monthly net revenue and gross profit series with cumulative window sum."""
    has_product_scope = bool(filters.category or filters.product_id)

    item_period = _period_expr(db, SaleItem.sale_date, granularity).label("period")
    item_conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
    item_stmt = select(
        item_period,
        func.coalesce(func.sum(SaleItem.net_revenue), 0).label("item_net_revenue"),
        func.coalesce(func.sum(SaleItem.cogs), 0).label("cogs"),
        func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
        func.count(func.distinct(SaleItem.sale_id)).label("item_tx_count"),
    )
    if filters.category:
        item_stmt = item_stmt.join(Product, SaleItem.product_id == Product.product_id)
    item_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
    if item_conds:
        item_stmt = item_stmt.where(*item_conds)
    items_cte = item_stmt.group_by(item_period).cte("items_trend_cte")

    if has_product_scope:
        merged_cte = select(
            items_cte.c.period.label("period"),
            items_cte.c.item_net_revenue.label("net_revenue"),
            items_cte.c.cogs.label("cogs"),
            items_cte.c.units_sold.label("units_sold"),
            items_cte.c.item_tx_count.label("sales_transactions"),
        ).cte("merged_trend_cte")
    else:
        sale_period = _period_expr(db, Sale.sale_timestamp, granularity).label("period")
        sale_conds = _sale_timestamp_conditions(filters)
        sale_stmt = select(
            sale_period,
            func.coalesce(func.sum(Sale.net_amount), 0).label("tx_net_revenue"),
            func.count(Sale.sale_id).label("tx_count"),
        )
        if sale_conds:
            sale_stmt = sale_stmt.where(*sale_conds)
        sales_cte = sale_stmt.group_by(sale_period).cte("sales_trend_cte")

        merged_cte = (
            select(
                sales_cte.c.period.label("period"),
                sales_cte.c.tx_net_revenue.label("net_revenue"),
                func.coalesce(items_cte.c.cogs, 0).label("cogs"),
                func.coalesce(items_cte.c.units_sold, 0).label("units_sold"),
                sales_cte.c.tx_count.label("sales_transactions"),
            )
            .select_from(
                sales_cte.outerjoin(
                    items_cte, sales_cte.c.period == items_cte.c.period
                )
            )
            .cte("merged_trend_cte")
        )

    final_stmt = select(
        merged_cte.c.period,
        merged_cte.c.net_revenue,
        merged_cte.c.cogs,
        merged_cte.c.units_sold,
        merged_cte.c.sales_transactions,
        func.sum(merged_cte.c.net_revenue)
        .over(order_by=merged_cte.c.period.asc())
        .label("cumulative_revenue"),
    ).order_by(merged_cte.c.period.asc())

    rows = db.execute(final_stmt).all()
    series: list[RevenueTrendPoint] = []
    for r in rows:
        rev = _f(r.net_revenue)
        cogs = _f(r.cogs)
        gp = round(rev - cogs, 2)
        series.append(
            RevenueTrendPoint(
                period=str(r.period),
                net_revenue=rev,
                cogs=cogs,
                gross_profit=gp,
                gross_margin_pct=_pct(gp, rev),
                sales_transactions=_i(r.sales_transactions),
                units_sold=_f(r.units_sold, 3),
                cumulative_revenue=_f(r.cumulative_revenue),
            )
        )

    return RevenueTrendResponse(
        filters=filters,
        granularity=granularity,
        series=series,
    )


def get_category_performance(
    db: Session, filters: AnalyticsFilters
) -> CategoryPerformanceResponse:
    """Aggregate revenue, gross profit, units sold, and wastage by product category."""
    item_conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
    item_stmt = (
        select(
            Product.category.label("category"),
            func.coalesce(func.sum(SaleItem.net_revenue), 0).label("net_revenue"),
            func.coalesce(func.sum(SaleItem.cogs), 0).label("cogs"),
            func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
        )
        .join(Product, SaleItem.product_id == Product.product_id)
    )
    item_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
    if item_conds:
        item_stmt = item_stmt.where(*item_conds)
    sales_cat_cte = item_stmt.group_by(Product.category).cte("sales_cat_cte")

    wastage_conds = _date_and_branch_conditions(
        Wastage.wastage_date, Wastage.branch_id, filters
    )
    wastage_stmt = (
        select(
            Product.category.label("category"),
            func.coalesce(func.sum(Wastage.wastage_value), 0).label("wastage_value"),
            func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("wastage_qty"),
        )
        .join(Product, Wastage.product_id == Product.product_id)
    )
    wastage_conds.extend(_product_filter_conditions(Wastage.product_id, filters))
    if wastage_conds:
        wastage_stmt = wastage_stmt.where(*wastage_conds)
    wastage_cat_cte = wastage_stmt.group_by(Product.category).cte("wastage_cat_cte")

    cat_stmt = select(Product.category.label("category")).distinct()
    if filters.category:
        cat_stmt = cat_stmt.where(Product.category == filters.category)
    if filters.product_id:
        cat_stmt = cat_stmt.where(Product.product_id == filters.product_id)
    cat_cte = cat_stmt.cte("all_categories_cte")

    net_rev_expr = func.coalesce(sales_cat_cte.c.net_revenue, 0)
    joined_stmt = (
        select(
            cat_cte.c.category,
            net_rev_expr.label("net_revenue"),
            func.coalesce(sales_cat_cte.c.cogs, 0).label("cogs"),
            func.coalesce(sales_cat_cte.c.units_sold, 0).label("units_sold"),
            func.coalesce(wastage_cat_cte.c.wastage_value, 0).label("wastage_value"),
            func.coalesce(wastage_cat_cte.c.wastage_qty, 0).label("wastage_qty"),
            func.sum(net_rev_expr).over().label("total_net_revenue"),
        )
        .select_from(
            cat_cte.outerjoin(
                sales_cat_cte, cat_cte.c.category == sales_cat_cte.c.category
            ).outerjoin(
                wastage_cat_cte, cat_cte.c.category == wastage_cat_cte.c.category
            )
        )
        .order_by(net_rev_expr.desc(), cat_cte.c.category.asc())
    )

    rows = db.execute(joined_stmt).all()
    categories: list[CategoryPerformanceItem] = []
    for r in rows:
        rev = _f(r.net_revenue)
        cogs = _f(r.cogs)
        gp = round(rev - cogs, 2)
        w_val = _f(r.wastage_value)
        total_rev = _f(r.total_net_revenue)
        if rev == 0 and w_val == 0 and (filters.start_date or filters.branch_id or filters.product_id):
            continue
        categories.append(
            CategoryPerformanceItem(
                category=str(r.category),
                net_revenue=rev,
                cogs=cogs,
                gross_profit=gp,
                gross_margin_pct=_pct(gp, rev),
                units_sold=_f(r.units_sold, 3),
                wastage_value=w_val,
                wastage_qty=_f(r.wastage_qty, 3),
                wastage_rate_pct=_pct(w_val, cogs + w_val),
                revenue_share_pct=_pct(rev, total_rev),
            )
        )

    return CategoryPerformanceResponse(filters=filters, categories=categories)


def get_top_products(
    db: Session,
    filters: AnalyticsFilters,
    sort_by: Literal["revenue", "profit", "units"] = "revenue",
    limit: int = 10,
) -> TopProductsResponse:
    """Return top N and bottom N products ranked via SQL window functions."""
    item_conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
    item_stmt = select(
        SaleItem.product_id.label("product_id"),
        func.coalesce(func.sum(SaleItem.net_revenue), 0).label("net_revenue"),
        func.coalesce(func.sum(SaleItem.cogs), 0).label("cogs"),
        func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
    )
    if item_conds:
        item_stmt = item_stmt.where(*item_conds)
    items_cte = item_stmt.group_by(SaleItem.product_id).cte("prod_items_cte")

    wastage_conds = _date_and_branch_conditions(
        Wastage.wastage_date, Wastage.branch_id, filters
    )
    wastage_stmt = select(
        Wastage.product_id.label("product_id"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("wastage_value"),
    )
    if wastage_conds:
        wastage_stmt = wastage_stmt.where(*wastage_conds)
    wastage_cte = wastage_stmt.group_by(Wastage.product_id).cte("prod_wastage_cte")

    rev_col = func.coalesce(items_cte.c.net_revenue, 0)
    cogs_col = func.coalesce(items_cte.c.cogs, 0)
    profit_col = (rev_col - cogs_col).label("gross_profit")
    units_col = func.coalesce(items_cte.c.units_sold, 0)

    prod_conds = _product_filter_conditions(Product.product_id, filters)
    base_stmt = (
        select(
            Product.product_id,
            Product.sku,
            Product.product_name,
            Product.category,
            rev_col.label("net_revenue"),
            cogs_col.label("cogs"),
            profit_col,
            units_col.label("units_sold"),
            func.coalesce(wastage_cte.c.wastage_value, 0).label("wastage_value"),
        )
        .select_from(
            Product.__table__.join(
                items_cte, Product.product_id == items_cte.c.product_id
            ).outerjoin(
                wastage_cte, Product.product_id == wastage_cte.c.product_id
            )
        )
    )
    if prod_conds:
        base_stmt = base_stmt.where(*prod_conds)
    metrics_cte = base_stmt.cte("product_metrics_cte")

    metric_col = {
        "revenue": metrics_cte.c.net_revenue,
        "profit": metrics_cte.c.gross_profit,
        "units": metrics_cte.c.units_sold,
    }[sort_by]

    top_rows = db.execute(
        select(
            metrics_cte,
            func.rank().over(order_by=metric_col.desc()).label("rank_num"),
        )
        .order_by(metric_col.desc(), metrics_cte.c.product_id.asc())
        .limit(limit)
    ).all()

    bottom_rows = db.execute(
        select(
            metrics_cte,
            func.rank().over(order_by=metric_col.asc()).label("rank_num"),
        )
        .order_by(metric_col.asc(), metrics_cte.c.product_id.asc())
        .limit(limit)
    ).all()

    def _to_item(r: Any) -> ProductPerformanceItem:
        rev = _f(r.net_revenue)
        gp = _f(r.gross_profit)
        return ProductPerformanceItem(
            product_id=str(r.product_id),
            sku=str(r.sku),
            product_name=str(r.product_name),
            category=str(r.category),
            net_revenue=rev,
            cogs=_f(r.cogs),
            gross_profit=gp,
            gross_margin_pct=_pct(gp, rev),
            units_sold=_f(r.units_sold, 3),
            wastage_value=_f(r.wastage_value),
            rank=_i(r.rank_num),
        )

    return TopProductsResponse(
        filters=filters,
        sort_by=sort_by,
        limit=limit,
        top_products=[_to_item(r) for r in top_rows],
        bottom_products=[_to_item(r) for r in bottom_rows],
    )


def get_branch_performance(
    db: Session, filters: AnalyticsFilters
) -> BranchPerformanceResponse:
    """Aggregate branch-wise revenue, gross profit, wastage, operational loss, and complaints."""
    has_product_scope = bool(filters.category or filters.product_id)

    item_conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
    item_stmt = select(
        SaleItem.branch_id.label("branch_id"),
        func.coalesce(func.sum(SaleItem.net_revenue), 0).label("item_net_revenue"),
        func.coalesce(func.sum(SaleItem.cogs), 0).label("cogs"),
        func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
        func.count(func.distinct(SaleItem.sale_id)).label("item_tx_count"),
    )
    if filters.category:
        item_stmt = item_stmt.join(Product, SaleItem.product_id == Product.product_id)
    item_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
    if item_conds:
        item_stmt = item_stmt.where(*item_conds)
    items_cte = item_stmt.group_by(SaleItem.branch_id).cte("br_items_cte")

    sale_conds = _sale_timestamp_conditions(filters)
    sale_stmt = select(
        Sale.branch_id.label("branch_id"),
        func.coalesce(func.sum(Sale.net_amount), 0).label("tx_net_revenue"),
        func.count(Sale.sale_id).label("tx_count"),
    )
    if sale_conds:
        sale_stmt = sale_stmt.where(*sale_conds)
    sales_cte = sale_stmt.group_by(Sale.branch_id).cte("br_sales_cte")

    wastage_conds = _date_and_branch_conditions(
        Wastage.wastage_date, Wastage.branch_id, filters
    )
    wastage_stmt = select(
        Wastage.branch_id.label("branch_id"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("wastage_value"),
    )
    if filters.category:
        wastage_stmt = wastage_stmt.join(Product, Wastage.product_id == Product.product_id)
    wastage_conds.extend(_product_filter_conditions(Wastage.product_id, filters))
    if wastage_conds:
        wastage_stmt = wastage_stmt.where(*wastage_conds)
    wastage_cte = wastage_stmt.group_by(Wastage.branch_id).cte("br_wastage_cte")

    rep_conds = _date_and_branch_conditions(
        Replacement.replacement_date, Replacement.branch_id, filters
    )
    rep_stmt = select(
        Replacement.branch_id.label("branch_id"),
        func.coalesce(
            func.sum(
                case(
                    (Replacement.also_logged_as_wastage.is_(False), Replacement.replacement_value),
                    else_=0,
                )
            ),
            0,
        ).label("inc_rep_loss"),
    )
    if filters.category:
        rep_stmt = rep_stmt.join(Product, Replacement.product_id == Product.product_id)
    rep_conds.extend(_product_filter_conditions(Replacement.product_id, filters))
    if rep_conds:
        rep_stmt = rep_stmt.where(*rep_conds)
    rep_cte = rep_stmt.group_by(Replacement.branch_id).cte("br_rep_grouped_cte")

    cmp_conds = _date_and_branch_conditions(
        Complaint.complaint_date, Complaint.branch_id, filters
    )
    cmp_stmt = select(
        Complaint.branch_id.label("branch_id"),
        func.count(Complaint.complaint_id).label("total_complaints"),
    )
    if filters.category:
        cmp_stmt = cmp_stmt.join(Product, Complaint.product_id == Product.product_id)
    cmp_conds.extend(_product_filter_conditions(Complaint.product_id, filters))
    if cmp_conds:
        cmp_stmt = cmp_stmt.where(*cmp_conds)
    cmp_cte = cmp_stmt.group_by(Complaint.branch_id).cte("br_cmp_cte")

    if has_product_scope:
        rev_expr = func.coalesce(items_cte.c.item_net_revenue, 0)
        tx_expr = func.coalesce(items_cte.c.item_tx_count, 0)
    else:
        rev_expr = case(
            (func.coalesce(sales_cte.c.tx_count, 0) > 0, func.coalesce(sales_cte.c.tx_net_revenue, 0)),
            else_=func.coalesce(items_cte.c.item_net_revenue, 0),
        )
        tx_expr = case(
            (func.coalesce(sales_cte.c.tx_count, 0) > 0, func.coalesce(sales_cte.c.tx_count, 0)),
            else_=func.coalesce(items_cte.c.item_tx_count, 0),
        )

    stmt = (
        select(
            Branch.branch_id,
            Branch.branch_name,
            Branch.city,
            Branch.region,
            Branch.store_format,
            rev_expr.label("net_revenue"),
            func.coalesce(items_cte.c.cogs, 0).label("cogs"),
            func.coalesce(items_cte.c.units_sold, 0).label("units_sold"),
            tx_expr.label("sales_transactions"),
            func.coalesce(wastage_cte.c.wastage_value, 0).label("wastage_value"),
            func.coalesce(rep_cte.c.inc_rep_loss, 0).label("inc_rep_loss"),
            func.coalesce(cmp_cte.c.total_complaints, 0).label("total_complaints"),
            func.rank().over(order_by=rev_expr.desc()).label("revenue_rank"),
        )
        .select_from(
            Branch.__table__.outerjoin(
                sales_cte, Branch.branch_id == sales_cte.c.branch_id
            )
            .outerjoin(items_cte, Branch.branch_id == items_cte.c.branch_id)
            .outerjoin(wastage_cte, Branch.branch_id == wastage_cte.c.branch_id)
            .outerjoin(rep_cte, Branch.branch_id == rep_cte.c.branch_id)
            .outerjoin(cmp_cte, Branch.branch_id == cmp_cte.c.branch_id)
        )
        .order_by(rev_expr.desc(), Branch.branch_id.asc())
    )
    if filters.branch_id:
        stmt = stmt.where(Branch.branch_id == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        stmt = stmt.where(Branch.branch_id.in_(filters.allowed_branch_ids))

    rows = db.execute(stmt).all()
    branches: list[BranchPerformanceItem] = []
    for r in rows:
        rev = _f(r.net_revenue)
        cogs = _f(r.cogs)
        gp = round(rev - cogs, 2)
        tx_cnt = _i(r.sales_transactions)
        w_val = _f(r.wastage_value)
        op_loss = round(w_val + _f(r.inc_rep_loss), 2)
        cmp_cnt = _i(r.total_complaints)

        branches.append(
            BranchPerformanceItem(
                branch_id=str(r.branch_id),
                branch_name=str(r.branch_name),
                city=str(r.city),
                region=str(r.region),
                store_format=str(r.store_format),
                net_revenue=rev,
                cogs=cogs,
                gross_profit=gp,
                gross_margin_pct=_pct(gp, rev),
                sales_transactions=tx_cnt,
                average_transaction_value=round(rev / tx_cnt, 2) if tx_cnt > 0 else 0.0,
                units_sold=_f(r.units_sold, 3),
                wastage_value=w_val,
                wastage_rate_pct=_pct(w_val, cogs + w_val),
                operational_loss=op_loss,
                total_complaints=cmp_cnt,
                complaint_rate_pct=_pct(float(cmp_cnt), float(tx_cnt)),
                revenue_rank=_i(r.revenue_rank),
            )
        )

    return BranchPerformanceResponse(filters=filters, branches=branches)


def get_inventory_analytics(
    db: Session, filters: AnalyticsFilters
) -> InventoryAnalyticsResponse:
    """Analyze latest inventory snapshots: low stock, category/branch breakdown, high-stock low-sales."""
    inv_conds = _date_and_branch_conditions(
        Inventory.snapshot_date, Inventory.branch_id, filters
    )
    inv_stmt = (
        select(
            Inventory.branch_id,
            Branch.branch_name,
            Branch.city,
            Inventory.product_id,
            Product.product_name,
            Product.category,
            Inventory.snapshot_date,
            Inventory.closing_stock,
            Inventory.reorder_level,
            Inventory.sold_qty,
            Inventory.stock_value,
            func.row_number()
            .over(
                partition_by=[Inventory.branch_id, Inventory.product_id],
                order_by=Inventory.snapshot_date.desc(),
            )
            .label("rn"),
        )
        .join(Branch, Inventory.branch_id == Branch.branch_id)
        .join(Product, Inventory.product_id == Product.product_id)
    )
    inv_conds.extend(_product_filter_conditions(Inventory.product_id, filters))
    if inv_conds:
        inv_stmt = inv_stmt.where(*inv_conds)

    ranked_cte = inv_stmt.cte("ranked_inventory_cte")
    latest_cte = (
        select(ranked_cte)
        .where(ranked_cte.c.rn == 1)
        .cte("latest_inventory_cte")
    )

    is_low_expr = case(
        (latest_cte.c.closing_stock <= latest_cte.c.reorder_level, 1), else_=0
    )
    is_oos_expr = case((latest_cte.c.closing_stock <= 0, 1), else_=0)
    is_high_slow_expr = case(
        (
            and_(
                latest_cte.c.closing_stock > latest_cte.c.reorder_level * 2,
                latest_cte.c.sold_qty < latest_cte.c.closing_stock * 0.25,
            ),
            1,
        ),
        else_=0,
    )

    summary_row = db.execute(
        select(
            func.count().label("total_skus"),
            func.coalesce(func.sum(latest_cte.c.closing_stock), 0).label("total_stock"),
            func.coalesce(func.sum(latest_cte.c.stock_value), 0).label("total_value"),
            func.coalesce(func.sum(is_low_expr), 0).label("low_stock_count"),
            func.coalesce(func.sum(is_oos_expr), 0).label("oos_count"),
            func.coalesce(func.sum(is_high_slow_expr), 0).label("high_slow_count"),
        )
    ).one()

    low_rows = db.execute(
        select(latest_cte)
        .where(latest_cte.c.closing_stock <= latest_cte.c.reorder_level)
        .order_by(
            (latest_cte.c.reorder_level - latest_cte.c.closing_stock).desc(),
            latest_cte.c.branch_id.asc(),
        )
        .limit(50)
    ).all()

    high_slow_rows = db.execute(
        select(latest_cte)
        .where(
            latest_cte.c.closing_stock > latest_cte.c.reorder_level * 2,
            latest_cte.c.sold_qty < latest_cte.c.closing_stock * 0.25,
        )
        .order_by(latest_cte.c.stock_value.desc())
        .limit(50)
    ).all()

    cat_rows = db.execute(
        select(
            latest_cte.c.category.label("label"),
            func.count().label("sku_count"),
            func.coalesce(func.sum(latest_cte.c.closing_stock), 0).label("closing_stock"),
            func.coalesce(func.sum(latest_cte.c.stock_value), 0).label("stock_value"),
            func.coalesce(func.sum(is_low_expr), 0).label("low_stock_count"),
        )
        .group_by(latest_cte.c.category)
        .order_by(func.sum(latest_cte.c.stock_value).desc())
    ).all()

    branch_rows = db.execute(
        select(
            latest_cte.c.branch_name.label("label"),
            latest_cte.c.city.label("secondary_label"),
            func.count().label("sku_count"),
            func.coalesce(func.sum(latest_cte.c.closing_stock), 0).label("closing_stock"),
            func.coalesce(func.sum(latest_cte.c.stock_value), 0).label("stock_value"),
            func.coalesce(func.sum(is_low_expr), 0).label("low_stock_count"),
        )
        .group_by(latest_cte.c.branch_id, latest_cte.c.branch_name, latest_cte.c.city)
        .order_by(func.sum(latest_cte.c.stock_value).desc())
    ).all()

    def _to_alert(r: Any) -> InventoryItemAlert:
        closing = _f(r.closing_stock, 3)
        reorder = _f(r.reorder_level, 3)
        return InventoryItemAlert(
            branch_id=str(r.branch_id),
            branch_name=str(r.branch_name),
            city=str(r.city),
            product_id=str(r.product_id),
            product_name=str(r.product_name),
            category=str(r.category),
            snapshot_date=r.snapshot_date,
            closing_stock=closing,
            reorder_level=reorder,
            sold_qty=_f(r.sold_qty, 3),
            stock_value=_f(r.stock_value),
            deficit_qty=round(max(0.0, reorder - closing), 3),
        )

    return InventoryAnalyticsResponse(
        filters=filters,
        summary=InventorySummary(
            total_skus_tracked=_i(summary_row.total_skus),
            total_closing_stock=_f(summary_row.total_stock, 3),
            total_stock_value=_f(summary_row.total_value),
            low_stock_count=_i(summary_row.low_stock_count),
            out_of_stock_count=_i(summary_row.oos_count),
            high_stock_low_sales_count=_i(summary_row.high_slow_count),
        ),
        low_stock_items=[_to_alert(r) for r in low_rows],
        category_breakdown=[
            InventoryBreakdownItem(
                label=str(r.label),
                sku_count=_i(r.sku_count),
                closing_stock=_f(r.closing_stock, 3),
                stock_value=_f(r.stock_value),
                low_stock_count=_i(r.low_stock_count),
            )
            for r in cat_rows
        ],
        branch_breakdown=[
            InventoryBreakdownItem(
                label=str(r.label),
                secondary_label=str(r.secondary_label),
                sku_count=_i(r.sku_count),
                closing_stock=_f(r.closing_stock, 3),
                stock_value=_f(r.stock_value),
                low_stock_count=_i(r.low_stock_count),
            )
            for r in branch_rows
        ],
        high_stock_low_sales=[_to_alert(r) for r in high_slow_rows],
    )


def get_wastage_analytics(
    db: Session,
    filters: AnalyticsFilters,
    granularity: Literal["day", "week", "month"] = "month",
) -> WastageAnalyticsResponse:
    """Aggregate wastage by product, branch, reason, trend, and replacement totals."""
    w_conds = _date_and_branch_conditions(Wastage.wastage_date, Wastage.branch_id, filters)
    w_conds.extend(_product_filter_conditions(Wastage.product_id, filters))

    r_conds = _date_and_branch_conditions(
        Replacement.replacement_date, Replacement.branch_id, filters
    )
    r_conds.extend(_product_filter_conditions(Replacement.product_id, filters))

    # Summary CTEs
    w_sum_stmt = select(
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("w_val"),
        func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("w_qty"),
        func.count(Wastage.wastage_id).label("w_cnt"),
    )
    if filters.category:
        w_sum_stmt = w_sum_stmt.join(Product, Wastage.product_id == Product.product_id)
    if w_conds:
        w_sum_stmt = w_sum_stmt.where(*w_conds)
    w_sum_row = db.execute(w_sum_stmt).one()

    r_sum_stmt = select(
        func.coalesce(func.sum(Replacement.replacement_value), 0).label("r_val"),
        func.coalesce(func.sum(Replacement.quantity_replaced), 0).label("r_qty"),
        func.coalesce(
            func.sum(
                case(
                    (Replacement.also_logged_as_wastage.is_(False), Replacement.replacement_value),
                    else_=0,
                )
            ),
            0,
        ).label("inc_r_val"),
    )
    if filters.category:
        r_sum_stmt = r_sum_stmt.join(Product, Replacement.product_id == Product.product_id)
    if r_conds:
        r_sum_stmt = r_sum_stmt.where(*r_conds)
    r_sum_row = db.execute(r_sum_stmt).one()

    total_w_val = _f(w_sum_row.w_val)
    inc_r_val = _f(r_sum_row.inc_r_val)

    # By Product (top 15)
    by_prod_stmt = (
        select(
            Wastage.product_id,
            Product.product_name,
            Product.category,
            func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("qty"),
            func.coalesce(func.sum(Wastage.wastage_value), 0).label("val"),
            func.count(Wastage.wastage_id).label("cnt"),
        )
        .join(Product, Wastage.product_id == Product.product_id)
    )
    if w_conds:
        by_prod_stmt = by_prod_stmt.where(*w_conds)
    by_prod_rows = db.execute(
        by_prod_stmt.group_by(
            Wastage.product_id, Product.product_name, Product.category
        )
        .order_by(func.sum(Wastage.wastage_value).desc())
        .limit(15)
    ).all()

    # By Branch (wastage + replacement CTEs)
    w_br_stmt = select(
        Wastage.branch_id.label("branch_id"),
        func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("w_qty"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("w_val"),
    )
    if filters.category:
        w_br_stmt = w_br_stmt.join(Product, Wastage.product_id == Product.product_id)
    if w_conds:
        w_br_stmt = w_br_stmt.where(*w_conds)
    w_br_cte = w_br_stmt.group_by(Wastage.branch_id).cte("w_br_cte")

    r_br_stmt = select(
        Replacement.branch_id.label("branch_id"),
        func.coalesce(func.sum(Replacement.replacement_value), 0).label("r_val"),
        func.coalesce(
            func.sum(
                case(
                    (Replacement.also_logged_as_wastage.is_(False), Replacement.replacement_value),
                    else_=0,
                )
            ),
            0,
        ).label("inc_r_val"),
    )
    if filters.category:
        r_br_stmt = r_br_stmt.join(Product, Replacement.product_id == Product.product_id)
    if r_conds:
        r_br_stmt = r_br_stmt.where(*r_conds)
    r_br_cte = r_br_stmt.group_by(Replacement.branch_id).cte("r_br_cte")

    br_stmt = (
        select(
            Branch.branch_id,
            Branch.branch_name,
            Branch.city,
            func.coalesce(w_br_cte.c.w_qty, 0).label("w_qty"),
            func.coalesce(w_br_cte.c.w_val, 0).label("w_val"),
            func.coalesce(r_br_cte.c.r_val, 0).label("r_val"),
            func.coalesce(r_br_cte.c.inc_r_val, 0).label("inc_r_val"),
        )
        .select_from(
            Branch.__table__.outerjoin(
                w_br_cte, Branch.branch_id == w_br_cte.c.branch_id
            ).outerjoin(r_br_cte, Branch.branch_id == r_br_cte.c.branch_id)
        )
        .order_by(func.coalesce(w_br_cte.c.w_val, 0).desc(), Branch.branch_id.asc())
    )
    if filters.branch_id:
        br_stmt = br_stmt.where(Branch.branch_id == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        br_stmt = br_stmt.where(Branch.branch_id.in_(filters.allowed_branch_ids))
    by_br_rows = db.execute(br_stmt).all()

    # By Reason
    reason_stmt = select(
        Wastage.reason,
        func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("qty"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("val"),
        func.count(Wastage.wastage_id).label("cnt"),
    )
    if filters.category:
        reason_stmt = reason_stmt.join(Product, Wastage.product_id == Product.product_id)
    if w_conds:
        reason_stmt = reason_stmt.where(*w_conds)
    by_reason_rows = db.execute(
        reason_stmt.group_by(Wastage.reason).order_by(
            func.sum(Wastage.wastage_value).desc()
        )
    ).all()

    # Trend (wastage + replacement combined by period)
    w_per = _period_expr(db, Wastage.wastage_date, granularity).label("period")
    w_tr_stmt = select(
        w_per,
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("w_val"),
        func.coalesce(func.sum(Wastage.quantity_wasted), 0).label("w_qty"),
    )
    if filters.category:
        w_tr_stmt = w_tr_stmt.join(Product, Wastage.product_id == Product.product_id)
    if w_conds:
        w_tr_stmt = w_tr_stmt.where(*w_conds)
    w_tr_rows = db.execute(w_tr_stmt.group_by(w_per).order_by(w_per.asc())).all()

    r_per = _period_expr(db, Replacement.replacement_date, granularity).label("period")
    r_tr_stmt = select(
        r_per,
        func.coalesce(func.sum(Replacement.replacement_value), 0).label("r_val"),
        func.coalesce(func.sum(Replacement.quantity_replaced), 0).label("r_qty"),
    )
    if filters.category:
        r_tr_stmt = r_tr_stmt.join(Product, Replacement.product_id == Product.product_id)
    if r_conds:
        r_tr_stmt = r_tr_stmt.where(*r_conds)
    r_tr_rows = db.execute(r_tr_stmt.group_by(r_per).order_by(r_per.asc())).all()

    trend_map: dict[str, dict[str, float]] = {}
    for r in w_tr_rows:
        p = str(r.period)
        trend_map[p] = {
            "w_val": _f(r.w_val),
            "w_qty": _f(r.w_qty, 3),
            "r_val": 0.0,
            "r_qty": 0.0,
        }
    for r in r_tr_rows:
        p = str(r.period)
        entry = trend_map.setdefault(
            p, {"w_val": 0.0, "w_qty": 0.0, "r_val": 0.0, "r_qty": 0.0}
        )
        entry["r_val"] = _f(r.r_val)
        entry["r_qty"] = _f(r.r_qty, 3)

    trend = [
        WastageTrendPoint(
            period=period,
            wastage_value=vals["w_val"],
            quantity_wasted=vals["w_qty"],
            replacement_value=vals["r_val"],
            quantity_replaced=vals["r_qty"],
        )
        for period, vals in sorted(trend_map.items())
    ]

    return WastageAnalyticsResponse(
        filters=filters,
        granularity=granularity,
        summary=WastageSummary(
            total_wastage_value=total_w_val,
            total_quantity_wasted=_f(w_sum_row.w_qty, 3),
            total_wastage_events=_i(w_sum_row.w_cnt),
            total_replacement_value=_f(r_sum_row.r_val),
            total_quantity_replaced=_f(r_sum_row.r_qty, 3),
            incremental_replacement_loss=inc_r_val,
            operational_loss=round(total_w_val + inc_r_val, 2),
        ),
        by_product=[
            WastageByProductItem(
                product_id=str(r.product_id),
                product_name=str(r.product_name),
                category=str(r.category),
                quantity_wasted=_f(r.qty, 3),
                wastage_value=_f(r.val),
                event_count=_i(r.cnt),
            )
            for r in by_prod_rows
        ],
        by_branch=[
            WastageByBranchItem(
                branch_id=str(r.branch_id),
                branch_name=str(r.branch_name),
                city=str(r.city),
                quantity_wasted=_f(r.w_qty, 3),
                wastage_value=_f(r.w_val),
                replacement_value=_f(r.r_val),
                operational_loss=round(_f(r.w_val) + _f(r.inc_r_val), 2),
            )
            for r in by_br_rows
        ],
        by_reason=[
            WastageByReasonItem(
                reason=str(r.reason),
                quantity_wasted=_f(r.qty, 3),
                wastage_value=_f(r.val),
                event_count=_i(r.cnt),
                share_pct=_pct(_f(r.val), total_w_val),
            )
            for r in by_reason_rows
        ],
        trend=trend,
    )


def get_complaints_analytics(
    db: Session,
    filters: AnalyticsFilters,
    granularity: Literal["day", "week", "month"] = "month",
) -> ComplaintsAnalyticsResponse:
    """Aggregate complaints by issue type, branch, status, severity, and time trend."""
    c_conds = _date_and_branch_conditions(
        Complaint.complaint_date, Complaint.branch_id, filters
    )
    c_conds.extend(_product_filter_conditions(Complaint.product_id, filters))

    def _base_complaint_select(*cols: Any) -> Any:
        stmt = select(*cols)
        if filters.category:
            stmt = stmt.join(Product, Complaint.product_id == Product.product_id)
        if c_conds:
            stmt = stmt.where(*c_conds)
        return stmt

    sum_row = db.execute(
        _base_complaint_select(
            func.count(Complaint.complaint_id).label("total"),
            func.coalesce(
                func.sum(case((Complaint.status.in_(["Open", "In Progress"]), 1), else_=0)),
                0,
            ).label("open_cnt"),
            func.coalesce(
                func.sum(case((Complaint.status == "Resolved", 1), else_=0)), 0
            ).label("resolved_cnt"),
            func.coalesce(
                func.sum(case((Complaint.status == "Escalated", 1), else_=0)), 0
            ).label("escalated_cnt"),
            func.avg(Complaint.resolution_hours).label("avg_res_hrs"),
        )
    ).one()

    total_complaints = _i(sum_row.total)

    # Sales transactions in matching scope for complaint rate
    has_product_scope = bool(filters.category or filters.product_id)
    if has_product_scope:
        tx_stmt = select(func.count(func.distinct(SaleItem.sale_id)))
        if filters.category:
            tx_stmt = tx_stmt.join(Product, SaleItem.product_id == Product.product_id)
        tx_conds = _date_and_branch_conditions(
            SaleItem.sale_date, SaleItem.branch_id, filters
        )
        tx_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
        if tx_conds:
            tx_stmt = tx_stmt.where(*tx_conds)
        total_tx = _i(db.execute(tx_stmt).scalar_one())
    else:
        tx_stmt = select(func.count(Sale.sale_id))
        tx_conds = _sale_timestamp_conditions(filters)
        if tx_conds:
            tx_stmt = tx_stmt.where(*tx_conds)
        total_tx = _i(db.execute(tx_stmt).scalar_one())

    def _grouped(col: Any) -> list[ComplaintGroupItem]:
        rows = db.execute(
            _base_complaint_select(
                col.label("label"),
                func.count(Complaint.complaint_id).label("cnt"),
                func.avg(Complaint.resolution_hours).label("avg_hrs"),
            )
            .group_by(col)
            .order_by(func.count(Complaint.complaint_id).desc())
        ).all()
        return [
            ComplaintGroupItem(
                label=str(r.label),
                count=_i(r.cnt),
                share_pct=_pct(float(_i(r.cnt)), float(total_complaints)),
                avg_resolution_hours=_f(r.avg_hrs) if r.avg_hrs is not None else None,
            )
            for r in rows
        ]

    # By branch CTEs
    c_br_cte = (
        _base_complaint_select(
            Complaint.branch_id.label("branch_id"),
            func.count(Complaint.complaint_id).label("total_cnt"),
            func.coalesce(
                func.sum(case((Complaint.status != "Resolved", 1), else_=0)), 0
            ).label("unresolved_cnt"),
        )
        .group_by(Complaint.branch_id)
        .cte("cmp_br_cte")
    )

    if has_product_scope:
        tx_br_stmt = select(
            SaleItem.branch_id.label("branch_id"),
            func.count(func.distinct(SaleItem.sale_id)).label("tx_cnt"),
        )
        if filters.category:
            tx_br_stmt = tx_br_stmt.join(Product, SaleItem.product_id == Product.product_id)
        tx_conds = _date_and_branch_conditions(
            SaleItem.sale_date, SaleItem.branch_id, filters
        )
        tx_conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
        if tx_conds:
            tx_br_stmt = tx_br_stmt.where(*tx_conds)
        tx_br_cte = tx_br_stmt.group_by(SaleItem.branch_id).cte("cmp_tx_br_cte")
    else:
        tx_br_stmt = select(
            Sale.branch_id.label("branch_id"),
            func.count(Sale.sale_id).label("tx_cnt"),
        )
        tx_conds = _sale_timestamp_conditions(filters)
        if tx_conds:
            tx_br_stmt = tx_br_stmt.where(*tx_conds)
        tx_br_cte = tx_br_stmt.group_by(Sale.branch_id).cte("cmp_tx_br_cte")

    br_stmt = (
        select(
            Branch.branch_id,
            Branch.branch_name,
            Branch.city,
            func.coalesce(c_br_cte.c.total_cnt, 0).label("total_cnt"),
            func.coalesce(c_br_cte.c.unresolved_cnt, 0).label("unresolved_cnt"),
            func.coalesce(tx_br_cte.c.tx_cnt, 0).label("tx_cnt"),
        )
        .select_from(
            Branch.__table__.outerjoin(
                c_br_cte, Branch.branch_id == c_br_cte.c.branch_id
            ).outerjoin(tx_br_cte, Branch.branch_id == tx_br_cte.c.branch_id)
        )
        .order_by(func.coalesce(c_br_cte.c.total_cnt, 0).desc(), Branch.branch_id.asc())
    )
    if filters.branch_id:
        br_stmt = br_stmt.where(Branch.branch_id == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        br_stmt = br_stmt.where(Branch.branch_id.in_(filters.allowed_branch_ids))
    br_rows = db.execute(br_stmt).all()

    # Trend
    c_per = _period_expr(db, Complaint.complaint_date, granularity).label("period")
    tr_rows = db.execute(
        _base_complaint_select(
            c_per,
            func.count(Complaint.complaint_id).label("total_cnt"),
            func.coalesce(
                func.sum(case((Complaint.status == "Resolved", 1), else_=0)), 0
            ).label("resolved_cnt"),
            func.avg(Complaint.resolution_hours).label("avg_hrs"),
        )
        .group_by(c_per)
        .order_by(c_per.asc())
    ).all()

    return ComplaintsAnalyticsResponse(
        filters=filters,
        granularity=granularity,
        summary=ComplaintsSummary(
            total_complaints=total_complaints,
            open_complaints=_i(sum_row.open_cnt),
            resolved_complaints=_i(sum_row.resolved_cnt),
            escalated_complaints=_i(sum_row.escalated_cnt),
            avg_resolution_hours=_f(sum_row.avg_res_hrs)
            if sum_row.avg_res_hrs is not None
            else None,
            complaint_rate_pct=_pct(float(total_complaints), float(total_tx)),
        ),
        by_type=_grouped(Complaint.issue_category),
        by_branch=[
            ComplaintByBranchItem(
                branch_id=str(r.branch_id),
                branch_name=str(r.branch_name),
                city=str(r.city),
                total_complaints=_i(r.total_cnt),
                unresolved_complaints=_i(r.unresolved_cnt),
                sales_transactions=_i(r.tx_cnt),
                complaint_rate_pct=_pct(float(_i(r.total_cnt)), float(_i(r.tx_cnt))),
            )
            for r in br_rows
        ],
        by_status=_grouped(Complaint.status),
        by_severity=_grouped(Complaint.severity),
        trend=[
            ComplaintTrendPoint(
                period=str(r.period),
                total_complaints=_i(r.total_cnt),
                resolved_complaints=_i(r.resolved_cnt),
                avg_resolution_hours=_f(r.avg_hrs) if r.avg_hrs is not None else None,
            )
            for r in tr_rows
        ],
    )


def get_sales_distribution(
    db: Session, filters: AnalyticsFilters
) -> SalesDistributionResponse:
    """Compute SQL-side ticket value buckets, payment methods, weekday, and hourly distributions."""
    sale_conds = _sale_timestamp_conditions(filters)
    if filters.category or filters.product_id:
        sale_conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))

    filtered_sales_cte = select(
        Sale.sale_id,
        Sale.sale_timestamp,
        Sale.payment_method,
        Sale.net_amount,
    )
    if sale_conds:
        filtered_sales_cte = filtered_sales_cte.where(*sale_conds)
    sales_cte = filtered_sales_cte.cte("dist_sales_cte")

    total_tx = _i(db.execute(select(func.count(sales_cte.c.sale_id))).scalar_one())

    bucket_expr = case(
        (sales_cte.c.net_amount < 250, literal("0-250")),
        (sales_cte.c.net_amount < 500, literal("250-500")),
        (sales_cte.c.net_amount < 1000, literal("500-1000")),
        (sales_cte.c.net_amount < 2500, literal("1000-2500")),
        else_=literal("2500+"),
    )
    bucket_order_expr = case(
        (sales_cte.c.net_amount < 250, 1),
        (sales_cte.c.net_amount < 500, 2),
        (sales_cte.c.net_amount < 1000, 3),
        (sales_cte.c.net_amount < 2500, 4),
        else_=5,
    )

    bucket_rows = db.execute(
        select(
            bucket_expr.label("bucket"),
            bucket_order_expr.label("bucket_order"),
            func.count(sales_cte.c.sale_id).label("tx_cnt"),
            func.coalesce(func.sum(sales_cte.c.net_amount), 0).label("rev"),
        )
        .group_by(bucket_expr, bucket_order_expr)
        .order_by(bucket_order_expr.asc())
    ).all()

    payment_rows = db.execute(
        select(
            sales_cte.c.payment_method.label("payment_method"),
            func.count(sales_cte.c.sale_id).label("tx_cnt"),
            func.coalesce(func.sum(sales_cte.c.net_amount), 0).label("rev"),
        )
        .group_by(sales_cte.c.payment_method)
        .order_by(func.count(sales_cte.c.sale_id).desc())
    ).all()

    dow_expr = _weekday_expr(db, sales_cte.c.sale_timestamp).label("dow")
    dow_rows = db.execute(
        select(
            dow_expr,
            func.count(sales_cte.c.sale_id).label("tx_cnt"),
            func.coalesce(func.sum(sales_cte.c.net_amount), 0).label("rev"),
        )
        .group_by(dow_expr)
        .order_by(dow_expr.asc())
    ).all()

    hour_expr = _hour_expr(db, sales_cte.c.sale_timestamp).label("hr")
    hour_rows = db.execute(
        select(
            hour_expr,
            func.count(sales_cte.c.sale_id).label("tx_cnt"),
            func.coalesce(func.sum(sales_cte.c.net_amount), 0).label("rev"),
        )
        .group_by(hour_expr)
        .order_by(hour_expr.asc())
    ).all()

    return SalesDistributionResponse(
        filters=filters,
        total_transactions=total_tx,
        transaction_buckets=[
            TransactionBucketItem(
                bucket=str(r.bucket),
                transaction_count=_i(r.tx_cnt),
                total_revenue=_f(r.rev),
                share_pct=_pct(float(_i(r.tx_cnt)), float(total_tx)),
            )
            for r in bucket_rows
        ],
        payment_methods=[
            PaymentMethodItem(
                payment_method=str(r.payment_method),
                transaction_count=_i(r.tx_cnt),
                total_revenue=_f(r.rev),
                average_transaction_value=round(_f(r.rev) / _i(r.tx_cnt), 2)
                if _i(r.tx_cnt) > 0
                else 0.0,
                share_pct=_pct(float(_i(r.tx_cnt)), float(total_tx)),
            )
            for r in payment_rows
        ],
        day_of_week=[
            DayOfWeekSalesItem(
                day_index=_i(r.dow),
                day_name=DAY_NAMES[_i(r.dow) % 7],
                transaction_count=_i(r.tx_cnt),
                total_revenue=_f(r.rev),
                average_transaction_value=round(_f(r.rev) / _i(r.tx_cnt), 2)
                if _i(r.tx_cnt) > 0
                else 0.0,
            )
            for r in dow_rows
        ],
        hourly_breakdown=[
            HourlySalesItem(
                hour=_i(r.hr),
                hour_label=f"{_i(r.hr):02d}:00",
                transaction_count=_i(r.tx_cnt),
                total_revenue=_f(r.rev),
            )
            for r in hour_rows
        ],
    )


def _serialize_explorer_value(val: Any) -> Any:
    """Convert SQLAlchemy column values into JSON-safe primitives."""
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, date):
        return val.isoformat()
    return val


def get_explorer_records(
    db: Session,
    filters: AnalyticsFilters,
    dataset: Literal[
        "branches",
        "products",
        "sales",
        "sale_items",
        "inventory",
        "wastage",
        "complaints",
        "replacements",
    ] = "sale_items",
    search: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 25,
) -> ExplorerResponse:
    """Return paginated, searchable, sortable records for any InsightX table."""
    dataset_configs: dict[str, dict[str, Any]] = {
        "branches": {
            "model": Branch,
            "default_sort": "branch_id",
            "date_col": None,
            "branch_col": Branch.branch_id,
            "product_col": None,
            "join_product": False,
            "search_cols": [
                Branch.branch_id,
                Branch.branch_name,
                Branch.city,
                Branch.region,
                Branch.store_format,
                Branch.manager_name,
            ],
            "columns": [
                ("branch_id", "Branch ID", "string"),
                ("branch_name", "Branch Name", "string"),
                ("city", "City", "string"),
                ("region", "Region", "string"),
                ("store_format", "Format", "string"),
                ("floor_area_sqft", "Floor Area (sq ft)", "number"),
                ("opening_date", "Opening Date", "date"),
                ("manager_name", "Manager", "string"),
                ("is_active", "Active", "boolean"),
            ],
        },
        "products": {
            "model": Product,
            "default_sort": "product_id",
            "date_col": None,
            "branch_col": None,
            "product_col": Product.product_id,
            "join_product": False,
            "search_cols": [
                Product.product_id,
                Product.sku,
                Product.product_name,
                Product.category,
                Product.sub_category,
                Product.brand,
            ],
            "columns": [
                ("product_id", "Product ID", "string"),
                ("sku", "SKU", "string"),
                ("product_name", "Product Name", "string"),
                ("category", "Category", "string"),
                ("brand", "Brand", "string"),
                ("unit_of_measure", "Unit", "string"),
                ("cost_price", "Cost Price", "currency"),
                ("selling_price", "Selling Price", "currency"),
                ("gst_rate", "GST %", "number"),
                ("is_perishable", "Perishable", "boolean"),
                ("shelf_life_days", "Shelf Life (d)", "number"),
            ],
        },
        "sales": {
            "model": Sale,
            "default_sort": "sale_timestamp",
            "date_col": None,
            "branch_col": Sale.branch_id,
            "product_col": None,
            "join_product": False,
            "search_cols": [
                Sale.sale_id,
                Sale.branch_id,
                Sale.payment_method,
                Sale.customer_segment,
            ],
            "columns": [
                ("sale_id", "Sale ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("sale_timestamp", "Timestamp", "datetime"),
                ("payment_method", "Payment", "string"),
                ("customer_segment", "Segment", "string"),
                ("gross_amount", "Gross Amount", "currency"),
                ("discount_amount", "Discount", "currency"),
                ("net_amount", "Net Amount", "currency"),
                ("total_items", "Items", "number"),
            ],
        },
        "sale_items": {
            "model": SaleItem,
            "default_sort": "sale_date",
            "date_col": SaleItem.sale_date,
            "branch_col": SaleItem.branch_id,
            "product_col": SaleItem.product_id,
            "join_product": True,
            "search_cols": [
                SaleItem.sale_item_id,
                SaleItem.sale_id,
                SaleItem.branch_id,
                SaleItem.product_id,
                Product.product_name,
                Product.category,
            ],
            "columns": [
                ("sale_item_id", "Item ID", "string"),
                ("sale_id", "Sale ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("product_id", "Product ID", "string"),
                ("sale_date", "Sale Date", "date"),
                ("quantity", "Quantity", "number"),
                ("unit_price", "Unit Price", "currency"),
                ("unit_cost", "Unit Cost", "currency"),
                ("discount_amount", "Discount", "currency"),
                ("net_revenue", "Net Revenue", "currency"),
                ("cogs", "COGS", "currency"),
            ],
        },
        "inventory": {
            "model": Inventory,
            "default_sort": "snapshot_date",
            "date_col": Inventory.snapshot_date,
            "branch_col": Inventory.branch_id,
            "product_col": Inventory.product_id,
            "join_product": True,
            "search_cols": [
                Inventory.inventory_id,
                Inventory.branch_id,
                Inventory.product_id,
                Product.product_name,
                Product.category,
            ],
            "columns": [
                ("inventory_id", "Inventory ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("product_id", "Product ID", "string"),
                ("snapshot_date", "Snapshot Date", "date"),
                ("opening_stock", "Opening", "number"),
                ("received_qty", "Received", "number"),
                ("sold_qty", "Sold", "number"),
                ("wasted_qty", "Wasted", "number"),
                ("closing_stock", "Closing", "number"),
                ("reorder_level", "Reorder Lvl", "number"),
                ("stock_value", "Stock Value", "currency"),
            ],
        },
        "wastage": {
            "model": Wastage,
            "default_sort": "wastage_date",
            "date_col": Wastage.wastage_date,
            "branch_col": Wastage.branch_id,
            "product_col": Wastage.product_id,
            "join_product": True,
            "search_cols": [
                Wastage.wastage_id,
                Wastage.branch_id,
                Wastage.product_id,
                Wastage.reason,
                Wastage.recorded_by,
                Product.product_name,
                Product.category,
            ],
            "columns": [
                ("wastage_id", "Wastage ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("product_id", "Product ID", "string"),
                ("wastage_date", "Wastage Date", "date"),
                ("quantity_wasted", "Qty Wasted", "number"),
                ("unit_cost", "Unit Cost", "currency"),
                ("wastage_value", "Wastage Value", "currency"),
                ("reason", "Reason", "string"),
                ("recorded_by", "Recorded By", "string"),
            ],
        },
        "complaints": {
            "model": Complaint,
            "default_sort": "complaint_date",
            "date_col": Complaint.complaint_date,
            "branch_col": Complaint.branch_id,
            "product_col": Complaint.product_id,
            "join_product": True,
            "search_cols": [
                Complaint.complaint_id,
                Complaint.branch_id,
                Complaint.product_id,
                Complaint.sale_id,
                Complaint.issue_category,
                Complaint.severity,
                Complaint.status,
                Complaint.channel,
                Complaint.description,
            ],
            "columns": [
                ("complaint_id", "Complaint ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("product_id", "Product ID", "string"),
                ("sale_id", "Sale ID", "string"),
                ("complaint_date", "Date", "date"),
                ("issue_category", "Issue Type", "string"),
                ("severity", "Severity", "string"),
                ("status", "Status", "string"),
                ("channel", "Channel", "string"),
                ("resolution_hours", "Resolution (h)", "number"),
            ],
        },
        "replacements": {
            "model": Replacement,
            "default_sort": "replacement_date",
            "date_col": Replacement.replacement_date,
            "branch_col": Replacement.branch_id,
            "product_col": Replacement.product_id,
            "join_product": True,
            "search_cols": [
                Replacement.replacement_id,
                Replacement.branch_id,
                Replacement.product_id,
                Replacement.sale_id,
                Replacement.complaint_id,
                Replacement.reason,
                Product.product_name,
            ],
            "columns": [
                ("replacement_id", "Replacement ID", "string"),
                ("branch_id", "Branch ID", "string"),
                ("product_id", "Product ID", "string"),
                ("sale_id", "Sale ID", "string"),
                ("complaint_id", "Complaint ID", "string"),
                ("replacement_date", "Date", "date"),
                ("quantity_replaced", "Qty", "number"),
                ("unit_cost", "Unit Cost", "currency"),
                ("replacement_value", "Replacement Value", "currency"),
                ("reason", "Reason", "string"),
                ("also_logged_as_wastage", "Also Wastage", "boolean"),
            ],
        },
    }

    cfg = dataset_configs[dataset]
    model = cfg["model"]
    col_defs: list[tuple[str, str, str]] = cfg["columns"]
    allowed_sort_cols = {col_key: getattr(model, col_key) for col_key, _, _ in col_defs}

    resolved_sort_by = sort_by if sort_by in allowed_sort_cols else cfg["default_sort"]
    sort_col = allowed_sort_cols[resolved_sort_by]
    order_clause = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    conds: list[Any] = []
    if dataset == "sales":
        conds.extend(_sale_timestamp_conditions(filters))
        if filters.category or filters.product_id:
            conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
    else:
        if cfg["date_col"] is not None:
            if filters.start_date:
                conds.append(cfg["date_col"] >= filters.start_date)
            if filters.end_date:
                conds.append(cfg["date_col"] <= filters.end_date)
        if cfg["branch_col"] is not None:
            if filters.branch_id:
                conds.append(cfg["branch_col"] == filters.branch_id)
            elif filters.allowed_branch_ids is not None:
                conds.append(cfg["branch_col"].in_(filters.allowed_branch_ids))
        if cfg["product_col"] is not None and filters.product_id:
            conds.append(cfg["product_col"] == filters.product_id)
        if filters.category:
            if dataset == "products":
                conds.append(Product.category == filters.category)
            elif cfg["join_product"]:
                conds.append(Product.category == filters.category)

    search_term = search.strip() if search and search.strip() else None
    if search_term:
        like_pattern = f"%{search_term}%"
        conds.append(or_(*(col.ilike(like_pattern) for col in cfg["search_cols"])))

    needs_product_join = cfg["join_product"] and (
        bool(filters.category)
        or (
            search_term is not None
            and any(col.class_ is Product for col in cfg["search_cols"])
        )
    )

    base_stmt = select(model)
    count_stmt = select(func.count()).select_from(model)
    if needs_product_join:
        base_stmt = base_stmt.outerjoin(
            Product, getattr(model, "product_id") == Product.product_id
        )
        count_stmt = count_stmt.outerjoin(
            Product, getattr(model, "product_id") == Product.product_id
        )
    if conds:
        base_stmt = base_stmt.where(*conds)
        count_stmt = count_stmt.where(*conds)

    total = _i(db.execute(count_stmt).scalar_one())
    total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
    safe_page = min(page, total_pages)
    offset = (safe_page - 1) * page_size

    records = (
        db.execute(base_stmt.order_by(order_clause).limit(page_size).offset(offset))
        .scalars()
        .all()
    )

    rows = [
        {
            col_key: _serialize_explorer_value(getattr(rec, col_key))
            for col_key, _, _ in col_defs
        }
        for rec in records
    ]

    return ExplorerResponse(
        dataset=dataset,
        filters=filters,
        columns=[
            ExplorerColumnMeta(key=k, label=lbl, data_type=dtype)
            for k, lbl, dtype in col_defs
        ],
        rows=rows,
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        sort_by=resolved_sort_by,
        sort_dir=sort_dir,
    )
