"""Endpoints for listing and downloading sample datasets and CSV templates."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Branch
from app.schemas.auth import BranchDirectoryItem, BranchDirectoryResponse

from app.schemas.upload import SampleDatasetInfo, SampleListResponse
from app.services.dataset_specs import (
    DATASET_SPECS,
    ORDERED_DATASET_NAMES,
    get_dataset_spec,
)

router = APIRouter(prefix="/api/samples", tags=["samples"])

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_GENERATOR_DIR = PROJECT_ROOT / "sample_data_generator"
SAMPLE_OUTPUT_DIR = SAMPLE_GENERATOR_DIR / "output"
SAMPLE_TEMPLATE_DIR = SAMPLE_GENERATOR_DIR / "templates"


def _count_csv_data_rows(csv_path: Path) -> int:
    """Count data rows in a CSV file (excluding header) via streaming."""
    if not csv_path.is_file():
        return 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # skip header
        return sum(1 for _ in reader)


def _resolve_download_target(
    dataset_name: str, kind: Literal["sample", "template"] | None
) -> tuple[Path, str]:
    """Resolve safe local CSV path and download filename for sample or template."""
    raw_name = dataset_name.strip().lower()
    if raw_name.endswith(".csv"):
        raw_name = raw_name[:-4]

    resolved_kind = kind
    if raw_name.endswith("_template"):
        base_name = raw_name[: -len("_template")]
        if resolved_kind is None:
            resolved_kind = "template"
    else:
        base_name = raw_name
        if resolved_kind is None:
            resolved_kind = "sample"

    spec = get_dataset_spec(base_name)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Unknown dataset '{dataset_name}'. Valid datasets: "
                + ", ".join(ORDERED_DATASET_NAMES)
            ),
        )

    if resolved_kind == "template":
        filename = f"{spec.name}_template.csv"
        file_path = (SAMPLE_TEMPLATE_DIR / filename).resolve()
        expected_parent = SAMPLE_TEMPLATE_DIR.resolve()
    else:
        filename = f"{spec.name}.csv"
        file_path = (SAMPLE_OUTPUT_DIR / filename).resolve()
        expected_parent = SAMPLE_OUTPUT_DIR.resolve()

    if file_path.parent != expected_parent or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"{resolved_kind.capitalize()} CSV '{filename}' not found on disk. "
                "Run `python sample_data_generator/generate_data.py` to generate it."
            ),
        )

    return file_path, filename


@router.get("/branches", response_model=BranchDirectoryResponse)
def list_available_branches(db: Session = Depends(get_db)) -> BranchDirectoryResponse:
    """Return active supermarket branches for signup/demo role selection."""
    rows = (
        db.execute(
            select(Branch)
            .where(Branch.is_active.is_(True))
            .order_by(Branch.branch_id.asc())
        )
        .scalars()
        .all()
    )
    return BranchDirectoryResponse(
        branches=[
            BranchDirectoryItem(
                branch_id=b.branch_id,
                branch_name=b.branch_name,
                city=b.city,
                region=b.region,
                store_format=b.store_format,
            )
            for b in rows
        ]
    )


@router.get("/list", response_model=SampleListResponse)
def list_sample_datasets() -> SampleListResponse:
    """List available generated sample CSVs and header-only template CSVs."""
    items: list[SampleDatasetInfo] = []
    for name in ORDERED_DATASET_NAMES:
        spec = DATASET_SPECS[name]
        sample_filename = f"{name}.csv"
        template_filename = f"{name}_template.csv"
        sample_path = SAMPLE_OUTPUT_DIR / sample_filename
        template_path = SAMPLE_TEMPLATE_DIR / template_filename

        sample_exists = sample_path.is_file()
        sample_rows = _count_csv_data_rows(sample_path) if sample_exists else 0
        sample_bytes = sample_path.stat().st_size if sample_exists else 0

        items.append(
            SampleDatasetInfo(
                dataset_name=name,
                upload_order=spec.upload_order,
                description=spec.description,
                dependencies=spec.dependencies,
                expected_columns=spec.expected_columns,
                required_columns=spec.required_columns,
                sample_filename=sample_filename,
                sample_exists=sample_exists,
                sample_row_count=sample_rows,
                sample_size_bytes=sample_bytes,
                template_filename=template_filename,
                template_exists=template_path.is_file(),
                sample_download_url=f"/api/samples/download/{name}?kind=sample",
                template_download_url=f"/api/samples/download/{name}?kind=template",
            )
        )

    return SampleListResponse(
        datasets=items,
        total_datasets=len(items),
        zip_download_url="/api/samples/download-zip",
    )


@router.get("/download/{dataset_name}")
def download_sample_dataset(
    dataset_name: str,
    kind: Literal["sample", "template"] | None = Query(
        default=None,
        description="Download 'sample' data CSV or clean header-only 'template' CSV.",
    ),
) -> FileResponse:
    """Download a sample CSV or header-only template CSV."""
    file_path, filename = _resolve_download_target(dataset_name, kind)
    return FileResponse(
        path=file_path,
        media_type="text/csv; charset=utf-8",
        filename=filename,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache",
        },
    )


@router.get("/download-zip")
def download_samples_zip(
    include: Literal["all", "samples", "templates"] = Query(
        default="all",
        description="Include generated sample CSVs, templates, or both.",
    ),
) -> StreamingResponse:
    """Stream a ZIP archive containing sample CSVs and/or header-only templates."""
    buffer = io.BytesIO()
    files_added = 0

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        if include in ("all", "samples"):
            for name in ORDERED_DATASET_NAMES:
                sample_path = SAMPLE_OUTPUT_DIR / f"{name}.csv"
                if sample_path.is_file():
                    zf.write(sample_path, arcname=f"samples/{name}.csv")
                    files_added += 1

        if include in ("all", "templates"):
            for name in ORDERED_DATASET_NAMES:
                template_path = SAMPLE_TEMPLATE_DIR / f"{name}_template.csv"
                if template_path.is_file():
                    zf.write(template_path, arcname=f"templates/{name}_template.csv")
                    files_added += 1

    if files_added == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No sample or template CSV files were found to archive.",
        )

    buffer.seek(0)
    archive_name = (
        "insightx_sample_datasets.zip"
        if include == "all"
        else f"insightx_{include}.zip"
    )
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{archive_name}"',
            "Cache-Control": "no-cache",
        },
    )
