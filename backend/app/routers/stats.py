"""FastAPI router for InsightX SciPy statistical analysis and hypothesis testing."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.routers.analytics import get_analytics_filters
from app.schemas.analytics import AnalyticsFilters
from app.schemas.stats import (
    CorrelationsResponse,
    DescriptiveStatsResponse,
    HypothesisPresetItem,
    HypothesisTestRequest,
    HypothesisTestResponse,
)
from app.services import stats_service
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api/statistics", tags=["statistics"])


@router.get("/descriptive", response_model=DescriptiveStatsResponse)
def descriptive_statistics(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    dataset: Literal[
        "sales",
        "sale_items",
        "products",
        "wastage",
        "complaints",
        "replacements",
        "inventory",
    ] = Query(default="sale_items"),
    db: Session = Depends(get_db),
) -> DescriptiveStatsResponse:
    """Compute descriptive statistics (mean, median, mode, IQR, CV, skew, kurtosis) on DB data."""
    return stats_service.get_descriptive_statistics(
        db=db, dataset=dataset, filters=filters
    )


@router.get("/correlations", response_model=CorrelationsResponse)
def correlation_analysis(
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    dataset: Literal[
        "branch_metrics",
        "sales",
        "sale_items",
        "products",
        "wastage",
        "replacements",
        "inventory",
    ] = Query(default="branch_metrics"),
    method: Literal["pearson", "spearman", "covariance"] = Query(default="pearson"),
    x_var: str | None = Query(default=None),
    y_var: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> CorrelationsResponse:
    """Compute Pearson, Spearman, covariance matrices, notable pairs, and scatter points."""
    return stats_service.get_correlations(
        db=db,
        dataset=dataset,
        filters=filters,
        x_var=x_var,
        y_var=y_var,
        method=method,
    )


@router.get("/hypothesis-presets", response_model=list[HypothesisPresetItem])
def hypothesis_presets(
    _current_user: User = Depends(get_current_user),
) -> list[HypothesisPresetItem]:
    """Return suggested retail business hypothesis tests."""
    return stats_service.get_hypothesis_presets()


@router.post("/hypothesis-test", response_model=HypothesisTestResponse)
def run_hypothesis_test(
    payload: HypothesisTestRequest,
    filters: Annotated[AnalyticsFilters, Depends(get_analytics_filters)],
    db: Session = Depends(get_db),
) -> HypothesisTestResponse:
    """Run a SciPy hypothesis test on live database records and return full interpretation."""
    return stats_service.run_hypothesis_test(db=db, req=payload, filters=filters)
