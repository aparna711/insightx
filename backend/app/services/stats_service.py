"""SciPy / NumPy / Pandas statistical analysis and hypothesis testing service."""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from scipy import stats as scipy_stats
from sqlalchemy import case, func, select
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
from app.schemas.analytics import AnalyticsFilters
from app.schemas.stats import (
    CategoryFrequencyGroup,
    CorrelationCell,
    CorrelationsResponse,
    CorrelationVariableMeta,
    DescriptiveStatsResponse,
    FrequencyValueItem,
    HistogramBin,
    HypothesisGroupSummary,
    HypothesisPresetItem,
    HypothesisTestRequest,
    HypothesisTestResponse,
    NotableCorrelationPair,
    ScatterPoint,
    VariableDescriptiveStats,
)
from app.services.analytics_service import (
    _date_and_branch_conditions,
    _product_filter_conditions,
    _sale_ids_matching_product_filters,
    _sale_timestamp_conditions,
)

DATASET_NUMERIC_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "sales": [
        ("net_amount", "Net Amount (₹)"),
        ("gross_amount", "Gross Amount (₹)"),
        ("discount_amount", "Discount Amount (₹)"),
        ("total_items", "Items in Basket"),
    ],
    "sale_items": [
        ("net_revenue", "Net Revenue (₹)"),
        ("cogs", "COGS (₹)"),
        ("quantity", "Quantity Sold"),
        ("unit_price", "Unit Price (₹)"),
        ("unit_cost", "Unit Cost (₹)"),
        ("discount_amount", "Line Discount (₹)"),
    ],
    "products": [
        ("selling_price", "Selling Price (₹)"),
        ("cost_price", "Cost Price (₹)"),
        ("gst_rate", "GST Rate (%)"),
        ("shelf_life_days", "Shelf Life (Days)"),
    ],
    "wastage": [
        ("wastage_value", "Wastage Value (₹)"),
        ("quantity_wasted", "Quantity Wasted"),
        ("unit_cost", "Unit Cost (₹)"),
    ],
    "complaints": [
        ("resolution_hours", "Resolution Hours"),
    ],
    "replacements": [
        ("replacement_value", "Replacement Value (₹)"),
        ("quantity_replaced", "Quantity Replaced"),
        ("unit_cost", "Unit Cost (₹)"),
        ("unit_price", "Unit Price (₹)"),
    ],
    "inventory": [
        ("closing_stock", "Closing Stock"),
        ("stock_value", "Stock Value (₹)"),
        ("sold_qty", "Sold Qty"),
        ("wasted_qty", "Wasted Qty"),
        ("reorder_level", "Reorder Level"),
    ],
}


VARIABLE_UNITS: dict[str, str] = {
    "net_amount": "₹",
    "gross_amount": "₹",
    "discount_amount": "₹",
    "total_items": "items",
    "net_revenue": "₹",
    "cogs": "₹",
    "quantity": "units",
    "unit_price": "₹",
    "unit_cost": "₹",
    "selling_price": "₹",
    "cost_price": "₹",
    "gst_rate": "%",
    "shelf_life_days": "days",
    "wastage_value": "₹",
    "quantity_wasted": "units",
    "resolution_hours": "hours",
    "replacement_value": "₹",
    "quantity_replaced": "units",
    "closing_stock": "units",
    "stock_value": "₹",
    "sold_qty": "units",
    "wasted_qty": "units",
    "reorder_level": "units",
    "transactions": "records",
    "complaints": "records",
    "floor_area_sqft": "sq ft",
}


def _resolve_unit(variable: str) -> str:
    """Resolve canonical display unit for a numerical or branch metric variable."""
    return VARIABLE_UNITS.get(variable, "")


def _safe_float(val: Any, ndigits: int = 4) -> float:
    """Convert numeric scalar to finite rounded float (0.0 fallback for NaN/Inf)."""
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(f):
        return 0.0
    return round(f, ndigits)


def _load_numeric_dataframe(
    db: Session,
    dataset: str,
    filters: AnalyticsFilters,
) -> pd.DataFrame:
    """Load only filtered numerical columns for the requested dataset from MySQL/SQLite."""
    if dataset not in DATASET_NUMERIC_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported dataset '{dataset}' for statistics.",
        )

    col_specs = DATASET_NUMERIC_COLUMNS[dataset]
    col_names = [c[0] for c in col_specs]

    if dataset == "sales":
        conds = _sale_timestamp_conditions(filters)
        if filters.category or filters.product_id:
            conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
        stmt = select(*(getattr(Sale, c) for c in col_names))
        if conds:
            stmt = stmt.where(*conds)
    elif dataset == "sale_items":
        conds = _date_and_branch_conditions(
            SaleItem.sale_date, SaleItem.branch_id, filters
        )
        conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
        stmt = select(*(getattr(SaleItem, c) for c in col_names))
        if filters.category:
            stmt = stmt.join(Product, SaleItem.product_id == Product.product_id)
        if conds:
            stmt = stmt.where(*conds)
    elif dataset == "products":
        conds = _product_filter_conditions(Product.product_id, filters)
        stmt = select(*(getattr(Product, c) for c in col_names))
        if conds:
            stmt = stmt.where(*conds)
    elif dataset == "wastage":
        conds = _date_and_branch_conditions(
            Wastage.wastage_date, Wastage.branch_id, filters
        )
        conds.extend(_product_filter_conditions(Wastage.product_id, filters))
        stmt = select(*(getattr(Wastage, c) for c in col_names))
        if filters.category:
            stmt = stmt.join(Product, Wastage.product_id == Product.product_id)
        if conds:
            stmt = stmt.where(*conds)
    elif dataset == "complaints":
        conds = _date_and_branch_conditions(
            Complaint.complaint_date, Complaint.branch_id, filters
        )
        conds.extend(_product_filter_conditions(Complaint.product_id, filters))
        stmt = select(*(getattr(Complaint, c) for c in col_names))
        if filters.category:
            stmt = stmt.join(Product, Complaint.product_id == Product.product_id)
        if conds:
            stmt = stmt.where(*conds)
    elif dataset == "replacements":
        conds = _date_and_branch_conditions(
            Replacement.replacement_date, Replacement.branch_id, filters
        )
        conds.extend(_product_filter_conditions(Replacement.product_id, filters))
        stmt = select(*(getattr(Replacement, c) for c in col_names))
        if filters.category:
            stmt = stmt.join(Product, Replacement.product_id == Product.product_id)
        if conds:
            stmt = stmt.where(*conds)
    else:  # inventory
        conds = _date_and_branch_conditions(
            Inventory.snapshot_date, Inventory.branch_id, filters
        )
        conds.extend(_product_filter_conditions(Inventory.product_id, filters))
        stmt = select(*(getattr(Inventory, c) for c in col_names))
        if filters.category:
            stmt = stmt.join(Product, Inventory.product_id == Product.product_id)
        if conds:
            stmt = stmt.where(*conds)

    rows = db.execute(stmt).all()
    if not rows:
        return pd.DataFrame(columns=col_names)
    df = pd.DataFrame([tuple(float(v) if v is not None else np.nan for v in r) for r in rows], columns=col_names)
    return df


def _compute_variable_stats(
    series: pd.Series, variable: str, label: str
) -> VariableDescriptiveStats | None:
    """Compute SciPy/NumPy descriptive statistics for a single numerical series."""
    clean = series.dropna().to_numpy(dtype=float)
    clean = clean[np.isfinite(clean)]
    if len(clean) == 0:
        return None

    n = int(len(clean))
    mean_val = float(np.mean(clean))
    median_val = float(np.median(clean))
    mode_res = scipy_stats.mode(clean, keepdims=True)
    mode_val = _safe_float(mode_res.mode[0]) if len(mode_res.mode) > 0 else None

    min_val = float(np.min(clean))
    max_val = float(np.max(clean))
    range_val = max_val - min_val
    var_val = float(np.var(clean, ddof=1)) if n > 1 else 0.0
    std_val = float(np.std(clean, ddof=1)) if n > 1 else 0.0

    p10, q1, q3, p90 = [float(x) for x in np.percentile(clean, [10, 25, 75, 90])]
    iqr_val = q3 - q1
    cv_pct = _safe_float((std_val / abs(mean_val)) * 100.0, 2) if abs(mean_val) > 1e-9 else None

    if n >= 3 and std_val > 0:
        skew_val = _safe_float(scipy_stats.skew(clean, bias=False))
        kurt_val = _safe_float(scipy_stats.kurtosis(clean, bias=False))
    else:
        skew_val = 0.0
        kurt_val = 0.0

    if iqr_val > 0:
        lower_fence = q1 - 1.5 * iqr_val
        upper_fence = q3 + 1.5 * iqr_val
        outliers_count = int(np.sum((clean < lower_fence) | (clean > upper_fence)))
    else:
        outliers_count = 0

    bins_count = min(12, max(4, int(math.sqrt(n)))) if range_val > 0 else 1
    counts, edges = np.histogram(clean, bins=bins_count)
    histogram = [
        HistogramBin(
            bin_label=f"{edges[i]:.1f}–{edges[i + 1]:.1f}",
            bin_start=_safe_float(edges[i], 2),
            bin_end=_safe_float(edges[i + 1], 2),
            count=int(counts[i]),
        )
        for i in range(len(counts))
    ]

    return VariableDescriptiveStats(
        variable=variable,
        label=label,
        unit=_resolve_unit(variable),
        count=n,
        mean=_safe_float(mean_val, 2),
        median=_safe_float(median_val, 2),
        mode=mode_val,
        min=_safe_float(min_val, 2),
        max=_safe_float(max_val, 2),
        range=_safe_float(range_val, 2),
        variance=_safe_float(var_val, 2),
        std_dev=_safe_float(std_val, 2),
        q1=_safe_float(q1, 2),
        q3=_safe_float(q3, 2),
        p10=_safe_float(p10, 2),
        p90=_safe_float(p90, 2),
        iqr=_safe_float(iqr_val, 2),
        cv_pct=cv_pct,
        skewness=skew_val,
        kurtosis=kurt_val,
        outliers_count=outliers_count,
        histogram=histogram,
    )


def _load_frequency_distributions(
    db: Session,
    dataset: str,
    filters: AnalyticsFilters,
    top_n: int = 8,
) -> list[CategoryFrequencyGroup]:
    """Compute frequency counts and percentage shares for categorical/discrete fields."""
    specs_by_dataset: dict[str, list[tuple[str, str, Any, Any]]] = {
        "sales": [
            ("payment_method", "Payment Method", Sale.payment_method, None),
            ("customer_segment", "Customer Segment", Sale.customer_segment, None),
        ],
        "sale_items": [
            ("category", "Product Category", Product.category, "product"),
            ("branch_name", "Store Branch", Branch.branch_name, "branch"),
        ],
        "products": [
            ("category", "Product Category", Product.category, None),
            ("unit_of_measure", "Unit of Measure", Product.unit_of_measure, None),
            ("is_perishable", "Perishable SKU", Product.is_perishable, None),
        ],
        "wastage": [
            ("reason", "Wastage Reason", Wastage.reason, None),
            ("category", "Product Category", Product.category, "product"),
        ],
        "complaints": [
            ("issue_category", "Issue Category", Complaint.issue_category, None),
            ("severity", "Severity", Complaint.severity, None),
            ("status", "Status", Complaint.status, None),
            ("channel", "Channel", Complaint.channel, None),
        ],
        "replacements": [
            ("reason", "Replacement Reason", Replacement.reason, None),
            ("also_logged_as_wastage", "Also Logged as Wastage", Replacement.also_logged_as_wastage, None),
        ],
        "inventory": [
            ("category", "Product Category", Product.category, "product"),
            ("branch_name", "Store Branch", Branch.branch_name, "branch"),
        ],
    }

    field_specs = specs_by_dataset.get(dataset, [])
    if not field_specs:
        return []

    groups: list[CategoryFrequencyGroup] = []
    for field_key, label, col_expr, join_kind in field_specs:
        if dataset == "sales":
            conds = _sale_timestamp_conditions(filters)
            if filters.category or filters.product_id:
                conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
            base_model: Any = Sale
        elif dataset == "sale_items":
            conds = _date_and_branch_conditions(SaleItem.sale_date, SaleItem.branch_id, filters)
            conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
            base_model = SaleItem
        elif dataset == "products":
            conds = _product_filter_conditions(Product.product_id, filters)
            base_model = Product
        elif dataset == "wastage":
            conds = _date_and_branch_conditions(Wastage.wastage_date, Wastage.branch_id, filters)
            conds.extend(_product_filter_conditions(Wastage.product_id, filters))
            base_model = Wastage
        elif dataset == "complaints":
            conds = _date_and_branch_conditions(Complaint.complaint_date, Complaint.branch_id, filters)
            conds.extend(_product_filter_conditions(Complaint.product_id, filters))
            base_model = Complaint
        elif dataset == "replacements":
            conds = _date_and_branch_conditions(Replacement.replacement_date, Replacement.branch_id, filters)
            conds.extend(_product_filter_conditions(Replacement.product_id, filters))
            base_model = Replacement
        else:  # inventory
            conds = _date_and_branch_conditions(Inventory.snapshot_date, Inventory.branch_id, filters)
            conds.extend(_product_filter_conditions(Inventory.product_id, filters))
            base_model = Inventory

        stmt = select(col_expr.label("val"), func.count().label("cnt")).select_from(base_model)
        need_product_join = (
            (join_kind == "product" or bool(filters.category))
            and base_model is not Product
        )
        need_branch_join = join_kind == "branch" and base_model is not Branch
        if need_product_join:
            stmt = stmt.join(Product, base_model.product_id == Product.product_id)
        if need_branch_join:
            stmt = stmt.join(Branch, base_model.branch_id == Branch.branch_id)
        if conds:
            stmt = stmt.where(*conds)
        stmt = stmt.group_by(col_expr).order_by(func.count().desc())
        rows = db.execute(stmt).all()
        if not rows:
            continue

        total_count = sum(int(r.cnt or 0) for r in rows)
        if total_count <= 0:
            continue

        items: list[FrequencyValueItem] = []
        for r in rows[:top_n]:
            raw_val = r.val
            if isinstance(raw_val, bool):
                val_str = "Yes" if raw_val else "No"
            elif raw_val is None or str(raw_val).strip() == "":
                val_str = "Unspecified"
            else:
                val_str = str(raw_val)
            cnt = int(r.cnt or 0)
            items.append(
                FrequencyValueItem(
                    value=val_str,
                    count=cnt,
                    share_pct=round((cnt / total_count) * 100.0, 2),
                    unit="records",
                )
            )
        groups.append(
            CategoryFrequencyGroup(
                field=field_key,
                label=label,
                unit="records",
                total_count=total_count,
                items=items,
            )
        )

    return groups


def get_descriptive_statistics(
    db: Session,
    dataset: str,
    filters: AnalyticsFilters,
) -> DescriptiveStatsResponse:
    """Compute descriptive statistics and categorical frequencies for the chosen dataset."""
    df = _load_numeric_dataframe(db, dataset, filters)
    variables: list[VariableDescriptiveStats] = []
    for col_name, label in DATASET_NUMERIC_COLUMNS[dataset]:
        if col_name in df.columns:
            stat = _compute_variable_stats(df[col_name], col_name, label)
            if stat is not None:
                variables.append(stat)

    frequencies = _load_frequency_distributions(db, dataset, filters)

    return DescriptiveStatsResponse(
        dataset=dataset,
        filters=filters,
        row_count=int(len(df)),
        variables=variables,
        frequency_distributions=frequencies,
    )


def _load_branch_metrics_dataframe(
    db: Session, filters: AnalyticsFilters
) -> pd.DataFrame:
    """Aggregate branch-level metrics for cross-metric correlation analysis."""
    sale_conds = _sale_timestamp_conditions(filters)
    s_stmt = select(
        Sale.branch_id.label("branch_id"),
        func.coalesce(func.sum(Sale.net_amount), 0).label("net_revenue"),
        func.coalesce(func.sum(Sale.discount_amount), 0).label("discount_amount"),
        func.count(Sale.sale_id).label("transactions"),
    )
    if sale_conds:
        s_stmt = s_stmt.where(*sale_conds)
    s_cte = s_stmt.group_by(Sale.branch_id).cte("stat_sales_br")

    w_conds = _date_and_branch_conditions(
        Wastage.wastage_date, Wastage.branch_id, filters
    )
    w_stmt = select(
        Wastage.branch_id.label("branch_id"),
        func.coalesce(func.sum(Wastage.wastage_value), 0).label("wastage_value"),
    )
    if w_conds:
        w_stmt = w_stmt.where(*w_conds)
    w_cte = w_stmt.group_by(Wastage.branch_id).cte("stat_wst_br")

    c_conds = _date_and_branch_conditions(
        Complaint.complaint_date, Complaint.branch_id, filters
    )
    c_stmt = select(
        Complaint.branch_id.label("branch_id"),
        func.count(Complaint.complaint_id).label("complaints"),
    )
    if c_conds:
        c_stmt = c_stmt.where(*c_conds)
    c_cte = c_stmt.group_by(Complaint.branch_id).cte("stat_cmp_br")

    stmt = (
        select(
            Branch.branch_id,
            Branch.branch_name,
            Branch.floor_area_sqft,
            func.coalesce(s_cte.c.net_revenue, 0).label("net_revenue"),
            func.coalesce(s_cte.c.discount_amount, 0).label("discount_amount"),
            func.coalesce(s_cte.c.transactions, 0).label("transactions"),
            func.coalesce(w_cte.c.wastage_value, 0).label("wastage_value"),
            func.coalesce(c_cte.c.complaints, 0).label("complaints"),
        )
        .select_from(
            Branch.__table__.outerjoin(s_cte, Branch.branch_id == s_cte.c.branch_id)
            .outerjoin(w_cte, Branch.branch_id == w_cte.c.branch_id)
            .outerjoin(c_cte, Branch.branch_id == c_cte.c.branch_id)
        )
        .order_by(Branch.branch_id.asc())
    )
    if filters.branch_id:
        stmt = stmt.where(Branch.branch_id == filters.branch_id)
    elif filters.allowed_branch_ids is not None:
        stmt = stmt.where(Branch.branch_id.in_(filters.allowed_branch_ids))

    rows = db.execute(stmt).all()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "label": f"{r.branch_name}",
                "floor_area_sqft": float(r.floor_area_sqft or 0),
                "net_revenue": float(r.net_revenue or 0),
                "discount_amount": float(r.discount_amount or 0),
                "transactions": float(r.transactions or 0),
                "wastage_value": float(r.wastage_value or 0),
                "complaints": float(r.complaints or 0),
            }
            for r in rows
        ]
    )


def get_correlations(
    db: Session,
    dataset: str,
    filters: AnalyticsFilters,
    x_var: str | None = None,
    y_var: str | None = None,
    method: Literal["pearson", "spearman", "covariance"] = "pearson",
) -> CorrelationsResponse:
    """Compute Pearson r, Spearman rho, p-values, covariance, notable pairs, and scatter pairs."""
    if dataset == "branch_metrics":
        df = _load_branch_metrics_dataframe(db, filters)
        var_specs = [
            ("net_revenue", "Net Revenue (₹)"),
            ("discount_amount", "Discounts (₹)"),
            ("transactions", "Transactions"),
            ("wastage_value", "Wastage Value (₹)"),
            ("complaints", "Complaints"),
            ("floor_area_sqft", "Floor Area (sq ft)"),
        ]
        labels_col = df["label"].tolist() if "label" in df.columns else []
    else:
        df = _load_numeric_dataframe(db, dataset, filters)
        var_specs = DATASET_NUMERIC_COLUMNS[dataset]
        labels_col = []

    available_specs = [
        (k, lbl)
        for k, lbl in var_specs
        if k in df.columns and df[k].dropna().shape[0] >= 2
    ]

    if len(available_specs) < 2:
        return CorrelationsResponse(
            dataset=dataset,
            method=method,
            metric_unit="cov" if method == "covariance" else "dimensionless",
            filters=filters,
            variables=[
                CorrelationVariableMeta(
                    key=k, label=lbl, unit=_resolve_unit(k)
                )
                for k, lbl in available_specs
            ],
            matrix=[],
            notable_pairs=[],
            scatter_x=available_specs[0][0] if available_specs else "",
            scatter_y=available_specs[0][0] if available_specs else "",
            scatter_points=[],
        )

    label_by_key = dict(available_specs)
    matrix: list[CorrelationCell] = []
    notable_candidates: list[NotableCorrelationPair] = []

    for i, (kx, _) in enumerate(available_specs):
        for j, (ky, _) in enumerate(available_specs):
            pair = df[[kx, ky]].dropna()
            n_pair = int(len(pair))
            if n_pair < 3:
                pr, pp, sr, sp, cov_rounded = (
                    (1.0 if kx == ky else 0.0),
                    (0.0 if kx == ky else 1.0),
                    (1.0 if kx == ky else 0.0),
                    (0.0 if kx == ky else 1.0),
                    0.0,
                )
            else:
                ax = pair[kx].to_numpy(dtype=float)
                ay = pair[ky].to_numpy(dtype=float)
                cov_rounded = _safe_float(float(np.cov(ax, ay, ddof=1)[0, 1]), 2)

                if np.std(ax) == 0 or np.std(ay) == 0:
                    pr, pp = (1.0 if kx == ky else 0.0), (0.0 if kx == ky else 1.0)
                    sr, sp = (1.0 if kx == ky else 0.0), (0.0 if kx == ky else 1.0)
                else:
                    pr_res = scipy_stats.pearsonr(ax, ay)
                    sr_res = scipy_stats.spearmanr(ax, ay)
                    pr, pp = _safe_float(pr_res.statistic, 4), _safe_float(pr_res.pvalue, 6)
                    sr, sp = _safe_float(sr_res.statistic, 4), _safe_float(sr_res.pvalue, 6)

            if method == "spearman":
                active_val, active_p = sr, sp
            elif method == "covariance":
                active_val, active_p = cov_rounded, None
            else:
                active_val, active_p = pr, pp

            matrix.append(
                CorrelationCell(
                    var_x=kx,
                    var_y=ky,
                    value=active_val,
                    p_value=active_p,
                    pearson_r=pr,
                    pearson_p_value=pp,
                    spearman_rho=sr,
                    spearman_p_value=sp,
                    covariance=cov_rounded,
                    sample_size=n_pair,
                )
            )

            if i < j and n_pair >= 3:
                direction: Literal["positive", "negative", "neutral"] = (
                    "positive" if active_val > 0 else ("negative" if active_val < 0 else "neutral")
                )
                abs_corr = abs(pr) if method == "covariance" else abs(active_val)
                strength: Literal["strong", "moderate", "weak"] = (
                    "strong" if abs_corr >= 0.65 else ("moderate" if abs_corr >= 0.35 else "weak")
                )
                ux = _resolve_unit(kx) or "unit"
                uy = _resolve_unit(ky) or "unit"
                pair_metric_unit = (
                    f"{ux} × {uy}" if method == "covariance" else "dimensionless"
                )
                notable_candidates.append(
                    NotableCorrelationPair(
                        var_x=kx,
                        var_y=ky,
                        label_x=label_by_key[kx],
                        label_y=label_by_key[ky],
                        unit_x=_resolve_unit(kx),
                        unit_y=_resolve_unit(ky),
                        metric_unit=pair_metric_unit,
                        value=active_val,
                        p_value=active_p,
                        sample_size=n_pair,
                        direction=direction,
                        strength=strength,
                    )
                )

    notable_pairs = sorted(
        notable_candidates, key=lambda item: abs(item.value), reverse=True
    )[:6]

    valid_keys = [k for k, _ in available_specs]
    if x_var in valid_keys and y_var in valid_keys:
        resolved_x, resolved_y = x_var, y_var
    elif notable_pairs:
        resolved_x = x_var if x_var in valid_keys else notable_pairs[0].var_x
        resolved_y = y_var if y_var in valid_keys else notable_pairs[0].var_y
    else:
        resolved_x = x_var if x_var in valid_keys else valid_keys[0]
        resolved_y = y_var if y_var in valid_keys else valid_keys[1]

    scatter_df = df[[resolved_x, resolved_y]].dropna()
    if len(scatter_df) > 300:
        scatter_df = scatter_df.sample(n=300, random_state=42)

    scatter_points: list[ScatterPoint] = []
    for idx, row in scatter_df.iterrows():
        lbl = labels_col[idx] if labels_col and isinstance(idx, int) and idx < len(labels_col) else None
        scatter_points.append(
            ScatterPoint(
                x=_safe_float(row[resolved_x], 3),
                y=_safe_float(row[resolved_y], 3),
                label=lbl,
            )
        )

    return CorrelationsResponse(
        dataset=dataset,
        method=method,
        metric_unit="cov (unit_x × unit_y)" if method == "covariance" else "dimensionless",
        filters=filters,
        variables=[
            CorrelationVariableMeta(key=k, label=lbl, unit=_resolve_unit(k))
            for k, lbl in available_specs
        ],
        matrix=matrix,
        notable_pairs=notable_pairs,
        scatter_x=resolved_x,
        scatter_y=resolved_y,
        scatter_points=scatter_points,
    )


def get_hypothesis_presets() -> list[HypothesisPresetItem]:
    """Return curated retail hypothesis test presets."""
    return [
        HypothesisPresetItem(
            id="anova_city_revenue",
            research_question="Does average sales transaction net revenue differ significantly across cities (Mumbai, Pune, Delhi, Bengaluru)?",
            recommended_test="anova",
            description="One-way ANOVA comparing POS net_amount across cities.",
        ),
        HypothesisPresetItem(
            id="ind_t_perishable_wastage",
            research_question="Is mean wastage value higher for perishable products compared to non-perishable products?",
            recommended_test="independent_t",
            description="Welch independent two-sample t-test on wastage_value by perishability.",
        ),
        HypothesisPresetItem(
            id="paired_t_stock_change",
            research_question="Is there a significant paired difference between opening stock and closing stock across inventory snapshots?",
            recommended_test="paired_t",
            description="Paired t-test comparing opening_stock vs closing_stock per inventory snapshot.",
        ),
        HypothesisPresetItem(
            id="chi_city_payment",
            research_question="Is payment method choice (UPI, Card, Cash, Wallet) associated with store city?",
            recommended_test="chi_square",
            description="Chi-square test of independence between branch city and payment_method.",
        ),
        HypothesisPresetItem(
            id="corr_discount_net",
            research_question="Is there a significant correlation between basket discount amount and net transaction amount?",
            recommended_test="pearson",
            description="Pearson correlation test between discount_amount and net_amount.",
        ),
    ]


def _infer_test_type(question: str, requested: str) -> str:
    """Resolve requested or natural-language inferred statistical test family."""
    if requested != "auto":
        return requested
    q = question.lower()
    if any(w in q for w in ("paired", "before", "after", "opening", "closing", "matched")):
        return "paired_t"
    if any(w in q for w in ("chi", "association", "independent of", "payment", "severity", "categorical")):
        return "chi_square"
    if any(w in q for w in ("spearman", "rank correlation", "monotonic")):
        return "spearman"
    if any(w in q for w in ("correlat", "relationship", "linear", "discount")):
        return "pearson"
    if any(w in q for w in ("anova", "across cities", "across branches", "across categories", "formats", "multiple groups", "differ across")):
        return "anova"
    return "independent_t"


def _build_decision_fields(
    p_value: float, alpha: float
) -> tuple[Literal["reject_h0", "fail_to_reject_h0"], str]:
    if p_value < alpha:
        return "reject_h0", f"Reject H₀ (p = {p_value:.4g} < α = {alpha})"
    return "fail_to_reject_h0", f"Fail to reject H₀ (p = {p_value:.4g} ≥ α = {alpha})"


def run_hypothesis_test(
    db: Session,
    req: HypothesisTestRequest,
    filters: AnalyticsFilters,
) -> HypothesisTestResponse:
    """Execute a real SciPy hypothesis test on live MySQL records."""
    chosen = _infer_test_type(req.research_question, req.test_type)
    alpha = req.alpha
    q_lower = req.research_question.lower()

    if chosen == "independent_t":
        # Choose scenario: wastage by perishability, or sales by store format/weekend/city
        if "wastage" in q_lower or req.dataset == "wastage":
            conds = _date_and_branch_conditions(
                Wastage.wastage_date, Wastage.branch_id, filters
            )
            conds.extend(_product_filter_conditions(Wastage.product_id, filters))
            stmt = select(Product.is_perishable, Wastage.wastage_value).join(
                Product, Wastage.product_id == Product.product_id
            )
            if conds:
                stmt = stmt.where(*conds)
            rows = db.execute(stmt).all()
            g_a = np.array([float(r[1]) for r in rows if r[0] is True], dtype=float)
            g_b = np.array([float(r[1]) for r in rows if r[0] is False], dtype=float)
            label_a, label_b = "Perishable SKUs", "Non-Perishable SKUs"
            metric_label = "wastage value (₹)"
        else:
            # Compare Hypermarket vs Supermarket (or Weekend vs Weekday) on Sale.net_amount
            conds = _sale_timestamp_conditions(filters)
            if filters.category or filters.product_id:
                conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
            stmt = select(Branch.store_format, Sale.net_amount).join(
                Branch, Sale.branch_id == Branch.branch_id
            )
            if conds:
                stmt = stmt.where(*conds)
            rows = db.execute(stmt).all()
            fmt_a = req.group_a or "Hypermarket"
            fmt_b = req.group_b or "Supermarket"
            g_a = np.array([float(r[1]) for r in rows if r[0] == fmt_a], dtype=float)
            g_b = np.array([float(r[1]) for r in rows if r[0] == fmt_b], dtype=float)
            label_a, label_b = fmt_a, fmt_b
            metric_label = "transaction net amount (₹)"

        if len(g_a) < 2 or len(g_b) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Insufficient sample size for independent t-test "
                    f"({label_a}: n={len(g_a)}, {label_b}: n={len(g_b)}; need >= 2 each)."
                ),
            )

        res = scipy_stats.ttest_ind(g_a, g_b, equal_var=False)
        t_stat = _safe_float(res.statistic, 4)
        p_val = _safe_float(res.pvalue, 6)

        va = float(np.var(g_a, ddof=1)) / len(g_a)
        vb = float(np.var(g_b, ddof=1)) / len(g_b)
        se_diff = math.sqrt(va + vb) if (va + vb) > 0 else 0.0
        if se_diff > 0:
            denom = (va**2 / (len(g_a) - 1)) + (vb**2 / (len(g_b) - 1))
            df_val = ((va + vb) ** 2) / denom if denom > 0 else float(len(g_a) + len(g_b) - 2)
            t_crit = float(scipy_stats.t.ppf(1 - alpha / 2.0, df_val))
            diff_mean = float(np.mean(g_a) - np.mean(g_b))
            ci = [
                round(diff_mean - t_crit * se_diff, 2),
                round(diff_mean + t_crit * se_diff, 2),
            ]
            df_str = f"{df_val:.1f}"
        else:
            ci = [0.0, 0.0]
            df_str = f"{len(g_a) + len(g_b) - 2}"

        decision, decision_label = _build_decision_fields(p_val, alpha)
        stat_interp = (
            f"At α = {alpha}, Welch's t = {t_stat:.4f} (df = {df_str}, p = {p_val:.4g}). "
            + (
                f"There is statistically significant evidence of a difference in mean {metric_label} between {label_a} and {label_b}."
                if decision == "reject_h0"
                else f"There is insufficient statistical evidence to conclude a difference in mean {metric_label} between {label_a} and {label_b}; this does not prove the groups are identical."
            )
        )
        biz_imp = (
            f"{label_a} averages ₹{np.mean(g_a):,.2f} vs. ₹{np.mean(g_b):,.2f} for {label_b}. "
            + (
                "Prioritize targeted assortment, cold-chain, or promotional adjustments for the higher-impact segment."
                if decision == "reject_h0"
                else "Observed differences may reflect random sampling noise; avoid costly structural changes solely on this split."
            )
        )
        summaries = [
            HypothesisGroupSummary(
                group=label_a,
                n=int(len(g_a)),
                mean=_safe_float(np.mean(g_a), 2),
                std_dev=_safe_float(np.std(g_a, ddof=1), 2),
                median=_safe_float(np.median(g_a), 2),
            ),
            HypothesisGroupSummary(
                group=label_b,
                n=int(len(g_b)),
                mean=_safe_float(np.mean(g_b), 2),
                std_dev=_safe_float(np.std(g_b, ddof=1), 2),
                median=_safe_float(np.median(g_b), 2),
            ),
        ]
        return HypothesisTestResponse(
            research_question=req.research_question,
            null_hypothesis=f"H₀: μ({label_a}) = μ({label_b}) for {metric_label}",
            alternative_hypothesis=f"H₁: μ({label_a}) ≠ μ({label_b}) for {metric_label}",
            alpha=alpha,
            test_type="independent_t",
            test_name="Welch's Independent Two-Sample t-Test",
            selection_reason="Compares continuous means across two independent retail groups without assuming equal variances.",
            assumptions=[
                f"Two independent groups ({label_a}: n={len(g_a)}, {label_b}: n={len(g_b)})",
                "Continuous metric measured per independent observation",
                "Welch correction applied so equal population variances are not assumed",
            ],
            sample_size=int(len(g_a) + len(g_b)),
            statistic_name="t-statistic",
            test_statistic=t_stat,
            p_value=p_val,
            degrees_of_freedom=df_str,
            confidence_interval=ci,
            decision=decision,
            decision_label=decision_label,
            statistical_interpretation=stat_interp,
            business_implications=biz_imp,
            group_summaries=summaries,
            chart_type="bar",
            chart_data=[
                {"group": s.group, "mean": s.mean, "n": s.n} for s in summaries
            ],
            metric_unit="₹",
            x_unit="",
            y_unit="₹",
            x_label="Comparison Group",
            y_label=f"Mean {metric_label}",
        )

    if chosen == "paired_t":
        # Paired opening_stock vs closing_stock across inventory snapshots
        inv_conds = _date_and_branch_conditions(
            Inventory.snapshot_date, Inventory.branch_id, filters
        )
        inv_conds.extend(_product_filter_conditions(Inventory.product_id, filters))
        stmt = select(Inventory.opening_stock, Inventory.closing_stock)
        if filters.category:
            stmt = stmt.join(Product, Inventory.product_id == Product.product_id)
        if inv_conds:
            stmt = stmt.where(*inv_conds)
        rows = db.execute(stmt).all()
        if len(rows) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Insufficient paired inventory snapshots (n={len(rows)}; need >= 2).",
            )
        before = np.array([float(r[0]) for r in rows], dtype=float)
        after = np.array([float(r[1]) for r in rows], dtype=float)
        diffs = after - before

        if np.std(diffs, ddof=1) == 0:
            t_stat, p_val = 0.0, 1.0
            ci = [0.0, 0.0]
        else:
            res = scipy_stats.ttest_rel(after, before)
            t_stat = _safe_float(res.statistic, 4)
            p_val = _safe_float(res.pvalue, 6)
            se = float(np.std(diffs, ddof=1)) / math.sqrt(len(diffs))
            t_crit = float(scipy_stats.t.ppf(1 - alpha / 2.0, len(diffs) - 1))
            mean_d = float(np.mean(diffs))
            ci = [round(mean_d - t_crit * se, 2), round(mean_d + t_crit * se, 2)]

        df_str = str(len(diffs) - 1)
        decision, decision_label = _build_decision_fields(p_val, alpha)
        summaries = [
            HypothesisGroupSummary(
                group="Opening Stock",
                n=len(before),
                mean=_safe_float(np.mean(before), 2),
                std_dev=_safe_float(np.std(before, ddof=1), 2),
                median=_safe_float(np.median(before), 2),
            ),
            HypothesisGroupSummary(
                group="Closing Stock",
                n=len(after),
                mean=_safe_float(np.mean(after), 2),
                std_dev=_safe_float(np.std(after, ddof=1), 2),
                median=_safe_float(np.median(after), 2),
            ),
        ]
        return HypothesisTestResponse(
            research_question=req.research_question,
            null_hypothesis="H₀: μ(Closing Stock − Opening Stock) = 0 across inventory periods",
            alternative_hypothesis="H₁: μ(Closing Stock − Opening Stock) ≠ 0 across inventory periods",
            alpha=alpha,
            test_type="paired_t",
            test_name="Paired-Samples t-Test",
            selection_reason="Evaluates matched opening and closing stock levels within the exact same branch-SKU snapshot pairs.",
            assumptions=[
                f"Matched pairs from inventory snapshots (n = {len(diffs)} pairs)",
                "Paired differences follow an approximately normal distribution (CLT applies for large n)",
            ],
            sample_size=len(diffs),
            statistic_name="t-statistic",
            test_statistic=t_stat,
            p_value=p_val,
            degrees_of_freedom=df_str,
            confidence_interval=ci,
            decision=decision,
            decision_label=decision_label,
            statistical_interpretation=(
                f"Mean paired shift = {np.mean(diffs):.2f} units (t = {t_stat:.4f}, df = {df_str}, p = {p_val:.4g}). "
                + (
                    "Reject H₀: closing stock shifts systematically relative to opening stock."
                    if decision == "reject_h0"
                    else "Fail to reject H₀: average net stock drift is not statistically distinguishable from zero."
                )
            ),
            business_implications=(
                "A significant positive or negative paired shift highlights systematic over-replenishment or stock depletion across store cycles; tune reorder quantities accordingly."
                if decision == "reject_h0"
                else "Replenishment receipts closely balance sales and wastage across snapshots on average."
            ),
            group_summaries=summaries,
            chart_type="bar",
            chart_data=[
                {"group": s.group, "mean": s.mean, "n": s.n} for s in summaries
            ],
            metric_unit="units",
            x_unit="",
            y_unit="units",
            x_label="Stock Snapshot Stage",
            y_label="Mean stock level (units)",
        )

    if chosen == "chi_square":
        # Contingency test: city vs payment_method (or category vs wastage reason)
        if "wastage" in q_lower or "reason" in q_lower:
            conds = _date_and_branch_conditions(
                Wastage.wastage_date, Wastage.branch_id, filters
            )
            conds.extend(_product_filter_conditions(Wastage.product_id, filters))
            stmt = (
                select(Product.category, Wastage.reason, func.count(Wastage.wastage_id))
                .join(Product, Wastage.product_id == Product.product_id)
            )
            if conds:
                stmt = stmt.where(*conds)
            rows = db.execute(stmt.group_by(Product.category, Wastage.reason)).all()
            row_dim, col_dim = "Category", "Wastage Reason"
        else:
            conds = _sale_timestamp_conditions(filters)
            if filters.category or filters.product_id:
                conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
            stmt = (
                select(Branch.city, Sale.payment_method, func.count(Sale.sale_id))
                .join(Branch, Sale.branch_id == Branch.branch_id)
            )
            if conds:
                stmt = stmt.where(*conds)
            rows = db.execute(stmt.group_by(Branch.city, Sale.payment_method)).all()
            row_dim, col_dim = "City", "Payment Method"

        if not rows:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="No categorical records available for Chi-square test.",
            )
        ct_df = pd.DataFrame(rows, columns=["row_var", "col_var", "cnt"]).pivot_table(
            index="row_var", columns="col_var", values="cnt", fill_value=0, aggfunc="sum"
        )
        if ct_df.shape[0] < 2 or ct_df.shape[1] < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Chi-square requires at least 2 categories in both dimensions (got {ct_df.shape[0]}x{ct_df.shape[1]}).",
            )
        chi2, p_val_raw, dof, _ = scipy_stats.chi2_contingency(ct_df.to_numpy())
        chi2_val = _safe_float(chi2, 4)
        p_val = _safe_float(p_val_raw, 6)
        n_total = int(ct_df.to_numpy().sum())
        decision, decision_label = _build_decision_fields(p_val, alpha)

        chart_rows = []
        summaries = []
        for idx_name, row_series in ct_df.iterrows():
            row_dict: dict[str, Any] = {"group": str(idx_name)}
            for col_name, count_val in row_series.items():
                row_dict[str(col_name)] = int(count_val)
            chart_rows.append(row_dict)
            summaries.append(
                HypothesisGroupSummary(
                    group=str(idx_name),
                    n=int(row_series.sum()),
                    extra={str(k): int(v) for k, v in row_series.items()},
                )
            )

        return HypothesisTestResponse(
            research_question=req.research_question,
            null_hypothesis=f"H₀: {row_dim} and {col_dim} are statistically independent",
            alternative_hypothesis=f"H₁: {row_dim} and {col_dim} are associated (not independent)",
            alpha=alpha,
            test_type="chi_square",
            test_name="Pearson Chi-Square Test of Independence",
            selection_reason=f"Tests association between two categorical variables ({row_dim} × {col_dim}).",
            assumptions=[
                f"Contingency table dimensions: {ct_df.shape[0]} × {ct_df.shape[1]} (n = {n_total})",
                "Observations are independent counts across mutually exclusive cells",
            ],
            sample_size=n_total,
            statistic_name="χ² statistic",
            test_statistic=chi2_val,
            p_value=p_val,
            degrees_of_freedom=str(int(dof)),
            confidence_interval=None,
            decision=decision,
            decision_label=decision_label,
            statistical_interpretation=(
                f"χ² = {chi2_val:.4f} (df = {int(dof)}, p = {p_val:.4g}). "
                + (
                    f"Reject H₀: {col_dim} distribution varies significantly with {row_dim}."
                    if decision == "reject_h0"
                    else f"Fail to reject H₀: observed differences in {col_dim} across {row_dim} do not reach statistical significance."
                )
            ),
            business_implications=(
                f"Tailor checkout/store operations or shrinkage controls per {row_dim} where {col_dim} mixes diverge meaningfully."
                if decision == "reject_h0"
                else f"A standardized {col_dim} policy across {row_dim} is consistent with observed data."
            ),
            group_summaries=summaries,
            chart_type="grouped_bar",
            chart_data=chart_rows,
            metric_unit="records",
            x_unit="",
            y_unit="records",
            x_label=row_dim,
            y_label="Count (records)",
        )

    if chosen in ("pearson", "spearman"):
        # Correlation test on sales (discount_amount vs net_amount) or branch_metrics
        if "wastage" in q_lower and "complaint" in q_lower:
            df = _load_branch_metrics_dataframe(db, filters)
            x_col, y_col = "wastage_value", "complaints"
            x_lbl, y_lbl = "Wastage Value (₹)", "Complaints (records)"
            x_unit, y_unit = "₹", "records"
        else:
            conds = _sale_timestamp_conditions(filters)
            if filters.category or filters.product_id:
                conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
            stmt = select(Sale.discount_amount, Sale.net_amount)
            if conds:
                stmt = stmt.where(*conds)
            rows = db.execute(stmt).all()
            df = pd.DataFrame(
                [(float(r[0]), float(r[1])) for r in rows],
                columns=["discount_amount", "net_amount"],
            )
            x_col, y_col = "discount_amount", "net_amount"
            x_lbl, y_lbl = "Discount Amount (₹)", "Net Amount (₹)"
            x_unit, y_unit = "₹", "₹"

        pair = df[[x_col, y_col]].dropna() if not df.empty else pd.DataFrame()
        if len(pair) < 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Insufficient paired observations (n={len(pair)}; need >= 3).",
            )
        ax = pair[x_col].to_numpy(dtype=float)
        ay = pair[y_col].to_numpy(dtype=float)
        if np.std(ax) == 0 or np.std(ay) == 0:
            r_val, p_val = 0.0, 1.0
        elif chosen == "spearman":
            res = scipy_stats.spearmanr(ax, ay)
            r_val, p_val = _safe_float(res.statistic, 4), _safe_float(res.pvalue, 6)
        else:
            res = scipy_stats.pearsonr(ax, ay)
            r_val, p_val = _safe_float(res.statistic, 4), _safe_float(res.pvalue, 6)

        decision, decision_label = _build_decision_fields(p_val, alpha)
        sample_scatter = pair.sample(n=min(250, len(pair)), random_state=42)
        return HypothesisTestResponse(
            research_question=req.research_question,
            null_hypothesis=f"H₀: ρ({x_lbl}, {y_lbl}) = 0 (no {'monotonic' if chosen == 'spearman' else 'linear'} correlation)",
            alternative_hypothesis=f"H₁: ρ({x_lbl}, {y_lbl}) ≠ 0",
            alpha=alpha,
            test_type=chosen,
            test_name="Spearman Rank Correlation Test"
            if chosen == "spearman"
            else "Pearson Linear Correlation Test",
            selection_reason=f"Measures strength and significance of relationship between {x_lbl} and {y_lbl}.",
            assumptions=[
                f"Paired numerical observations (n = {len(pair)})",
                "Pearson tests linear association; Spearman evaluates monotonic rank order",
            ],
            sample_size=int(len(pair)),
            statistic_name="ρ (Spearman)" if chosen == "spearman" else "r (Pearson)",
            test_statistic=r_val,
            p_value=p_val,
            degrees_of_freedom=str(len(pair) - 2),
            confidence_interval=None,
            decision=decision,
            decision_label=decision_label,
            statistical_interpretation=(
                f"Correlation coefficient = {r_val:.4f} (p = {p_val:.4g}, n = {len(pair)}). "
                + (
                    f"Reject H₀: {x_lbl} and {y_lbl} exhibit a statistically significant {'positive' if r_val > 0 else 'negative'} association."
                    if decision == "reject_h0"
                    else f"Fail to reject H₀: observed correlation between {x_lbl} and {y_lbl} is not statistically significant at α = {alpha}."
                )
            ),
            business_implications=(
                "Note that correlation does not prove causation; validate with controlled store experiments before scaling pricing or operational policy changes."
            ),
            group_summaries=[
                HypothesisGroupSummary(
                    group=x_lbl,
                    n=int(len(ax)),
                    mean=_safe_float(np.mean(ax), 2),
                    std_dev=_safe_float(np.std(ax, ddof=1), 2),
                    median=_safe_float(np.median(ax), 2),
                    extra={"unit": x_unit},
                ),
                HypothesisGroupSummary(
                    group=y_lbl,
                    n=int(len(ay)),
                    mean=_safe_float(np.mean(ay), 2),
                    std_dev=_safe_float(np.std(ay, ddof=1), 2),
                    median=_safe_float(np.median(ay), 2),
                    extra={"unit": y_unit},
                ),
            ],
            chart_type="scatter",
            chart_data=[
                {"x": _safe_float(r[x_col], 2), "y": _safe_float(r[y_col], 2)}
                for _, r in sample_scatter.iterrows()
            ],
            metric_unit=y_unit,
            x_unit=x_unit,
            y_unit=y_unit,
            x_label=x_lbl,
            y_label=y_lbl,
        )

    # Default / One-way ANOVA across cities (or categories/formats)
    if "category" in q_lower or "categories" in q_lower:
        conds = _date_and_branch_conditions(
            SaleItem.sale_date, SaleItem.branch_id, filters
        )
        conds.extend(_product_filter_conditions(SaleItem.product_id, filters))
        stmt = select(Product.category, SaleItem.net_revenue).join(
            Product, SaleItem.product_id == Product.product_id
        )
        if conds:
            stmt = stmt.where(*conds)
        rows = db.execute(stmt).all()
        group_dim = "Category"
        metric_name = "line-item net revenue (₹)"
    else:
        conds = _sale_timestamp_conditions(filters)
        if filters.category or filters.product_id:
            conds.append(Sale.sale_id.in_(_sale_ids_matching_product_filters(filters)))
        stmt = select(Branch.city, Sale.net_amount).join(
            Branch, Sale.branch_id == Branch.branch_id
        )
        if conds:
            stmt = stmt.where(*conds)
        rows = db.execute(stmt).all()
        group_dim = "City"
        metric_name = "transaction net amount (₹)"

    grouped: dict[str, list[float]] = {}
    for g_label, val in rows:
        if g_label is not None and val is not None:
            grouped.setdefault(str(g_label), []).append(float(val))

    valid_groups = {k: np.array(v, dtype=float) for k, v in grouped.items() if len(v) >= 2}
    if len(valid_groups) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"One-way ANOVA requires at least 2 {group_dim} groups with >= 2 records each.",
        )

    f_res = scipy_stats.f_oneway(*valid_groups.values())
    f_stat = _safe_float(f_res.statistic, 4)
    p_val = _safe_float(f_res.pvalue, 6)
    total_n = sum(len(arr) for arr in valid_groups.values())
    k_groups = len(valid_groups)
    df_str = f"({k_groups - 1}, {total_n - k_groups})"
    decision, decision_label = _build_decision_fields(p_val, alpha)

    summaries = [
        HypothesisGroupSummary(
            group=name,
            n=int(len(arr)),
            mean=_safe_float(np.mean(arr), 2),
            std_dev=_safe_float(np.std(arr, ddof=1), 2),
            median=_safe_float(np.median(arr), 2),
        )
        for name, arr in sorted(
            valid_groups.items(), key=lambda kv: float(np.mean(kv[1])), reverse=True
        )
    ]

    return HypothesisTestResponse(
        research_question=req.research_question,
        null_hypothesis=f"H₀: All {group_dim} population means of {metric_name} are equal",
        alternative_hypothesis=f"H₁: At least one {group_dim} has a different mean {metric_name}",
        alpha=alpha,
        test_type="anova",
        test_name="One-Way ANOVA (F-Test)",
        selection_reason=f"Compares mean {metric_name} across {k_groups} independent {group_dim} groups simultaneously.",
        assumptions=[
            f"{k_groups} independent {group_dim} groups (total n = {total_n})",
            "Observations are independent across groups; F-test is robust for moderate sample sizes",
        ],
        sample_size=total_n,
        statistic_name="F-statistic",
        test_statistic=f_stat,
        p_value=p_val,
        degrees_of_freedom=df_str,
        confidence_interval=None,
        decision=decision,
        decision_label=decision_label,
        statistical_interpretation=(
            f"F{df_str} = {f_stat:.4f}, p = {p_val:.4g}. "
            + (
                f"Reject H₀: mean {metric_name} differs significantly across at least two {group_dim} groups."
                if decision == "reject_h0"
                else f"Fail to reject H₀: observed differences across {group_dim} groups are consistent with sampling variation at α = {alpha}."
            )
        ),
        business_implications=(
            f"Benchmark top-performing {group_dim} stores ({summaries[0].group}: mean ₹{summaries[0].mean:,.2f}) against lagging locations ({summaries[-1].group}: mean ₹{summaries[-1].mean:,.2f}) to replicate basket-building levers."
            if decision == "reject_h0"
            else f"{group_dim} performance appears relatively uniform on average ticket size; focus optimization on wastage and assortment mix."
        ),
        group_summaries=summaries,
        chart_type="bar",
        chart_data=[{"group": s.group, "mean": s.mean, "n": s.n} for s in summaries],
        metric_unit="₹",
        x_unit="",
        y_unit="₹",
        x_label=group_dim,
        y_label=f"Mean {metric_name}",
    )
