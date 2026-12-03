"""Safe allowlisted Gemini AI Data Analyst service (no arbitrary LLM SQL)."""

from __future__ import annotations

import json
import logging
import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.config import settings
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
from app.schemas.ai import (
    AiAskRequest,
    AiAskResponse,
    AiChartConfig,
    AiSuggestionsResponse,
    AiTrustMetadata,
    PlanFilters,
    StructuredQueryPlan,
)
from app.services.analytics_service import _is_sqlite, _period_expr

logger = logging.getLogger(__name__)

DEFAULT_SUGGESTIONS: list[str] = [
    "Which five products generated the highest revenue?",
    "Which branch has the highest wastage?",
    "Compare revenue across branches.",
    "Show the monthly revenue trend.",
    "Which category has the highest complaint count?",
]

# Compatible metrics per base_table to guarantee valid SQLAlchemy execution
TABLE_ALLOWED_METRICS: dict[str, set[str]] = {
    "sales": {"net_revenue", "sales_transactions", "average_transaction_value"},
    "sale_items": {
        "net_revenue",
        "cogs",
        "gross_profit",
        "gross_margin_pct",
        "units_sold",
        "sales_transactions",
    },
    "wastage": {"wastage_value", "quantity_wasted"},
    "complaints": {"total_complaints", "avg_resolution_hours"},
    "replacements": {"replacement_value", "operational_loss"},
    "inventory": {"closing_stock", "stock_value"},
    "branches": {"net_revenue", "sales_transactions"},
    "products": {"net_revenue", "cogs", "gross_profit", "units_sold"},
}


def is_gemini_configured() -> bool:
    """Return True only when a non-placeholder Gemini API key is configured."""
    key = (settings.GEMINI_API_KEY or "").strip()
    return bool(key) and key != "your_gemini_api_key_here"


def get_ai_suggestions() -> AiSuggestionsResponse:
    """Return suggested natural-language prompts and backend key status (never exposing key)."""
    return AiSuggestionsResponse(
        gemini_configured=is_gemini_configured(),
        suggestions=DEFAULT_SUGGESTIONS,
    )


def _get_genai_client() -> genai.Client:
    """Instantiate Google GenAI client exclusively on the backend."""
    if not is_gemini_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "GEMINI_API_KEY is not configured in backend/.env. "
                "Add a valid Gemini API key on the server to use the AI Data Analyst."
            ),
        )
    return genai.Client(api_key=settings.GEMINI_API_KEY.strip())


def _generate_query_plan(req: AiAskRequest) -> StructuredQueryPlan:
    """Ask Gemini to translate the user's question into an allowlisted JSON query plan."""
    client = _get_genai_client()

    history_text = "\n".join(
        f"{turn.role.upper()}: {turn.content}" for turn in req.history[-6:]
    )
    ui_filter_context = {
        "start_date": req.start_date.isoformat() if req.start_date else None,
        "end_date": req.end_date.isoformat() if req.end_date else None,
        "branch_id": req.branch_id,
        "category": req.category,
        "product_id": req.product_id,
    }

    system_instruction = (
        "You are InsightX's query planner for an Indian supermarket BI database (INR ₹). "
        "NEVER write SQL. Output ONLY a JSON object matching the StructuredQueryPlan schema.\n"
        "Available tables & metrics:\n"
        "- sales: net_revenue, sales_transactions, average_transaction_value\n"
        "- sale_items: net_revenue, cogs, gross_profit, gross_margin_pct, units_sold, sales_transactions\n"
        "- wastage: wastage_value, quantity_wasted\n"
        "- complaints: total_complaints, avg_resolution_hours\n"
        "- replacements: replacement_value, operational_loss\n"
        "- inventory: closing_stock, stock_value\n"
        "Allowed group_by: branch, city, region, store_format, product, category, "
        "payment_method, reason, issue_category, severity, status, month, week, day (or null).\n"
        "Rules:\n"
        "1. If the user asks about products/categories/gross profit/units, use base_table='sale_items'.\n"
        "2. If the user asks about basket revenue/payment methods/transactions by branch/month, use base_table='sales' (or 'sale_items' if gross_profit is needed).\n"
        "3. If the user asks about wastage/shrinkage, use base_table='wastage'.\n"
        "4. If the user asks about complaints, use base_table='complaints'.\n"
        "5. If the question is too ambiguous or off-topic (e.g. weather, personal advice, mutations/deletes), set intent='clarify' or 'unsupported' with clarification_question.\n"
        "6. Remember Gross Profit is NEVER called Net Profit. Cap limit <= 50."
    )

    prompt = (
        f"Active UI filters: {json.dumps(ui_filter_context)}\n"
        f"Conversation history:\n{history_text or '(none)'}\n\n"
        f"User question: {req.question}"
    )

    try:
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=StructuredQueryPlan,
                temperature=0.0,
            ),
        )
        raw_text = (response.text or "").strip()
        plan = StructuredQueryPlan.model_validate_json(raw_text)
        return plan
    except (ValidationError, json.JSONDecodeError) as exc:
        logger.warning("Gemini returned invalid query plan JSON: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="AI planner produced an invalid query plan. Please rephrase your question.",
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Gemini query planning call failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini API error during query planning: {exc}",
        ) from exc


def _validate_and_normalize_plan(
    plan: StructuredQueryPlan,
    req: AiAskRequest,
    scoped_branch_id: str | None = None,
    allowed_branch_ids: list[str] | None = None,
) -> StructuredQueryPlan:
    """Enforce strict allowlist rules and merge explicit UI filters."""
    if plan.intent != "query":
        return plan

    # Enforce branch-level RBAC before executing any database query
    effective_branch_id = plan.filters.branch_id or req.branch_id
    effective_city = plan.filters.city
    if scoped_branch_id is not None and allowed_branch_ids is not None and len(allowed_branch_ids) == 1:
        # Strict single-branch scope (e.g. branch_manager): always lock to assigned branch
        effective_branch_id = scoped_branch_id
        effective_city = None
    elif scoped_branch_id is not None:
        effective_branch_id = scoped_branch_id
    elif allowed_branch_ids is not None and effective_branch_id not in allowed_branch_ids:
        effective_branch_id = None
        effective_city = None

    # Merge explicit UI filters if not overridden in plan
    merged_filters = PlanFilters(
        start_date=plan.filters.start_date or req.start_date,
        end_date=plan.filters.end_date or req.end_date,
        branch_id=effective_branch_id,
        city=effective_city,
        category=plan.filters.category or req.category,
        product_id=plan.filters.product_id or req.product_id,
    )

    if (
        merged_filters.start_date
        and merged_filters.end_date
        and merged_filters.start_date > merged_filters.end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date range in query plan: start_date > end_date.",
        )

    # Normalize dimension-table selections cleanly to fact tables
    base_table = plan.base_table
    if base_table == "branches":
        base_table = "sales"
    elif base_table == "products":
        base_table = "sale_items"

    # If group_by requires Product or Sales attributes, ensure compatible base_table
    if base_table == "sales" and (
        plan.group_by in ("product", "category")
        or any(m in ("cogs", "gross_profit", "gross_margin_pct", "units_sold") for m in plan.metrics)
        or merged_filters.category
        or merged_filters.product_id
    ):
        base_table = "sale_items"

    allowed_metrics = TABLE_ALLOWED_METRICS[base_table]
    valid_metrics = [m for m in plan.metrics if m in allowed_metrics]
    if not valid_metrics:
        # Pick primary default metric for that table
        default_metric_by_table = {
            "sales": "net_revenue",
            "sale_items": "net_revenue",
            "wastage": "wastage_value",
            "complaints": "total_complaints",
            "replacements": "replacement_value",
            "inventory": "stock_value",
        }
        valid_metrics = [default_metric_by_table[base_table]]  # type: ignore[list-item]

    safe_limit = min(50, max(1, int(plan.limit)))
    return StructuredQueryPlan(
        intent="query",
        base_table=base_table,  # type: ignore[arg-type]
        metrics=valid_metrics,  # type: ignore[arg-type]
        group_by=plan.group_by,
        filters=merged_filters,
        order_by=plan.order_by,
        order_dir=plan.order_dir,
        limit=safe_limit,
        chart_type=plan.chart_type,
        clarification_question=plan.clarification_question,
        rationale=plan.rationale,
    )


def _to_float_or_int(val: Any, is_int: bool = False) -> Any:
    if val is None:
        return 0
    if isinstance(val, Decimal):
        val = float(val)
    if isinstance(val, (int, float)):
        if not math.isfinite(float(val)):
            return 0
        return int(round(val)) if is_int else round(float(val), 2)
    return val


def _execute_validated_plan(
    db: Session,
    plan: StructuredQueryPlan,
    allowed_branch_ids: list[str] | None = None,
) -> tuple[list[str], list[dict[str, Any]], str, AiChartConfig | None]:
    """Compile and execute a strictly read-only parameterized SQLAlchemy query."""
    f = plan.filters
    base = plan.base_table

    model_map = {
        "sales": Sale,
        "sale_items": SaleItem,
        "wastage": Wastage,
        "complaints": Complaint,
        "replacements": Replacement,
        "inventory": Inventory,
    }
    model = model_map[base]

    date_col_map = {
        "sales": Sale.sale_timestamp,
        "sale_items": SaleItem.sale_date,
        "wastage": Wastage.wastage_date,
        "complaints": Complaint.complaint_date,
        "replacements": Replacement.replacement_date,
        "inventory": Inventory.snapshot_date,
    }
    date_col = date_col_map[base]

    # Build safe WHERE conditions
    conds: list[Any] = []
    if f.start_date:
        if base == "sales":
            conds.append(Sale.sale_timestamp >= datetime.combine(f.start_date, time.min))
        else:
            conds.append(date_col >= f.start_date)
    if f.end_date:
        if base == "sales":
            conds.append(
                Sale.sale_timestamp < datetime.combine(f.end_date + timedelta(days=1), time.min)
            )
        else:
            conds.append(date_col <= f.end_date)
    if f.branch_id:
        conds.append(getattr(model, "branch_id") == f.branch_id)
    elif allowed_branch_ids is not None:
        conds.append(getattr(model, "branch_id").in_(allowed_branch_ids))
    if f.city:
        conds.append(Branch.city == f.city)
    if f.category and base != "sales":
        conds.append(Product.category == f.category)
    if f.product_id and base != "sales":
        conds.append(getattr(model, "product_id") == f.product_id)

    # Determine required safe FK joins
    need_branch = bool(f.city) or plan.group_by in (
        "branch",
        "city",
        "region",
        "store_format",
    )
    need_product = (
        base != "sales"
        and (bool(f.category) or plan.group_by in ("product", "category"))
    )

    # Determine group_by SQL expression
    group_expr: Any = None
    group_key: str | None = None
    is_time_group = False
    if plan.group_by == "branch":
        group_expr = Branch.branch_name.label("branch_name")
        group_key = "branch_name"
    elif plan.group_by == "city":
        group_expr = Branch.city.label("city")
        group_key = "city"
    elif plan.group_by == "region":
        group_expr = Branch.region.label("region")
        group_key = "region"
    elif plan.group_by == "store_format":
        group_expr = Branch.store_format.label("store_format")
        group_key = "store_format"
    elif plan.group_by == "product" and base != "sales":
        group_expr = Product.product_name.label("product_name")
        group_key = "product_name"
    elif plan.group_by == "category" and base != "sales":
        group_expr = Product.category.label("category")
        group_key = "category"
    elif plan.group_by == "payment_method" and base == "sales":
        group_expr = Sale.payment_method.label("payment_method")
        group_key = "payment_method"
    elif plan.group_by == "reason" and base in ("wastage", "replacements"):
        group_expr = getattr(model, "reason").label("reason")
        group_key = "reason"
    elif plan.group_by == "issue_category" and base == "complaints":
        group_expr = Complaint.issue_category.label("issue_category")
        group_key = "issue_category"
    elif plan.group_by == "severity" and base == "complaints":
        group_expr = Complaint.severity.label("severity")
        group_key = "severity"
    elif plan.group_by == "status" and base == "complaints":
        group_expr = Complaint.status.label("status")
        group_key = "status"
    elif plan.group_by in ("month", "week", "day"):
        group_expr = _period_expr(db, date_col, plan.group_by).label("period")
        group_key = "period"
        is_time_group = True

    # Build allowlisted metric expressions
    metric_exprs: dict[str, Any] = {}
    if base == "sales":
        metric_exprs = {
            "net_revenue": func.coalesce(func.sum(Sale.net_amount), 0).label("net_revenue"),
            "sales_transactions": func.count(Sale.sale_id).label("sales_transactions"),
            "average_transaction_value": func.coalesce(
                func.avg(Sale.net_amount), 0
            ).label("average_transaction_value"),
        }
    elif base == "sale_items":
        rev_sum = func.coalesce(func.sum(SaleItem.net_revenue), 0)
        cogs_sum = func.coalesce(func.sum(SaleItem.cogs), 0)
        gp_expr = rev_sum - cogs_sum
        metric_exprs = {
            "net_revenue": rev_sum.label("net_revenue"),
            "cogs": cogs_sum.label("cogs"),
            "gross_profit": gp_expr.label("gross_profit"),
            "gross_margin_pct": case(
                (rev_sum > 0, (gp_expr / rev_sum) * 100.0), else_=0.0
            ).label("gross_margin_pct"),
            "units_sold": func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
            "sales_transactions": func.count(func.distinct(SaleItem.sale_id)).label(
                "sales_transactions"
            ),
        }
    elif base == "wastage":
        metric_exprs = {
            "wastage_value": func.coalesce(func.sum(Wastage.wastage_value), 0).label(
                "wastage_value"
            ),
            "quantity_wasted": func.coalesce(func.sum(Wastage.quantity_wasted), 0).label(
                "quantity_wasted"
            ),
        }
    elif base == "complaints":
        metric_exprs = {
            "total_complaints": func.count(Complaint.complaint_id).label(
                "total_complaints"
            ),
            "avg_resolution_hours": func.coalesce(
                func.avg(Complaint.resolution_hours), 0
            ).label("avg_resolution_hours"),
        }
    elif base == "replacements":
        metric_exprs = {
            "replacement_value": func.coalesce(
                func.sum(Replacement.replacement_value), 0
            ).label("replacement_value"),
            "operational_loss": func.coalesce(
                func.sum(
                    case(
                        (
                            Replacement.also_logged_as_wastage.is_(False),
                            Replacement.replacement_value,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("operational_loss"),
        }
    elif base == "inventory":
        metric_exprs = {
            "closing_stock": func.coalesce(func.sum(Inventory.closing_stock), 0).label(
                "closing_stock"
            ),
            "stock_value": func.coalesce(func.sum(Inventory.stock_value), 0).label(
                "stock_value"
            ),
        }

    selected_metrics = [m for m in plan.metrics if m in metric_exprs]
    select_cols: list[Any] = []
    if group_expr is not None:
        select_cols.append(group_expr)
    for m in selected_metrics:
        select_cols.append(metric_exprs[m])

    stmt = select(*select_cols)
    if need_branch:
        stmt = stmt.join(Branch, getattr(model, "branch_id") == Branch.branch_id)
    if need_product:
        stmt = stmt.join(Product, getattr(model, "product_id") == Product.product_id)
    if conds:
        stmt = stmt.where(*conds)
    if group_expr is not None:
        stmt = stmt.group_by(group_expr)

    # Order by period ascending for time series, or requested metric
    if is_time_group:
        stmt = stmt.order_by(group_expr.asc())
    else:
        order_target_key = (
            plan.order_by
            if plan.order_by in selected_metrics
            else selected_metrics[0]
        )
        order_col = metric_exprs[order_target_key]
        stmt = stmt.order_by(
            order_col.asc() if plan.order_dir == "asc" else order_col.desc()
        )

    stmt = stmt.limit(plan.limit)

    rows_raw = db.execute(stmt).all()
    columns: list[str] = []
    if group_key:
        columns.append(group_key)
    columns.extend(selected_metrics)

    int_metrics = {"sales_transactions", "total_complaints"}
    verified_rows: list[dict[str, Any]] = []
    for r in rows_raw:
        mapping = r._mapping
        row_dict: dict[str, Any] = {}
        for col in columns:
            val = mapping[col]
            if col == group_key:
                row_dict[col] = str(val) if val is not None else "Unknown"
            else:
                row_dict[col] = _to_float_or_int(val, is_int=(col in int_metrics))
        verified_rows.append(row_dict)

    # Build human-readable audit SQL summary
    dialect_name = "sqlite" if _is_sqlite(db) else "mysql"
    compiled_str = str(stmt.compile(compile_kwargs={"literal_binds": False}))
    audit_summary = (
        f"[{dialect_name.upper()} READ-ONLY] table={base} | metrics={','.join(selected_metrics)} "
        f"| group_by={group_key or 'none'} | limit={plan.limit} | sql={compiled_str}"
    )

    chart_config: AiChartConfig | None = None
    if (
        group_key
        and len(verified_rows) > 1
        and plan.chart_type != "none"
    ):
        resolved_chart: str = "line" if is_time_group else plan.chart_type
        if resolved_chart not in ("bar", "line"):
            resolved_chart = "bar"
        chart_config = AiChartConfig(
            chart_type=resolved_chart,  # type: ignore[arg-type]
            title=f"{', '.join(selected_metrics)} by {group_key}",
            x_key=group_key,
            y_keys=selected_metrics[:2],
        )

    return columns, verified_rows, audit_summary, chart_config


def _synthesize_answer(
    *,
    question: str,
    plan: StructuredQueryPlan,
    verified_rows: list[dict[str, Any]],
) -> tuple[str, str, list[str]]:
    """Ask Gemini to explain ONLY the verified database rows without inventing numbers."""
    client = _get_genai_client()

    if not verified_rows:
        return (
            "No matching records were found in MySQL for this query and filter scope.",
            "Try widening the timeframe selector (for example, 'All time') or clearing branch/category filters, or upload CSV data first.",
            [
                "Show the monthly revenue trend.",
                "Compare revenue across branches.",
            ],
        )

    class SynthesisSchema(BaseModel):
        verified_summary: str
        interpretation: str
        follow_up_questions: list[str]

    system_instruction = (
        "You are InsightX's grounded BI analyst. Currency is Indian Rupee (₹).\n"
        "You are given ONLY verified MySQL query results. NEVER invent or extrapolate numbers.\n"
        "1. In `verified_summary`, state the exact verified database numbers clearly.\n"
        "2. In `interpretation`, explain business takeaways and operational drivers concisely.\n"
        "3. Never call Gross Profit 'Net Profit'.\n"
        "4. Suggest 2-3 short relevant follow_up_questions."
    )

    prompt = (
        f"User question: {question}\n"
        f"Validated query plan: {plan.model_dump_json()}\n"
        f"Verified database rows ({len(verified_rows)} rows): {json.dumps(verified_rows)}"
    )

    try:
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=SynthesisSchema,
                temperature=0.2,
            ),
        )
        parsed = json.loads((response.text or "").strip())
        verified_summary = str(parsed.get("verified_summary") or "").strip()
        interpretation = str(parsed.get("interpretation") or "").strip()
        follow_ups = [
            str(q) for q in (parsed.get("follow_up_questions") or []) if str(q).strip()
        ][:3]
        if not verified_summary:
            verified_summary = f"Retrieved {len(verified_rows)} verified rows from {plan.base_table}."
        if not interpretation:
            interpretation = "Review the verified metrics table and chart for detailed comparison."
        return verified_summary, interpretation, follow_ups
    except Exception as exc:
        logger.exception("Gemini synthesis call failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini API error during answer synthesis: {exc}",
        ) from exc


def ask_ai_analyst(
    db: Session,
    req: AiAskRequest,
    scoped_branch_id: str | None = None,
    allowed_branch_ids: list[str] | None = None,
) -> AiAskResponse:
    """Execute the full 5-step grounded AI Data Analyst pipeline."""
    raw_plan = _generate_query_plan(req)
    plan = _validate_and_normalize_plan(
        raw_plan,
        req,
        scoped_branch_id=scoped_branch_id,
        allowed_branch_ids=allowed_branch_ids,
    )

    if plan.intent != "query":
        clarify_msg = (
            plan.clarification_question
            or "Could you clarify which supermarket metric (revenue, gross profit, wastage, complaints, or inventory) and grouping you'd like to inspect?"
        )
        return AiAskResponse(
            question=req.question,
            clarification_needed=True,
            clarification_question=clarify_msg,
            verified_summary="Clarification needed before querying MySQL.",
            interpretation=clarify_msg,
            answer=clarify_msg,
            validated_plan=plan,
            columns=[],
            verified_rows=[],
            chart_config=None,
            follow_up_questions=DEFAULT_SUGGESTIONS[:3],
            trust_metadata=AiTrustMetadata(
                grounded=True,
                read_only=True,
                row_limit_applied=plan.limit,
                rows_returned=0,
                validated_table=plan.base_table,
                audit_query_summary="No database query executed (awaiting clarification).",
            ),
        )

    columns, verified_rows, audit_summary, chart_config = _execute_validated_plan(
        db, plan, allowed_branch_ids=allowed_branch_ids
    )
    verified_summary, interpretation, follow_ups = _synthesize_answer(
        question=req.question,
        plan=plan,
        verified_rows=verified_rows,
    )

    combined_answer = f"{verified_summary}\n\n{interpretation}".strip()
    return AiAskResponse(
        question=req.question,
        clarification_needed=False,
        clarification_question=None,
        verified_summary=verified_summary,
        interpretation=interpretation,
        answer=combined_answer,
        validated_plan=plan,
        columns=columns,
        verified_rows=verified_rows,
        chart_config=chart_config,
        follow_up_questions=follow_ups,
        trust_metadata=AiTrustMetadata(
            grounded=True,
            read_only=True,
            row_limit_applied=plan.limit,
            rows_returned=len(verified_rows),
            validated_table=plan.base_table,
            audit_query_summary=audit_summary,
        ),
    )
