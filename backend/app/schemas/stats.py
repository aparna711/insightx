"""Pydantic schemas for InsightX SciPy statistical analysis and hypothesis testing."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.analytics import AnalyticsFilters


class HistogramBin(BaseModel):
    """Single frequency bin for distribution charts."""

    bin_label: str
    bin_start: float
    bin_end: float
    count: int


class VariableDescriptiveStats(BaseModel):
    """Complete descriptive statistics and distribution summary for a numerical column."""

    variable: str
    label: str
    unit: str = ""
    count: int
    mean: float
    median: float
    mode: float | None = None
    min: float
    max: float
    range: float
    variance: float
    std_dev: float
    q1: float
    q3: float
    p10: float
    p90: float
    iqr: float
    cv_pct: float | None = None
    skewness: float
    kurtosis: float
    outliers_count: int
    histogram: list[HistogramBin]


class FrequencyValueItem(BaseModel):
    """Single categorical or discrete value frequency entry."""

    value: str
    count: int
    share_pct: float
    unit: str = "records"


class CategoryFrequencyGroup(BaseModel):
    """Top value frequency distribution for a categorical/discrete column."""

    field: str
    label: str
    unit: str = "records"
    total_count: int
    items: list[FrequencyValueItem]


class DescriptiveStatsResponse(BaseModel):
    """Response for GET /api/statistics/descriptive."""

    dataset: str
    filters: AnalyticsFilters
    row_count: int
    variables: list[VariableDescriptiveStats]
    frequency_distributions: list[CategoryFrequencyGroup] = Field(default_factory=list)


class CorrelationCell(BaseModel):
    """Pairwise correlation and covariance entry."""

    var_x: str
    var_y: str
    value: float = 0.0
    p_value: float | None = None
    pearson_r: float
    pearson_p_value: float
    spearman_rho: float
    spearman_p_value: float
    covariance: float
    sample_size: int


class NotableCorrelationPair(BaseModel):
    """Strongest pairwise relationship ranked by |value| for quick insights."""

    var_x: str
    var_y: str
    label_x: str
    label_y: str
    unit_x: str = ""
    unit_y: str = ""
    metric_unit: str = "dimensionless"
    value: float
    p_value: float | None = None
    sample_size: int
    direction: Literal["positive", "negative", "neutral"]
    strength: Literal["strong", "moderate", "weak"]


class ScatterPoint(BaseModel):
    """Single (x, y) point for scatter visualization."""

    x: float
    y: float
    label: str | None = None


class CorrelationVariableMeta(BaseModel):
    key: str
    label: str
    unit: str = ""


class CorrelationsResponse(BaseModel):
    """Response for GET /api/statistics/correlations."""

    dataset: str
    method: Literal["pearson", "spearman", "covariance"] = "pearson"
    metric_unit: str = "dimensionless"
    filters: AnalyticsFilters
    variables: list[CorrelationVariableMeta]
    matrix: list[CorrelationCell]
    notable_pairs: list[NotableCorrelationPair] = Field(default_factory=list)
    scatter_x: str
    scatter_y: str
    scatter_points: list[ScatterPoint]


class HypothesisTestRequest(BaseModel):
    """Request body for POST /api/statistics/hypothesis-test."""

    research_question: str = Field(
        ..., min_length=3, max_length=500, description="Business research question to test."
    )
    test_type: Literal[
        "auto",
        "independent_t",
        "paired_t",
        "chi_square",
        "anova",
        "pearson",
        "spearman",
    ] = "auto"
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    dataset: str | None = None
    metric: str | None = None
    group_by: str | None = None
    group_a: str | None = None
    group_b: str | None = None
    var_x: str | None = None
    var_y: str | None = None


class HypothesisGroupSummary(BaseModel):
    """Descriptive summary for each group or category in a hypothesis test."""

    group: str
    n: int
    mean: float | None = None
    std_dev: float | None = None
    median: float | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class HypothesisTestResponse(BaseModel):
    """Structured statistical test result with business interpretation."""

    research_question: str
    null_hypothesis: str
    alternative_hypothesis: str
    alpha: float
    test_type: str
    test_name: str
    selection_reason: str
    assumptions: list[str]
    sample_size: int
    statistic_name: str
    test_statistic: float
    p_value: float
    degrees_of_freedom: str | None = None
    confidence_interval: list[float] | None = None
    decision: Literal["reject_h0", "fail_to_reject_h0"]
    decision_label: str
    statistical_interpretation: str
    business_implications: str
    group_summaries: list[HypothesisGroupSummary]
    chart_type: Literal["bar", "scatter", "grouped_bar"]
    chart_data: list[dict[str, Any]]
    metric_unit: str = ""
    x_unit: str = ""
    y_unit: str = ""
    x_label: str = ""
    y_label: str = ""


class HypothesisPresetItem(BaseModel):
    """Preconfigured business hypothesis test suggestion."""

    id: str
    research_question: str
    recommended_test: str
    description: str
