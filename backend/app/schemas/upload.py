"""Pydantic DTOs for sample datasets, CSV preview, validation, import, and rollback."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SampleDatasetInfo(BaseModel):
    """Metadata describing a single sample CSV and its header-only template."""

    dataset_name: str
    upload_order: int
    description: str
    dependencies: list[str]
    expected_columns: list[str]
    required_columns: list[str]
    sample_filename: str
    sample_exists: bool
    sample_row_count: int
    sample_size_bytes: int
    template_filename: str
    template_exists: bool
    sample_download_url: str
    template_download_url: str


class SampleListResponse(BaseModel):
    """Response for GET /api/samples/list."""

    datasets: list[SampleDatasetInfo]
    total_datasets: int
    zip_download_url: str


class CleaningRules(BaseModel):
    """User-approved data cleaning operations applied during atomic import."""

    trim_whitespace: bool = True
    normalize_casing: bool = True
    parse_flexible_dates: bool = True
    strip_currency_symbols: bool = True
    recalculate_derived_totals: bool = False
    skip_duplicates: bool = True
    reject_invalid_rows: bool = True


class PreviewResponse(BaseModel):
    """Response for POST /api/upload/preview."""

    upload_id: str
    dataset_type: str
    filename: str
    file_size_bytes: int
    headers: list[str]
    expected_columns: list[str]
    missing_required_columns: list[str]
    unmapped_columns: list[str]
    suggested_mapping: dict[str, str]
    total_rows: int
    sample_rows: list[dict[str, Any]]
    inferred_types: dict[str, str]


class ProposedCleaningAction(BaseModel):
    """Suggested non-destructive cleaning rule surfaced by validation."""

    rule_key: str
    title: str
    description: str
    affected_rows: int
    sample_examples: list[str] = Field(default_factory=list)
    recommended: bool = True


class IssueDetail(BaseModel):
    """Individual validation issue or outlier notice."""

    row_number: int
    column: str | None = None
    issue_type: str
    message: str
    raw_value: Any = None
    suggested_value: Any = None


class OutlierNotice(BaseModel):
    """Statistical outlier flagged during non-destructive validation."""

    row_number: int
    record_id: str | None = None
    column: str
    value: float
    lower_bound: float
    upper_bound: float
    method: str = "IQR"


class ValidationResponse(BaseModel):
    """Data Quality Report returned by POST /api/upload/validate."""

    upload_id: str
    dataset_type: str
    filename: str
    is_schema_valid: bool
    missing_required_columns: list[str]
    unmapped_columns: list[str]
    applied_mapping: dict[str, str]
    total_rows: int
    valid_rows: int
    cleanable_rows: int
    invalid_rows: int
    duplicate_rows: int
    fk_error_rows: int
    outlier_count: int
    issue_counts_by_type: dict[str, int]
    proposed_cleaning_actions: list[ProposedCleaningAction]
    sample_issues: list[IssueDetail]
    sample_outliers: list[OutlierNotice]
    can_import_with_cleaning: bool


class ImportResponse(BaseModel):
    """Response returned by POST /api/upload/import after atomic commit."""

    batch_id: str
    dataset_type: str
    filename: str
    status: str
    total_rows: int
    cleaned_rows: int
    inserted_rows: int
    rejected_rows: int
    duplicate_rows: int
    error_summary: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None = None


class UploadBatchSummary(BaseModel):
    """Summary metadata for a single upload batch."""

    batch_id: str
    entity_type: str
    filename: str
    file_size_bytes: int
    status: str
    total_rows: int
    cleaned_rows: int
    inserted_rows: int
    rejected_rows: int
    duplicate_rows: int
    error_summary: dict[str, Any] | None = None
    uploaded_by: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class UploadHistoryResponse(BaseModel):
    """Paginated response for GET /api/upload/history."""

    items: list[UploadBatchSummary]
    total: int
    limit: int
    offset: int


class BatchRecordAudit(BaseModel):
    """Row-level original, cleaned, and rejected record payload."""

    record_id: int
    row_number: int
    record_status: Literal["cleaned", "rejected", "duplicate"] | str
    target_record_id: str | None = None
    original_payload: dict[str, Any]
    cleaned_payload: dict[str, Any] | None = None
    rejection_reasons: list[str] | None = None
    transformations_applied: list[str] | None = None


class QualityReportResponse(BaseModel):
    """Response for GET /api/upload/{batch_id}/quality-report."""

    batch: UploadBatchSummary
    records: list[BatchRecordAudit]
    total_matching_records: int
    limit: int
    offset: int


class RollbackResponse(BaseModel):
    """Response for DELETE /api/upload/{batch_id}/rollback."""

    batch_id: str
    entity_type: str
    previous_status: str
    new_status: str
    deleted_rows: int
    message: str
