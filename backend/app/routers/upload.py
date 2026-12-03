"""CSV upload preview, validation, atomic import, history, quality report, and rollback."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.upload import (
    CleaningRules,
    ImportResponse,
    PreviewResponse,
    QualityReportResponse,
    RollbackResponse,
    UploadBatchSummary,
    UploadHistoryResponse,
    ValidationResponse,
)
from app.services import ingestion_service

router = APIRouter(prefix="/api/upload", tags=["upload"])


def _parse_column_mapping(raw: str | None) -> dict[str, str] | None:
    """Parse optional JSON column_mapping form field."""
    if raw is None or raw.strip() == "":
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON in column_mapping: {exc}",
        ) from exc
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="column_mapping must be a JSON object mapping source columns to target columns.",
        )
    return parsed


def _parse_cleaning_rules(raw: str | None) -> CleaningRules | None:
    """Parse optional JSON cleaning_rules form field into CleaningRules."""
    if raw is None or raw.strip() == "":
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON in cleaning_rules: {exc}",
        ) from exc
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="cleaning_rules must be a JSON object.",
        )
    try:
        return CleaningRules.model_validate(parsed)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid cleaning_rules options: {exc.errors()}",
        ) from exc


@router.post("/preview", response_model=PreviewResponse)
def preview_upload(
    file: UploadFile = File(..., description="CSV file to preview and stage."),
    dataset_type: str = Form(
        ...,
        description="Target table: branches, products, sales, sale_items, inventory, wastage, complaints, or replacements.",
    ),
    sample_limit: int = Form(10, ge=1, le=50),
) -> PreviewResponse:
    """Parse headers, sample rows, row count, and inferred data types without DB writes."""
    return ingestion_service.preview_csv(
        dataset_type=dataset_type,
        upload_file=file,
        sample_limit=sample_limit,
    )


@router.post("/validate", response_model=ValidationResponse)
def validate_upload(
    dataset_type: str = Form(..., description="Target dataset type."),
    file: UploadFile | None = File(default=None, description="Optional CSV file upload."),
    upload_id: str | None = Form(
        default=None, description="Staged upload_id returned from /api/upload/preview."
    ),
    column_mapping: str | None = Form(
        default=None,
        description="Optional JSON mapping of CSV header -> schema column name.",
    ),
    db: Session = Depends(get_db),
) -> ValidationResponse:
    """Validate schema, types, dates, duplicates, casing, FKs, and outliers non-destructively."""
    parsed_mapping = _parse_column_mapping(column_mapping)
    return ingestion_service.validate_csv(
        db=db,
        dataset_type=dataset_type,
        upload_file=file,
        upload_id=upload_id,
        column_mapping=parsed_mapping,
    )


@router.post(
    "/import",
    response_model=ImportResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_upload(
    dataset_type: str = Form(..., description="Target dataset type."),
    file: UploadFile | None = File(default=None, description="Optional CSV file upload."),
    upload_id: str | None = Form(
        default=None,
        description="Staged upload_id returned from /api/upload/preview or /validate.",
    ),
    column_mapping: str | None = Form(
        default=None,
        description="Optional JSON mapping of CSV header -> schema column name.",
    ),
    cleaning_rules: str | None = Form(
        default=None,
        description="Optional JSON CleaningRules approved by the user.",
    ),
    uploaded_by: str | None = Form(default="system"),
    db: Session = Depends(get_db),
) -> ImportResponse:
    """Apply user-approved cleaning rules and import valid rows in an atomic transaction."""
    parsed_mapping = _parse_column_mapping(column_mapping)
    parsed_rules = _parse_cleaning_rules(cleaning_rules)
    return ingestion_service.import_csv(
        db=db,
        dataset_type=dataset_type,
        upload_file=file,
        upload_id=upload_id,
        column_mapping=parsed_mapping,
        cleaning_rules=parsed_rules,
        uploaded_by=uploaded_by,
    )


@router.get("/history", response_model=UploadHistoryResponse)
def get_upload_history(
    dataset_type: str | None = Query(default=None),
    batch_status: str | None = Query(default=None, alias="status"),
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
) -> UploadHistoryResponse:
    """Return paginated upload batch history ordered newest first."""
    return ingestion_service.get_upload_history(
        db=db,
        dataset_type=dataset_type,
        batch_status=batch_status,
        limit=limit,
        offset=offset,
    )


@router.get("/{batch_id}", response_model=UploadBatchSummary)
def get_upload_batch(
    batch_id: str,
    db: Session = Depends(get_db),
) -> UploadBatchSummary:
    """Return metadata and aggregate counters for a single upload batch."""
    return ingestion_service.get_upload_batch(db=db, batch_id=batch_id)


@router.get("/{batch_id}/quality-report", response_model=QualityReportResponse)
def get_batch_quality_report(
    batch_id: str,
    record_status: str | None = Query(
        default=None,
        description="Filter row-level audit records: cleaned, rejected, or duplicate.",
    ),
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
) -> QualityReportResponse:
    """Return row-level original, cleaned, and rejected records for an upload batch."""
    return ingestion_service.get_batch_quality_report(
        db=db,
        batch_id=batch_id,
        record_status=record_status,
        limit=limit,
        offset=offset,
    )


@router.delete("/{batch_id}/rollback", response_model=RollbackResponse)
def rollback_upload_batch(
    batch_id: str,
    db: Session = Depends(get_db),
) -> RollbackResponse:
    """Roll back only target records inserted by the specified upload batch."""
    return ingestion_service.rollback_upload_batch(db=db, batch_id=batch_id)
