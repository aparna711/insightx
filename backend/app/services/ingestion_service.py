"""Chunked CSV preview, non-destructive validation, cleaning, atomic import, and rollback."""

from __future__ import annotations

import csv
import io
import json
import logging
import math
import re
import shutil
import tempfile
import uuid
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import (
    Branch,
    Complaint,
    Inventory,
    Product,
    Replacement,
    Sale,
    SaleItem,
    UploadBatch,
    UploadBatchRecord,
    User,
    Wastage,
)
from app.schemas.upload import (
    BatchRecordAudit,
    CleaningRules,
    ImportResponse,
    IssueDetail,
    OutlierNotice,
    PreviewResponse,
    ProposedCleaningAction,
    QualityReportResponse,
    RollbackResponse,
    UploadBatchSummary,
    UploadHistoryResponse,
    ValidationResponse,
)
from app.services.dataset_specs import (
    ORDERED_DATASET_NAMES,
    ColumnSpec,
    DatasetSpec,
    get_dataset_spec,
)

logger = logging.getLogger(__name__)

CHUNK_SIZE = 2000
STAGED_DIR = Path(tempfile.gettempdir()) / "insightx_staged_uploads"
STAGED_TTL_SECONDS = 3600
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB safety cap
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")
CURRENCY_STRIP_RE = re.compile(r"[₹$,\s]|^(?:rs\.?|inr)\s*", re.IGNORECASE)

DATE_FORMATS_FLEXIBLE = (
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d %b %Y",
    "%d %B %Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)

DATETIME_FORMATS_FLEXIBLE = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M",
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
)

BOOL_TRUE = {"true", "1", "yes", "y"}
BOOL_FALSE = {"false", "0", "no", "n"}


def _utcnow() -> datetime:
    """Return naive UTC timestamp compatible with MySQL DATETIME."""
    return datetime.now(UTC).replace(tzinfo=None)


def _prune_stale_staged_files() -> None:
    """Delete staged temporary upload files older than STAGED_TTL_SECONDS."""
    if not STAGED_DIR.exists():
        return
    cutoff = datetime.now(UTC).timestamp() - STAGED_TTL_SECONDS
    for entry in STAGED_DIR.iterdir():
        try:
            if entry.is_file() and entry.stat().st_mtime < cutoff:
                entry.unlink(missing_ok=True)
        except OSError:
            logger.debug("Unable to prune temp file %s", entry)


def _require_dataset_spec(dataset_type: str) -> DatasetSpec:
    """Resolve DatasetSpec or raise HTTP 400."""
    spec = get_dataset_spec(dataset_type)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported dataset_type '{dataset_type}'. Supported types: "
                + ", ".join(ORDERED_DATASET_NAMES)
            ),
        )
    return spec


def _save_upload_file_to_path(upload_file: UploadFile, target_path: Path) -> int:
    """Stream an UploadFile to disk in 1 MB chunks and validate size/non-emptiness."""
    total_bytes = 0
    upload_file.file.seek(0)
    with target_path.open("wb") as out:
        while True:
            chunk = upload_file.file.read(1024 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Uploaded file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
                )
            out.write(chunk)
    if total_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty.",
        )
    return total_bytes


def _stage_upload_file(upload_file: UploadFile) -> tuple[str, Path, str, int]:
    """Persist UploadFile to managed staging directory for multi-step preview/validate/import."""
    _prune_stale_staged_files()
    STAGED_DIR.mkdir(parents=True, exist_ok=True)
    filename = Path(upload_file.filename or "upload.csv").name
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are supported.",
        )
    upload_id = uuid.uuid4().hex
    csv_path = STAGED_DIR / f"{upload_id}.csv"
    meta_path = STAGED_DIR / f"{upload_id}.meta.json"
    try:
        size_bytes = _save_upload_file_to_path(upload_file, csv_path)
        meta_path.write_text(
            json.dumps(
                {
                    "filename": filename,
                    "size_bytes": size_bytes,
                    "created_at": _utcnow().isoformat(),
                }
            ),
            encoding="utf-8",
        )
    except Exception:
        csv_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        raise
    return upload_id, csv_path, filename, size_bytes


def _resolve_staged_upload(upload_id: str) -> tuple[Path, str, int]:
    """Resolve previously staged CSV path and metadata by upload_id."""
    cleaned_id = upload_id.strip().lower()
    if not UPLOAD_ID_RE.match(cleaned_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload_id format.",
        )
    csv_path = STAGED_DIR / f"{cleaned_id}.csv"
    meta_path = STAGED_DIR / f"{cleaned_id}.meta.json"
    if not csv_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Staged upload '{upload_id}' was not found or has expired.",
        )
    filename = f"{cleaned_id}.csv"
    size_bytes = csv_path.stat().st_size
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            filename = str(meta.get("filename") or filename)
            size_bytes = int(meta.get("size_bytes") or size_bytes)
        except (OSError, ValueError, TypeError):
            pass
    return csv_path, filename, size_bytes


def _cleanup_staged_upload(upload_id: str) -> None:
    """Remove staged CSV and metadata files once consumed."""
    cleaned_id = upload_id.strip().lower()
    if not UPLOAD_ID_RE.match(cleaned_id):
        return
    (STAGED_DIR / f"{cleaned_id}.csv").unlink(missing_ok=True)
    (STAGED_DIR / f"{cleaned_id}.meta.json").unlink(missing_ok=True)


def _detect_encoding_and_headers(csv_path: Path) -> tuple[str, list[str]]:
    """Detect compatible CSV text encoding and parse header columns."""
    raw_bytes = csv_path.read_bytes()
    encoding = "utf-8-sig"
    for candidate in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            raw_bytes[:65536].decode(candidate)
            encoding = candidate
            break
        except UnicodeDecodeError:
            continue

    try:
        with csv_path.open("r", encoding=encoding, newline="") as handle:
            reader = csv.reader(handle)
            header_row = next(reader, None)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to parse CSV headers: {exc}",
        ) from exc

    if not header_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file does not contain a header row.",
        )

    headers = [col.strip().lstrip("\ufeff") for col in header_row]
    if any(col == "" for col in headers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV header contains blank column names.",
        )
    if len(set(headers)) != len(headers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV header contains duplicate column names.",
        )
    return encoding, headers


def _suggest_column_mapping(
    headers: list[str], spec: DatasetSpec, user_mapping: dict[str, str] | None = None
) -> tuple[dict[str, str], list[str], list[str]]:
    """Compute column mapping, missing required columns, and unmapped extra columns."""
    canonical_by_norm = {
        re.sub(r"[^a-z0-9]", "", col.lower()): col for col in spec.expected_columns
    }
    expected_set = set(spec.expected_columns)
    mapping: dict[str, str] = {}

    # Apply explicit user mapping first
    if user_mapping:
        for src, dst in user_mapping.items():
            src_clean = src.strip()
            dst_clean = dst.strip()
            if dst_clean not in expected_set:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Mapped target column '{dst_clean}' does not exist in '{spec.name}'.",
                )
            mapping[src_clean] = dst_clean

    # Auto-map remaining exact/normalized headers
    already_mapped_targets = set(mapping.values())
    unmapped: list[str] = []
    for header in headers:
        if header in mapping:
            continue
        if header in expected_set and header not in already_mapped_targets:
            mapping[header] = header
            already_mapped_targets.add(header)
            continue
        norm = re.sub(r"[^a-z0-9]", "", header.lower())
        candidate = canonical_by_norm.get(norm)
        if candidate and candidate not in already_mapped_targets:
            mapping[header] = candidate
            already_mapped_targets.add(candidate)
        else:
            unmapped.append(header)

    mapped_targets = set(mapping.values())
    missing_required = [
        col for col in spec.required_columns if col not in mapped_targets
    ]
    return mapping, missing_required, unmapped


def _infer_column_type(values: list[str]) -> str:
    """Infer coarse human-readable data type from sample string values."""
    non_empty = [v.strip() for v in values if v is not None and v.strip() != ""]
    if not non_empty:
        return "empty"
    if all(v.casefold() in BOOL_TRUE | BOOL_FALSE for v in non_empty):
        return "boolean"
    if all(re.fullmatch(r"[+-]?\d+", v) for v in non_empty):
        return "integer"
    numeric_ok = True
    for v in non_empty:
        cleaned = CURRENCY_STRIP_RE.sub("", v)
        try:
            d = Decimal(cleaned)
            if not d.is_finite():
                numeric_ok = False
                break
        except InvalidOperation:
            numeric_ok = False
            break
    if numeric_ok:
        return "decimal"

    date_ok = True
    for v in non_empty:
        parsed = False
        for fmt in ("%Y-%m-%d", *DATE_FORMATS_FLEXIBLE):
            try:
                datetime.strptime(v, fmt)
                parsed = True
                break
            except ValueError:
                continue
        if not parsed:
            date_ok = False
            break
    if date_ok:
        return "date"

    dt_ok = True
    for v in non_empty:
        parsed = False
        for fmt in ("%Y-%m-%d %H:%M:%S", *DATETIME_FORMATS_FLEXIBLE):
            try:
                datetime.strptime(v, fmt)
                parsed = True
                break
            except ValueError:
                continue
        if not parsed:
            dt_ok = False
            break
    if dt_ok:
        return "datetime"

    return "string"


def preview_csv(
    *,
    dataset_type: str,
    upload_file: UploadFile,
    sample_limit: int = 10,
) -> PreviewResponse:
    """Stage uploaded CSV and return headers, sample rows, row count, and inferred types."""
    spec = _require_dataset_spec(dataset_type)
    upload_id, csv_path, filename, size_bytes = _stage_upload_file(upload_file)

    try:
        encoding, headers = _detect_encoding_and_headers(csv_path)
        suggested_mapping, missing_required, unmapped = _suggest_column_mapping(
            headers, spec
        )

        total_rows = 0
        sample_rows: list[dict[str, Any]] = []
        type_buffers: dict[str, list[str]] = {h: [] for h in headers}

        with pd.read_csv(
            csv_path,
            chunksize=CHUNK_SIZE,
            dtype=str,
            keep_default_na=False,
            encoding=encoding,
        ) as reader:
            for chunk in reader:
                chunk.columns = [str(c).strip().lstrip("\ufeff") for c in chunk.columns]
                chunk_len = len(chunk)
                total_rows += chunk_len
                if len(sample_rows) < sample_limit:
                    needed = sample_limit - len(sample_rows)
                    sample_rows.extend(chunk.head(needed).to_dict(orient="records"))
                if total_rows <= CHUNK_SIZE:
                    for h in headers:
                        if len(type_buffers[h]) < 200:
                            vals = chunk[h].tolist()
                            type_buffers[h].extend(vals[: 200 - len(type_buffers[h])])

        inferred_types = {h: _infer_column_type(type_buffers[h]) for h in headers}

        return PreviewResponse(
            upload_id=upload_id,
            dataset_type=spec.name,
            filename=filename,
            file_size_bytes=size_bytes,
            headers=headers,
            expected_columns=spec.expected_columns,
            missing_required_columns=missing_required,
            unmapped_columns=unmapped,
            suggested_mapping=suggested_mapping,
            total_rows=total_rows,
            sample_rows=sample_rows,
            inferred_types=inferred_types,
        )
    except HTTPException:
        _cleanup_staged_upload(upload_id)
        raise
    except Exception as exc:
        _cleanup_staged_upload(upload_id)
        logger.exception("Failed to preview CSV %s", filename)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse CSV file: {exc}",
        ) from exc


def _load_reference_sets(
    db: Session, spec: DatasetSpec
) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
    """Load existing PKs, unique column values, and valid FK ID sets from database."""
    pk_col = getattr(spec.model, spec.primary_key)
    existing_pks = {str(row[0]) for row in db.execute(select(pk_col)).all() if row[0] is not None}

    existing_uniques: dict[str, set[str]] = {}
    for uniq_col_name in spec.unique_columns:
        uniq_col = getattr(spec.model, uniq_col_name)
        existing_uniques[uniq_col_name] = {
            str(row[0]) for row in db.execute(select(uniq_col)).all() if row[0] is not None
        }

    fk_sets: dict[str, set[str]] = {}
    for fk in spec.foreign_keys:
        target_col = getattr(fk.target_model, fk.target_column)
        fk_sets[fk.column] = {
            str(row[0])
            for row in db.execute(select(target_col)).all()
            if row[0] is not None
        }

    return existing_pks, existing_uniques, fk_sets


def _parse_cell(
    *,
    raw_value: str,
    col: ColumnSpec,
    rules: CleaningRules,
) -> tuple[Any, list[str], list[tuple[str, str]]]:
    """Parse and optionally clean a single cell value.

    Returns:
        (parsed_value, rejection_reasons, cleanable_notices)
        where cleanable_notices is a list of (issue_type, description).
    """
    reasons: list[str] = []
    clean_notices: list[tuple[str, str]] = []

    trimmed = raw_value.strip()
    if raw_value != trimmed:
        if rules.trim_whitespace:
            clean_notices.append(
                ("whitespace", f"Trimmed whitespace on '{col.name}': '{raw_value}' -> '{trimmed}'")
            )
        else:
            reasons.append(f"Leading/trailing whitespace on '{col.name}'")

    val = trimmed if rules.trim_whitespace else raw_value

    if val == "":
        if col.required:
            reasons.append(f"Missing required field '{col.name}'")
        return None, reasons, clean_notices

    if col.dtype == "str":
        if col.canonical_values is not None:
            canon = col.canonical_values.get(val.casefold())
            if canon is None and "/" in val:
                parts = [p.strip() for p in val.split("/") if p.strip()]
                if len(parts) >= 2 and all(
                    p.casefold() in col.canonical_values for p in parts
                ):
                    canon = col.canonical_values[parts[0].casefold()]
                    clean_notices.append(
                        (
                            "slash_sample_option",
                            f"Resolved '/' option on '{col.name}': '{val}' -> '{canon}'",
                        )
                    )
                    val = canon
            elif canon is not None and val != canon:
                if rules.normalize_casing:
                    clean_notices.append(
                        (
                            "inconsistent_casing",
                            f"Normalized '{col.name}' casing: '{val}' -> '{canon}'",
                        )
                    )
                    val = canon
                else:
                    reasons.append(
                        f"Inconsistent casing on '{col.name}': '{val}' (expected '{canon}')"
                    )
        if col.max_length is not None and len(val) > col.max_length:
            reasons.append(
                f"Value in '{col.name}' exceeds max length {col.max_length} (got {len(val)})"
            )
            return None, reasons, clean_notices
        return val, reasons, clean_notices

    if col.dtype == "int":
        raw_candidates = [val]
        if "/" in val and not re.fullmatch(r"[+-]?\d+", CURRENCY_STRIP_RE.sub("", val)):
            parts = [p.strip() for p in val.split("/") if p.strip()]
            if len(parts) >= 2:
                raw_candidates = parts

        parsed_ints: list[int] = []
        multi_failed = False
        for idx_part, part_val in enumerate(raw_candidates):
            strict_match = re.fullmatch(r"[+-]?\d+", part_val)
            cleaned_int_str = part_val
            if not strict_match:
                candidate = CURRENCY_STRIP_RE.sub("", part_val)
                if re.fullmatch(r"[+-]?\d+", candidate):
                    if rules.strip_currency_symbols:
                        if idx_part == 0:
                            clean_notices.append(
                                (
                                    "dirty_numeric_formatting",
                                    f"Stripped formatting on '{col.name}': '{part_val}' -> '{candidate}'",
                                )
                            )
                        cleaned_int_str = candidate
                    else:
                        reasons.append(f"Type mismatch on integer '{col.name}': '{val}'")
                        return None, reasons, clean_notices
                else:
                    multi_failed = True
                    break
            p_int = int(cleaned_int_str)
            if col.strictly_positive and p_int <= 0:
                reasons.append(f"'{col.name}' must be > 0 (got {p_int})")
                return None, reasons, clean_notices
            if col.min_value is not None and p_int < col.min_value:
                reasons.append(f"'{col.name}' must be >= {col.min_value} (got {p_int})")
                return None, reasons, clean_notices
            if col.max_value is not None and p_int > col.max_value:
                reasons.append(f"'{col.name}' must be <= {col.max_value} (got {p_int})")
                return None, reasons, clean_notices
            parsed_ints.append(p_int)

        if multi_failed or not parsed_ints:
            reasons.append(f"Type mismatch on integer '{col.name}': '{val}'")
            return None, reasons, clean_notices
        if len(raw_candidates) >= 2:
            clean_notices.append(
                (
                    "slash_sample_option",
                    f"Resolved '/' option on '{col.name}': '{val}' -> '{parsed_ints[0]}'",
                )
            )
        return parsed_ints[0], reasons, clean_notices

    if col.dtype == "decimal":
        def _try_decimal(item: str) -> tuple[Decimal | None, bool]:
            try:
                d = Decimal(item)
                if not d.is_finite():
                    raise InvalidOperation("non-finite decimal")
                return d, False
            except InvalidOperation:
                cand = CURRENCY_STRIP_RE.sub("", item)
                try:
                    d = Decimal(cand)
                    if not d.is_finite():
                        raise InvalidOperation("non-finite decimal")
                    return d, True
                except InvalidOperation:
                    return None, False

        raw_candidates = [val]
        single_dec, _ = _try_decimal(val)
        if single_dec is None and "/" in val:
            parts = [p.strip() for p in val.split("/") if p.strip()]
            if len(parts) >= 2:
                raw_candidates = parts

        parsed_decs: list[Decimal] = []
        for idx_part, part_val in enumerate(raw_candidates):
            p_dec, stripped_fmt = _try_decimal(part_val)
            if p_dec is None:
                reasons.append(f"Type mismatch on decimal '{col.name}': '{val}'")
                return None, reasons, clean_notices
            if stripped_fmt:
                if rules.strip_currency_symbols:
                    if idx_part == 0:
                        clean_notices.append(
                            (
                                "dirty_numeric_formatting",
                                f"Stripped currency/comma formatting on '{col.name}': '{part_val}' -> '{p_dec}'",
                            )
                        )
                else:
                    reasons.append(f"Type mismatch on decimal '{col.name}': '{val}'")
                    return None, reasons, clean_notices
            float_val = float(p_dec)
            if col.strictly_positive and p_dec <= 0:
                reasons.append(f"'{col.name}' must be > 0 (got {p_dec})")
                return None, reasons, clean_notices
            if col.min_value is not None and float_val < col.min_value:
                reasons.append(f"'{col.name}' must be >= {col.min_value} (got {p_dec})")
                return None, reasons, clean_notices
            if col.max_value is not None and float_val > col.max_value:
                reasons.append(f"'{col.name}' must be <= {col.max_value} (got {p_dec})")
                return None, reasons, clean_notices
            parsed_decs.append(p_dec)

        if len(raw_candidates) >= 2:
            clean_notices.append(
                (
                    "slash_sample_option",
                    f"Resolved '/' option on '{col.name}': '{val}' -> '{parsed_decs[0]}'",
                )
            )
        return parsed_decs[0], reasons, clean_notices

    if col.dtype == "bool":
        lowered = val.casefold()
        if lowered in BOOL_TRUE:
            if val not in ("true", "1"):
                if rules.normalize_casing:
                    clean_notices.append(
                        ("inconsistent_casing", f"Normalized boolean '{col.name}': '{val}' -> 'true'")
                    )
            return True, reasons, clean_notices
        if lowered in BOOL_FALSE:
            if val not in ("false", "0"):
                if rules.normalize_casing:
                    clean_notices.append(
                        ("inconsistent_casing", f"Normalized boolean '{col.name}': '{val}' -> 'false'")
                    )
            return False, reasons, clean_notices
        if "/" in val:
            parts = [p.strip() for p in val.split("/") if p.strip()]
            if len(parts) >= 2 and all(
                p.casefold() in (BOOL_TRUE | BOOL_FALSE) for p in parts
            ):
                resolved_bool = parts[0].casefold() in BOOL_TRUE
                clean_notices.append(
                    (
                        "slash_sample_option",
                        f"Resolved '/' option on '{col.name}': '{val}' -> '{str(resolved_bool).lower()}'",
                    )
                )
                return resolved_bool, reasons, clean_notices
        reasons.append(f"Invalid boolean value on '{col.name}': '{val}'")
        return None, reasons, clean_notices

    if col.dtype == "date":
        def _try_date(item: str) -> tuple[date | None, bool]:
            try:
                return datetime.strptime(item, "%Y-%m-%d").date(), False
            except ValueError:
                for fmt in DATE_FORMATS_FLEXIBLE:
                    try:
                        return datetime.strptime(item, fmt).date(), True
                    except ValueError:
                        continue
                return None, False

        parsed_dt, is_flex = _try_date(val)
        if parsed_dt is not None:
            if is_flex:
                if rules.parse_flexible_dates:
                    clean_notices.append(
                        (
                            "non_iso_date",
                            f"Normalized date '{col.name}': '{val}' -> '{parsed_dt.isoformat()}'",
                        )
                    )
                    return parsed_dt, reasons, clean_notices
                reasons.append(f"Non-ISO date format on '{col.name}': '{val}'")
                return None, reasons, clean_notices
            return parsed_dt, reasons, clean_notices

        if "/" in val:
            parts = [p.strip() for p in val.split("/") if p.strip()]
            if len(parts) >= 2:
                multi_dates = [_try_date(p) for p in parts]
                if all(d is not None and (not flex or rules.parse_flexible_dates) for d, flex in multi_dates):
                    first_d = multi_dates[0][0]
                    clean_notices.append(
                        (
                            "slash_sample_option",
                            f"Resolved '/' option on '{col.name}': '{val}' -> '{first_d.isoformat()}'",  # type: ignore[union-attr]
                        )
                    )
                    return first_d, reasons, clean_notices

        reasons.append(f"Invalid date on '{col.name}': '{val}'")
        return None, reasons, clean_notices

    if col.dtype == "datetime":
        def _try_datetime(item: str) -> tuple[datetime | None, bool]:
            try:
                return datetime.strptime(item, "%Y-%m-%d %H:%M:%S"), False
            except ValueError:
                for fmt in DATETIME_FORMATS_FLEXIBLE:
                    try:
                        return datetime.strptime(item, fmt), True
                    except ValueError:
                        continue
                return None, False

        parsed_dt, is_flex = _try_datetime(val)
        if parsed_dt is not None:
            if is_flex:
                if rules.parse_flexible_dates:
                    clean_notices.append(
                        (
                            "non_iso_date",
                            f"Normalized datetime '{col.name}': '{val}' -> '{parsed_dt.strftime('%Y-%m-%d %H:%M:%S')}'",
                        )
                    )
                    return parsed_dt, reasons, clean_notices
                reasons.append(f"Non-ISO datetime format on '{col.name}': '{val}'")
                return None, reasons, clean_notices
            return parsed_dt, reasons, clean_notices

        if "/" in val:
            parts = [p.strip() for p in val.split("/") if p.strip()]
            if len(parts) >= 2:
                multi_dts = [_try_datetime(p) for p in parts]
                if all(d is not None and (not flex or rules.parse_flexible_dates) for d, flex in multi_dts):
                    first_dt = multi_dts[0][0]
                    clean_notices.append(
                        (
                            "slash_sample_option",
                            f"Resolved '/' option on '{col.name}': '{val}' -> '{first_dt.strftime('%Y-%m-%d %H:%M:%S')}'",  # type: ignore[union-attr]
                        )
                    )
                    return first_dt, reasons, clean_notices

        reasons.append(f"Invalid datetime on '{col.name}': '{val}'")
        return None, reasons, clean_notices

    return val, reasons, clean_notices


def _recalculate_derived_fields(
    spec: DatasetSpec, cleaned_row: dict[str, Any], transformations: list[str]
) -> None:
    """Optionally recompute derived financial totals when approved by user."""
    if spec.name == "sales":
        gross = cleaned_row.get("gross_amount")
        disc = cleaned_row.get("discount_amount")
        if isinstance(gross, Decimal) and isinstance(disc, Decimal):
            recomputed = (gross - disc).quantize(Decimal("0.01"))
            if cleaned_row.get("net_amount") != recomputed:
                transformations.append(
                    f"Recalculated 'net_amount': {cleaned_row.get('net_amount')} -> {recomputed}"
                )
                cleaned_row["net_amount"] = recomputed
    elif spec.name == "sale_items":
        qty = cleaned_row.get("quantity")
        price = cleaned_row.get("unit_price")
        cost = cleaned_row.get("unit_cost")
        disc = cleaned_row.get("discount_amount")
        if isinstance(qty, Decimal) and isinstance(price, Decimal) and isinstance(disc, Decimal):
            net_rev = (qty * price - disc).quantize(Decimal("0.01"))
            if cleaned_row.get("net_revenue") != net_rev:
                transformations.append(
                    f"Recalculated 'net_revenue': {cleaned_row.get('net_revenue')} -> {net_rev}"
                )
                cleaned_row["net_revenue"] = net_rev
        if isinstance(qty, Decimal) and isinstance(cost, Decimal):
            cogs = (qty * cost).quantize(Decimal("0.01"))
            if cleaned_row.get("cogs") != cogs:
                transformations.append(
                    f"Recalculated 'cogs': {cleaned_row.get('cogs')} -> {cogs}"
                )
                cleaned_row["cogs"] = cogs
    elif spec.name == "wastage":
        qty = cleaned_row.get("quantity_wasted")
        cost = cleaned_row.get("unit_cost")
        if isinstance(qty, Decimal) and isinstance(cost, Decimal):
            w_val = (qty * cost).quantize(Decimal("0.01"))
            if cleaned_row.get("wastage_value") != w_val:
                transformations.append(
                    f"Recalculated 'wastage_value': {cleaned_row.get('wastage_value')} -> {w_val}"
                )
                cleaned_row["wastage_value"] = w_val
    elif spec.name == "replacements":
        qty = cleaned_row.get("quantity_replaced")
        cost = cleaned_row.get("unit_cost")
        if isinstance(qty, Decimal) and isinstance(cost, Decimal):
            r_val = (qty * cost).quantize(Decimal("0.01"))
            if cleaned_row.get("replacement_value") != r_val:
                transformations.append(
                    f"Recalculated 'replacement_value': {cleaned_row.get('replacement_value')} -> {r_val}"
                )
                cleaned_row["replacement_value"] = r_val


def _evaluate_row(
    *,
    raw_row: dict[str, Any],
    row_number: int,
    spec: DatasetSpec,
    column_mapping: dict[str, str],
    rules: CleaningRules,
    fk_sets: dict[str, set[str]],
    seen_pks: set[str],
    existing_pks: set[str],
    seen_uniques: dict[str, set[str]],
    existing_uniques: dict[str, set[str]],
) -> dict[str, Any]:
    """Evaluate, clean, and classify a single CSV row."""
    mapped_raw: dict[str, str] = {}
    for raw_col, target_col in column_mapping.items():
        mapped_raw[target_col] = str(raw_row.get(raw_col, ""))

    cleaned_row: dict[str, Any] = {}
    rejection_reasons: list[str] = []
    clean_notices: list[tuple[str, str]] = []
    issue_types: list[str] = []

    for col in spec.columns:
        raw_val = mapped_raw.get(col.name, "")
        parsed_val, col_reasons, col_notices = _parse_cell(
            raw_value=raw_val, col=col, rules=rules
        )
        cleaned_row[col.name] = parsed_val
        if col_reasons:
            rejection_reasons.extend(col_reasons)
            for reason_msg in col_reasons:
                if "Missing required" in reason_msg:
                    issue_types.append("missing_required")
                elif "date" in reason_msg.lower():
                    issue_types.append("invalid_date")
                elif "casing" in reason_msg.lower():
                    issue_types.append("inconsistent_casing")
                else:
                    issue_types.append("type_mismatch")
        clean_notices.extend(col_notices)

    transformations = [msg for _, msg in clean_notices]
    if rules.recalculate_derived_totals and not rejection_reasons:
        _recalculate_derived_fields(spec, cleaned_row, transformations)

    # Check duplicates on PK
    pk_val = cleaned_row.get(spec.primary_key)
    is_duplicate = False
    if pk_val is not None:
        pk_str = str(pk_val)
        if pk_str in seen_pks or pk_str in existing_pks:
            is_duplicate = True
            source = "CSV file" if pk_str in seen_pks else "existing database"
            rejection_reasons.append(
                f"Duplicate primary key {spec.primary_key}='{pk_str}' already exists in {source}"
            )
            issue_types.append("duplicate")

    # Check unique column constraints (e.g. products.sku)
    if not is_duplicate:
        for uniq_col in spec.unique_columns:
            u_val = cleaned_row.get(uniq_col)
            if u_val is not None:
                u_str = str(u_val)
                if u_str in seen_uniques[uniq_col] or u_str in existing_uniques[uniq_col]:
                    is_duplicate = True
                    rejection_reasons.append(
                        f"Duplicate unique key {uniq_col}='{u_str}'"
                    )
                    issue_types.append("duplicate")
                    break

    # Check foreign keys against parent tables
    has_fk_error = False
    for fk in spec.foreign_keys:
        fk_val = cleaned_row.get(fk.column)
        if fk_val is not None and str(fk_val) not in fk_sets.get(fk.column, set()):
            has_fk_error = True
            rejection_reasons.append(
                f"Invalid foreign key: {fk.column}='{fk_val}' does not exist in {fk.target_table}"
            )
            issue_types.append("invalid_foreign_key")

    if is_duplicate and len(rejection_reasons) == 1:
        status_label = "duplicate"
    elif rejection_reasons:
        status_label = "rejected"
    else:
        status_label = "cleaned"
        if pk_val is not None:
            seen_pks.add(str(pk_val))
        for uniq_col in spec.unique_columns:
            u_val = cleaned_row.get(uniq_col)
            if u_val is not None:
                seen_uniques[uniq_col].add(str(u_val))

    return {
        "row_number": row_number,
        "status": status_label,
        "target_record_id": str(pk_val) if pk_val is not None else None,
        "cleaned_row": cleaned_row,
        "rejection_reasons": rejection_reasons,
        "clean_notices": clean_notices,
        "transformations": transformations,
        "issue_types": issue_types,
        "has_fk_error": has_fk_error,
    }


def _to_json_safe(row: dict[str, Any]) -> dict[str, Any]:
    """Convert Decimal, date, and datetime values into JSON-serializable types."""
    safe: dict[str, Any] = {}
    for key, val in row.items():
        if isinstance(val, Decimal):
            safe[key] = float(val)
        elif isinstance(val, datetime):
            safe[key] = val.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(val, date):
            safe[key] = val.isoformat()
        else:
            safe[key] = val
    return safe


def _compute_iqr_outliers(
    samples_by_col: dict[str, list[tuple[int, str | None, float]]]
) -> tuple[int, list[OutlierNotice]]:
    """Detect statistical outliers per numeric column via Tukey IQR (with Z-score fallback)."""
    total_outliers = 0
    notices: list[OutlierNotice] = []
    for col_name, entries in samples_by_col.items():
        if len(entries) < 10:
            continue
        arr = np.array([item[2] for item in entries], dtype=float)
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = float(q3 - q1)
        if iqr > 0 and not math.isnan(iqr):
            lower = float(q1 - 1.5 * iqr)
            upper = float(q3 + 1.5 * iqr)
            method = "IQR"
        else:
            mean = float(np.mean(arr))
            std = float(np.std(arr))
            if std <= 0 or math.isnan(std):
                continue
            lower = float(mean - 3.0 * std)
            upper = float(mean + 3.0 * std)
            method = "Z-score"

        for row_num, rec_id, val in entries:
            if val < lower or val > upper:
                total_outliers += 1
                if len(notices) < 50:
                    notices.append(
                        OutlierNotice(
                            row_number=row_num,
                            record_id=rec_id,
                            column=col_name,
                            value=round(val, 4),
                            lower_bound=round(lower, 4),
                            upper_bound=round(upper, 4),
                            method=method,
                        )
                    )
    return total_outliers, notices


def _assert_dataset_and_row_branch_scope(
    spec: DatasetSpec,
    cleaned_row: dict[str, Any] | None,
    row_number: int,
    allowed_branch_ids: list[str] | None,
) -> None:
    """Reject uploads/validations targeting branches outside the user's scope."""
    if allowed_branch_ids is None:
        return
    if spec.name == "products":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: branch-scoped users cannot upload or modify the shared products catalog.",
        )
    if cleaned_row is None:
        return
    raw_branch = cleaned_row.get("branch_id")
    if raw_branch is not None and str(raw_branch).strip():
        branch_val = str(raw_branch).strip()
        if branch_val not in allowed_branch_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied at row {row_number}: branch_id '{branch_val}' "
                    f"is outside your assigned branch scope ({', '.join(allowed_branch_ids)})."
                ),
            )


def _batch_branch_ids(db: Session, batch: UploadBatch) -> set[str]:
    """Return distinct branch_ids referenced by records in an upload batch."""
    if batch.entity_type == "products":
        return set()
    branch_ids: set[str] = set()
    stmt = select(
        UploadBatchRecord.cleaned_payload,
        UploadBatchRecord.original_payload,
    ).where(UploadBatchRecord.batch_id == batch.batch_id)
    for cleaned_payload, original_payload in db.execute(stmt).yield_per(1000):
        payload = cleaned_payload if isinstance(cleaned_payload, dict) else original_payload
        if isinstance(payload, dict):
            raw_branch = payload.get("branch_id")
            if raw_branch is not None and str(raw_branch).strip():
                branch_ids.add(str(raw_branch).strip())
    return branch_ids


def _assert_batch_in_scope(
    db: Session,
    batch: UploadBatch,
    allowed_branch_ids: list[str] | None,
) -> None:
    """Verify that every record in an upload batch belongs to allowed_branch_ids."""
    if allowed_branch_ids is None:
        return
    allowed_set = set(allowed_branch_ids)
    batch_branches = _batch_branch_ids(db, batch)
    if not batch_branches or not batch_branches.issubset(allowed_set):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Access denied: upload batch '{batch.batch_id}' is outside your "
                f"assigned branch scope ({', '.join(allowed_branch_ids)})."
            ),
        )


def validate_csv(
    *,
    db: Session,
    dataset_type: str,
    upload_file: UploadFile | None = None,
    upload_id: str | None = None,
    column_mapping: dict[str, str] | None = None,
    allowed_branch_ids: list[str] | None = None,
) -> ValidationResponse:
    """Validate CSV structure, types, dates, casing, duplicates, FKs, and outliers."""
    spec = _require_dataset_spec(dataset_type)
    _assert_dataset_and_row_branch_scope(spec, None, 0, allowed_branch_ids)

    if upload_file is not None:
        resolved_upload_id, csv_path, filename, _ = _stage_upload_file(upload_file)
    elif upload_id is not None:
        resolved_upload_id = upload_id.strip().lower()
        csv_path, filename, _ = _resolve_staged_upload(resolved_upload_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'file' or 'upload_id' must be provided.",
        )

    encoding, headers = _detect_encoding_and_headers(csv_path)
    applied_mapping, missing_required, unmapped = _suggest_column_mapping(
        headers, spec, column_mapping
    )

    if missing_required:
        return ValidationResponse(
            upload_id=resolved_upload_id,
            dataset_type=spec.name,
            filename=filename,
            is_schema_valid=False,
            missing_required_columns=missing_required,
            unmapped_columns=unmapped,
            applied_mapping=applied_mapping,
            total_rows=0,
            valid_rows=0,
            cleanable_rows=0,
            invalid_rows=0,
            duplicate_rows=0,
            fk_error_rows=0,
            outlier_count=0,
            issue_counts_by_type={"missing_required_column": len(missing_required)},
            proposed_cleaning_actions=[],
            sample_issues=[
                IssueDetail(
                    row_number=0,
                    column=col,
                    issue_type="missing_required_column",
                    message=f"Required column '{col}' is missing from CSV header.",
                )
                for col in missing_required
            ],
            sample_outliers=[],
            can_import_with_cleaning=False,
        )

    # Validation simulates all safe normalizations without modifying the file
    sim_rules = CleaningRules(
        trim_whitespace=True,
        normalize_casing=True,
        parse_flexible_dates=True,
        strip_currency_symbols=True,
        recalculate_derived_totals=False,
        skip_duplicates=True,
        reject_invalid_rows=True,
    )

    existing_pks, existing_uniques, fk_sets = _load_reference_sets(db, spec)
    seen_pks: set[str] = set()
    seen_uniques: dict[str, set[str]] = {c: set() for c in spec.unique_columns}

    total_rows = 0
    valid_rows = 0
    cleanable_rows = 0
    invalid_rows = 0
    duplicate_rows = 0
    fk_error_rows = 0
    issue_counts: Counter[str] = Counter()
    clean_action_counts: Counter[str] = Counter()
    clean_action_examples: dict[str, list[str]] = {}
    sample_issues: list[IssueDetail] = []
    outlier_cols = [c.name for c in spec.columns if c.check_outliers]
    outlier_buffers: dict[str, list[tuple[int, str | None, float]]] = {
        c: [] for c in outlier_cols
    }

    with pd.read_csv(
        csv_path,
        chunksize=CHUNK_SIZE,
        dtype=str,
        keep_default_na=False,
        encoding=encoding,
    ) as reader:
        row_number = 0
        for chunk in reader:
            chunk.columns = [str(c).strip().lstrip("\ufeff") for c in chunk.columns]
            for raw_row in chunk.to_dict(orient="records"):
                row_number += 1
                total_rows += 1
                res = _evaluate_row(
                    raw_row=raw_row,
                    row_number=row_number,
                    spec=spec,
                    column_mapping=applied_mapping,
                    rules=sim_rules,
                    fk_sets=fk_sets,
                    seen_pks=seen_pks,
                    existing_pks=existing_pks,
                    seen_uniques=seen_uniques,
                    existing_uniques=existing_uniques,
                )
                _assert_dataset_and_row_branch_scope(
                    spec, res["cleaned_row"], row_number, allowed_branch_ids
                )

                # Track cleanable transformations detected on this row
                row_notice_types: set[str] = set()
                for notice_type, notice_msg in res["clean_notices"]:
                    row_notice_types.add(notice_type)
                    clean_action_examples.setdefault(notice_type, [])
                    if len(clean_action_examples[notice_type]) < 3:
                        clean_action_examples[notice_type].append(notice_msg)
                for nt in row_notice_types:
                    clean_action_counts[nt] += 1
                    issue_counts[nt] += 1

                if res["status"] == "cleaned":
                    if row_notice_types:
                        cleanable_rows += 1
                    else:
                        valid_rows += 1
                    # Buffer outlier-eligible numeric columns for non-destructive IQR scan
                    cleaned = res["cleaned_row"]
                    for col_name in outlier_cols:
                        num_val = cleaned.get(col_name)
                        if num_val is not None:
                            outlier_buffers[col_name].append(
                                (row_number, res["target_record_id"], float(num_val))
                            )
                elif res["status"] == "duplicate":
                    duplicate_rows += 1
                    issue_counts["duplicate"] += 1
                    if len(sample_issues) < 100:
                        sample_issues.append(
                            IssueDetail(
                                row_number=row_number,
                                column=spec.primary_key,
                                issue_type="duplicate",
                                message=res["rejection_reasons"][0],
                                raw_value=res["target_record_id"],
                            )
                        )
                else:
                    invalid_rows += 1
                    if res["has_fk_error"]:
                        fk_error_rows += 1
                    for itype in set(res["issue_types"]):
                        issue_counts[itype] += 1
                    if len(sample_issues) < 100:
                        for reason in res["rejection_reasons"]:
                            if len(sample_issues) >= 100:
                                break
                            sample_issues.append(
                                IssueDetail(
                                    row_number=row_number,
                                    issue_type=res["issue_types"][0]
                                    if res["issue_types"]
                                    else "validation_error",
                                    message=reason,
                                )
                            )

    outlier_count, sample_outliers = _compute_iqr_outliers(outlier_buffers)

    proposed_actions: list[ProposedCleaningAction] = []
    action_catalog = [
        (
            "trim_whitespace",
            "whitespace",
            "Trim Leading & Trailing Whitespace",
            "Strip extra spaces around text, IDs, and categorical values.",
        ),
        (
            "normalize_casing",
            "inconsistent_casing",
            "Normalize Category & Enum Casing",
            "Standardize inconsistent casing (e.g. 'dairy & eggs' -> 'Dairy & Eggs').",
        ),
        (
            "parse_flexible_dates",
            "non_iso_date",
            "Convert Non-ISO Dates to Standard ISO-8601",
            "Parse valid DD-MM-YYYY / DD/MM/YYYY dates into YYYY-MM-DD format.",
        ),
        (
            "strip_currency_symbols",
            "dirty_numeric_formatting",
            "Strip Currency Symbols & Thousands Commas",
            "Clean formatted numbers like '₹1,250.00' into numeric decimals.",
        ),
        (
            "normalize_casing",
            "slash_sample_option",
            "Resolve '/' Multi-Option Sample Values",
            "Select the primary valid value from '/' separated options (e.g. 'UPI/Card/Cash' -> 'UPI').",
        ),
    ]
    for rule_key, issue_key, title, desc in action_catalog:
        affected = clean_action_counts.get(issue_key, 0)
        if affected > 0:
            proposed_actions.append(
                ProposedCleaningAction(
                    rule_key=rule_key,
                    title=title,
                    description=desc,
                    affected_rows=affected,
                    sample_examples=clean_action_examples.get(issue_key, []),
                    recommended=True,
                )
            )
    if duplicate_rows > 0:
        proposed_actions.append(
            ProposedCleaningAction(
                rule_key="skip_duplicates",
                title="Skip Duplicate Records",
                description="Skip duplicate primary/unique keys and log them in batch audit.",
                affected_rows=duplicate_rows,
                recommended=True,
            )
        )
    if invalid_rows > 0:
        proposed_actions.append(
            ProposedCleaningAction(
                rule_key="reject_invalid_rows",
                title="Quarantine Unrecoverable Rows",
                description="Reject rows with bad dates, missing required fields, type errors, or invalid FKs while importing valid rows.",
                affected_rows=invalid_rows,
                recommended=True,
            )
        )

    return ValidationResponse(
        upload_id=resolved_upload_id,
        dataset_type=spec.name,
        filename=filename,
        is_schema_valid=True,
        missing_required_columns=[],
        unmapped_columns=unmapped,
        applied_mapping=applied_mapping,
        total_rows=total_rows,
        valid_rows=valid_rows,
        cleanable_rows=cleanable_rows,
        invalid_rows=invalid_rows,
        duplicate_rows=duplicate_rows,
        fk_error_rows=fk_error_rows,
        outlier_count=outlier_count,
        issue_counts_by_type=dict(issue_counts),
        proposed_cleaning_actions=proposed_actions,
        sample_issues=sample_issues,
        sample_outliers=sample_outliers,
        can_import_with_cleaning=(valid_rows + cleanable_rows) > 0,
    )


def import_csv(
    *,
    db: Session,
    dataset_type: str,
    upload_file: UploadFile | None = None,
    upload_id: str | None = None,
    column_mapping: dict[str, str] | None = None,
    cleaning_rules: CleaningRules | None = None,
    uploaded_by: str | None = "system",
    allowed_branch_ids: list[str] | None = None,
) -> ImportResponse:
    """Execute user-approved cleaning and import valid rows inside one atomic transaction."""
    spec = _require_dataset_spec(dataset_type)
    _assert_dataset_and_row_branch_scope(spec, None, 0, allowed_branch_ids)
    rules = cleaning_rules or CleaningRules()

    transient_temp_path: Path | None = None
    staged_id_to_cleanup: str | None = None

    if upload_file is not None:
        filename = Path(upload_file.filename or "upload.csv").name
        if not filename.lower().endswith(".csv"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only .csv files are supported.",
            )
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".csv", delete=False
        ) as tmp:
            transient_temp_path = Path(tmp.name)
        size_bytes = _save_upload_file_to_path(upload_file, transient_temp_path)
        csv_path = transient_temp_path
    elif upload_id is not None:
        staged_id_to_cleanup = upload_id.strip().lower()
        csv_path, filename, size_bytes = _resolve_staged_upload(staged_id_to_cleanup)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'file' or 'upload_id' must be provided.",
        )

    try:
        encoding, headers = _detect_encoding_and_headers(csv_path)
        applied_mapping, missing_required, _ = _suggest_column_mapping(
            headers, spec, column_mapping
        )
        if missing_required:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Missing required columns for "
                    f"'{spec.name}': {', '.join(missing_required)}"
                ),
            )

        existing_pks, existing_uniques, fk_sets = _load_reference_sets(db, spec)
        seen_pks: set[str] = set()
        seen_uniques: dict[str, set[str]] = {c: set() for c in spec.unique_columns}

        batch_id = str(uuid.uuid4())
        created_at = _utcnow()
        error_counts: Counter[str] = Counter()
        total_rows = 0
        cleaned_rows = 0
        inserted_rows = 0
        rejected_rows = 0
        duplicate_rows = 0

        # Begin single atomic transaction for batch header, target rows, and audit log
        batch = UploadBatch(
            batch_id=batch_id,
            entity_type=spec.name,
            filename=filename,
            file_size_bytes=size_bytes,
            status="processing",
            total_rows=0,
            cleaned_rows=0,
            inserted_rows=0,
            rejected_rows=0,
            duplicate_rows=0,
            error_summary={},
            uploaded_by=uploaded_by,
            created_at=created_at,
        )
        db.add(batch)
        db.flush()

        with pd.read_csv(
            csv_path,
            chunksize=CHUNK_SIZE,
            dtype=str,
            keep_default_na=False,
            encoding=encoding,
        ) as reader:
            row_number = 0
            for chunk in reader:
                chunk.columns = [str(c).strip().lstrip("\ufeff") for c in chunk.columns]
                target_inserts: list[dict[str, Any]] = []
                audit_inserts: list[dict[str, Any]] = []

                for raw_row in chunk.to_dict(orient="records"):
                    row_number += 1
                    total_rows += 1
                    res = _evaluate_row(
                        raw_row=raw_row,
                        row_number=row_number,
                        spec=spec,
                        column_mapping=applied_mapping,
                        rules=rules,
                        fk_sets=fk_sets,
                        seen_pks=seen_pks,
                        existing_pks=existing_pks,
                        seen_uniques=seen_uniques,
                        existing_uniques=existing_uniques,
                    )
                    _assert_dataset_and_row_branch_scope(
                        spec, res["cleaned_row"], row_number, allowed_branch_ids
                    )

                    if res["status"] == "cleaned":
                        cleaned_rows += 1
                        inserted_rows += 1
                        row_to_insert = dict(res["cleaned_row"])
                        row_to_insert["upload_batch_id"] = batch_id
                        target_inserts.append(row_to_insert)
                        audit_inserts.append(
                            {
                                "batch_id": batch_id,
                                "row_number": row_number,
                                "record_status": "cleaned",
                                "target_record_id": res["target_record_id"],
                                "original_payload": raw_row,
                                "cleaned_payload": _to_json_safe(res["cleaned_row"]),
                                "rejection_reasons": None,
                                "transformations_applied": res["transformations"] or None,
                            }
                        )
                    elif res["status"] == "duplicate":
                        if not rules.skip_duplicates:
                            raise HTTPException(
                                status_code=status.HTTP_409_CONFLICT,
                                detail=(
                                    f"Duplicate detected at row {row_number}: "
                                    f"{res['rejection_reasons'][0]}"
                                ),
                            )
                        duplicate_rows += 1
                        error_counts["duplicate"] += 1
                        audit_inserts.append(
                            {
                                "batch_id": batch_id,
                                "row_number": row_number,
                                "record_status": "duplicate",
                                "target_record_id": res["target_record_id"],
                                "original_payload": raw_row,
                                "cleaned_payload": None,
                                "rejection_reasons": res["rejection_reasons"],
                                "transformations_applied": None,
                            }
                        )
                    else:
                        if not rules.reject_invalid_rows:
                            raise HTTPException(
                                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail=(
                                    f"Validation failed at row {row_number}: "
                                    + "; ".join(res["rejection_reasons"])
                                ),
                            )
                        rejected_rows += 1
                        for itype in set(res["issue_types"]):
                            error_counts[itype] += 1
                        audit_inserts.append(
                            {
                                "batch_id": batch_id,
                                "row_number": row_number,
                                "record_status": "rejected",
                                "target_record_id": res["target_record_id"],
                                "original_payload": raw_row,
                                "cleaned_payload": None,
                                "rejection_reasons": res["rejection_reasons"],
                                "transformations_applied": None,
                            }
                        )

                if target_inserts:
                    db.execute(insert(spec.model), target_inserts)
                if audit_inserts:
                    db.execute(insert(UploadBatchRecord), audit_inserts)

        if total_rows == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file contains headers only and zero data rows.",
            )

        completed_at = _utcnow()
        final_status = (
            "completed"
            if rejected_rows == 0 and duplicate_rows == 0
            else "completed_with_errors"
        )
        batch.total_rows = total_rows
        batch.cleaned_rows = cleaned_rows
        batch.inserted_rows = inserted_rows
        batch.rejected_rows = rejected_rows
        batch.duplicate_rows = duplicate_rows
        batch.error_summary = dict(error_counts)
        batch.status = final_status
        batch.completed_at = completed_at

        db.commit()

        if staged_id_to_cleanup is not None:
            _cleanup_staged_upload(staged_id_to_cleanup)

        return ImportResponse(
            batch_id=batch_id,
            dataset_type=spec.name,
            filename=filename,
            status=final_status,
            total_rows=total_rows,
            cleaned_rows=cleaned_rows,
            inserted_rows=inserted_rows,
            rejected_rows=rejected_rows,
            duplicate_rows=duplicate_rows,
            error_summary=dict(error_counts),
            created_at=created_at,
            completed_at=completed_at,
        )
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Database integrity error during batch import")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Import rolled back due to database constraint error: {exc.orig}",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error during batch import")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Import rolled back due to database error: {exc}",
        ) from exc
    finally:
        if transient_temp_path is not None:
            transient_temp_path.unlink(missing_ok=True)


def _batch_to_summary(batch: UploadBatch) -> UploadBatchSummary:
    return UploadBatchSummary(
        batch_id=batch.batch_id,
        entity_type=batch.entity_type,
        filename=batch.filename,
        file_size_bytes=batch.file_size_bytes,
        status=batch.status,
        total_rows=batch.total_rows,
        cleaned_rows=batch.cleaned_rows,
        inserted_rows=batch.inserted_rows,
        rejected_rows=batch.rejected_rows,
        duplicate_rows=batch.duplicate_rows,
        error_summary=batch.error_summary,
        uploaded_by=batch.uploaded_by,
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


def get_upload_history(
    *,
    db: Session,
    dataset_type: str | None = None,
    batch_status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    allowed_branch_ids: list[str] | None = None,
    branch_id: str | None = None,
) -> UploadHistoryResponse:
    """Return paginated upload batch history ordered newest first."""
    base_stmt = select(UploadBatch)
    count_stmt = select(func.count(UploadBatch.batch_id))
    if dataset_type:
        _require_dataset_spec(dataset_type)
        normalized_type = dataset_type.strip().lower()
        base_stmt = base_stmt.where(UploadBatch.entity_type == normalized_type)
        count_stmt = count_stmt.where(UploadBatch.entity_type == normalized_type)
    if batch_status:
        normalized_status = batch_status.strip().lower()
        base_stmt = base_stmt.where(UploadBatch.status == normalized_status)
        count_stmt = count_stmt.where(UploadBatch.status == normalized_status)

    if allowed_branch_ids is None and branch_id is None:
        total = int(db.execute(count_stmt).scalar_one() or 0)
        page = (
            db.execute(
                base_stmt.order_by(UploadBatch.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return UploadHistoryResponse(
            items=[_batch_to_summary(b) for b in page],
            total=total,
            limit=limit,
            offset=offset,
        )

    all_batches = (
        db.execute(base_stmt.order_by(UploadBatch.created_at.desc())).scalars().all()
    )
    allowed_set = set(allowed_branch_ids) if allowed_branch_ids is not None else None
    filtered: list[UploadBatch] = []
    for b in all_batches:
        b_branches = _batch_branch_ids(db, b)
        if allowed_set is not None:
            if not b_branches or not b_branches.issubset(allowed_set):
                continue
        if branch_id is not None and branch_id not in b_branches:
            continue
        filtered.append(b)

    page = filtered[offset : offset + limit]
    return UploadHistoryResponse(
        items=[_batch_to_summary(b) for b in page],
        total=len(filtered),
        limit=limit,
        offset=offset,
    )


def get_upload_batch(
    db: Session,
    batch_id: str,
    allowed_branch_ids: list[str] | None = None,
) -> UploadBatchSummary:
    """Return summary metadata for a single upload batch."""
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload batch '{batch_id}' not found.",
        )
    _assert_batch_in_scope(db, batch, allowed_branch_ids)
    return _batch_to_summary(batch)


def get_batch_quality_report(
    *,
    db: Session,
    batch_id: str,
    record_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    allowed_branch_ids: list[str] | None = None,
) -> QualityReportResponse:
    """Return batch summary plus paginated original/cleaned/rejected row records."""
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload batch '{batch_id}' not found.",
        )
    _assert_batch_in_scope(db, batch, allowed_branch_ids)

    base_stmt = select(UploadBatchRecord).where(UploadBatchRecord.batch_id == batch_id)
    count_stmt = select(func.count(UploadBatchRecord.record_id)).where(
        UploadBatchRecord.batch_id == batch_id
    )
    if record_status:
        normalized_status = record_status.strip().lower()
        if normalized_status not in ("cleaned", "rejected", "duplicate"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="record_status must be one of: cleaned, rejected, duplicate.",
            )
        base_stmt = base_stmt.where(
            UploadBatchRecord.record_status == normalized_status
        )
        count_stmt = count_stmt.where(
            UploadBatchRecord.record_status == normalized_status
        )

    total_matching = int(db.execute(count_stmt).scalar_one() or 0)
    page = (
        db.execute(
            base_stmt.order_by(UploadBatchRecord.row_number.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )

    return QualityReportResponse(
        batch=_batch_to_summary(batch),
        records=[
            BatchRecordAudit(
                record_id=rec.record_id,
                row_number=rec.row_number,
                record_status=rec.record_status,
                target_record_id=rec.target_record_id,
                original_payload=rec.original_payload,
                cleaned_payload=rec.cleaned_payload,
                rejection_reasons=rec.rejection_reasons,
                transformations_applied=rec.transformations_applied,
            )
            for rec in page
        ],
        total_matching_records=total_matching,
        limit=limit,
        offset=offset,
    )


CHILD_FK_DEPENDENCIES: dict[str, list[tuple[type[Any], Any, str]]] = {
    "branches": [
        (SaleItem, SaleItem.branch_id, "sale_items"),
        (Sale, Sale.branch_id, "sales"),
        (Inventory, Inventory.branch_id, "inventory"),
        (Wastage, Wastage.branch_id, "wastage"),
        (Complaint, Complaint.branch_id, "complaints"),
        (Replacement, Replacement.branch_id, "replacements"),
        (User, User.assigned_branch_id, "users"),
    ],
    "products": [
        (SaleItem, SaleItem.product_id, "sale_items"),
        (Inventory, Inventory.product_id, "inventory"),
        (Wastage, Wastage.product_id, "wastage"),
        (Complaint, Complaint.product_id, "complaints"),
        (Replacement, Replacement.product_id, "replacements"),
    ],
    "sales": [
        (SaleItem, SaleItem.sale_id, "sale_items"),
        (Complaint, Complaint.sale_id, "complaints"),
        (Replacement, Replacement.sale_id, "replacements"),
    ],
    "complaints": [
        (Replacement, Replacement.complaint_id, "replacements"),
    ],
}

SAFE_DELETE_ORDER: tuple[type[Any], ...] = (
    Replacement,
    Complaint,
    Wastage,
    Inventory,
    SaleItem,
    Sale,
    Product,
    Branch,
)


def _find_external_fk_conflicts(
    db: Session,
    *,
    entity_type: str,
    batch_id: str,
    parent_ids: list[str],
) -> list[str]:
    """Detect child rows in OTHER batches (or unbatched) referencing parent_ids."""
    deps = CHILD_FK_DEPENDENCIES.get(entity_type, [])
    if not deps or not parent_ids:
        return []

    conflict_summaries: list[str] = []
    for child_model, fk_col, child_name in deps:
        batch_counts: Counter[str] = Counter()
        for idx in range(0, len(parent_ids), 500):
            id_slice = parent_ids[idx : idx + 500]
            if hasattr(child_model, "upload_batch_id"):
                rows = db.execute(
                    select(child_model.upload_batch_id, func.count())
                    .where(
                        fk_col.in_(id_slice),
                        or_(
                            child_model.upload_batch_id.is_(None),
                            child_model.upload_batch_id != batch_id,
                        ),
                    )
                    .group_by(child_model.upload_batch_id)
                ).all()
                for dep_batch_id, cnt in rows:
                    label = str(dep_batch_id) if dep_batch_id else "unbatched"
                    batch_counts[label] += int(cnt or 0)
            else:
                cnt = int(
                    db.execute(
                        select(func.count())
                        .select_from(child_model)
                        .where(fk_col.in_(id_slice))
                    ).scalar_one()
                    or 0
                )
                if cnt > 0:
                    batch_counts["user_assignments"] += cnt

        if batch_counts:
            parts = ", ".join(
                f"batch {b}: {c} rows" if b not in ("unbatched", "user_assignments") else f"{b}: {c} rows"
                for b, c in sorted(batch_counts.items())
            )
            conflict_summaries.append(f"{child_name} ({parts})")

    return conflict_summaries


def rollback_upload_batch(
    db: Session,
    batch_id: str,
    allowed_branch_ids: list[str] | None = None,
) -> RollbackResponse:
    """Atomically delete ONLY domain rows inserted by this batch without affecting unrelated data."""
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload batch '{batch_id}' not found.",
        )
    _assert_batch_in_scope(db, batch, allowed_branch_ids)
    if batch.status == "rolled_back":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Upload batch '{batch_id}' has already been rolled back.",
        )

    spec = _require_dataset_spec(batch.entity_type)
    previous_status = batch.status

    try:
        pk_col = getattr(spec.model, spec.primary_key)
        stamped_ids = [
            str(row[0])
            for row in db.execute(
                select(pk_col).where(spec.model.upload_batch_id == batch_id)
            ).all()
            if row[0] is not None
        ]
        audit_ids = [
            str(row[0])
            for row in db.execute(
                select(UploadBatchRecord.target_record_id).where(
                    UploadBatchRecord.batch_id == batch_id,
                    UploadBatchRecord.record_status == "cleaned",
                    UploadBatchRecord.target_record_id.is_not(None),
                )
            ).all()
            if row[0] is not None
        ]
        target_ids = list(dict.fromkeys([*stamped_ids, *audit_ids]))

        conflicts = _find_external_fk_conflicts(
            db,
            entity_type=spec.name,
            batch_id=batch_id,
            parent_ids=target_ids,
        )
        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot roll back {spec.name} batch '{batch_id}' because dependent "
                    f"records from other batches reference its rows: {'; '.join(conflicts)}. "
                    f"Roll back dependent batches first."
                ),
            )

        deleted_rows = 0
        # 1. Delete all rows stamped with this batch_id in child-to-parent FK order
        for domain_model in SAFE_DELETE_ORDER:
            res = db.execute(
                delete(domain_model).where(domain_model.upload_batch_id == batch_id)
            )
            deleted_rows += int(res.rowcount or 0)

        # 2. Fallback for any legacy pre-migration rows in spec.model with upload_batch_id IS NULL
        unstamped_ids = [tid for tid in target_ids if tid not in set(stamped_ids)]
        for idx in range(0, len(unstamped_ids), 500):
            id_slice = unstamped_ids[idx : idx + 500]
            res = db.execute(
                delete(spec.model).where(
                    pk_col.in_(id_slice),
                    spec.model.upload_batch_id.is_(None),
                )
            )
            deleted_rows += int(res.rowcount or 0)

        batch.status = "rolled_back"
        batch.completed_at = _utcnow()
        summary = dict(batch.error_summary or {})
        summary["rolled_back_rows"] = deleted_rows
        summary["rolled_back_at"] = batch.completed_at.isoformat()
        batch.error_summary = summary

        db.commit()
        return RollbackResponse(
            batch_id=batch.batch_id,
            entity_type=batch.entity_type,
            previous_status=previous_status,
            new_status="rolled_back",
            deleted_rows=deleted_rows,
            message=f"Rolled back {deleted_rows} records inserted by batch '{batch_id}'.",
        )
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot roll back batch '{batch_id}' because dependent child records "
                f"reference its rows. Roll back dependent batches first. ({exc.orig})"
            ),
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Rollback failed due to database error: {exc}",
        ) from exc
