"""Pytest integration tests for Stage 2 sample endpoints, CSV ingestion, validation, and rollback."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Branch, Product, Sale, SaleItem, UploadBatch, UploadBatchRecord

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_OUTPUT_DIR = PROJECT_ROOT / "sample_data_generator" / "output"


@pytest.fixture()
def test_client(tmp_path: Path):
    """Create an isolated SQLite database (with FK enforcement) and FastAPI TestClient."""
    db_path = tmp_path / "test_insightx.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )
    Base.metadata.create_all(bind=test_engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        auth_resp = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Upload Test Admin",
                "email": "upload.admin@insightx.in",
                "password": "password123",
                "role": "admin",
            },
        )
        assert auth_resp.status_code == 201
        client.headers.update(
            {"Authorization": f"Bearer {auth_resp.json()['access_token']}"}
        )
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_samples_list_download_and_zip(test_client):
    client, _ = test_client

    # 1. List samples & templates
    resp = client.get("/api/samples/list")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_datasets"] == 8
    names = [d["dataset_name"] for d in body["datasets"]]
    assert names == [
        "branches",
        "products",
        "sales",
        "sale_items",
        "inventory",
        "wastage",
        "complaints",
        "replacements",
    ]
    branches_meta = body["datasets"][0]
    assert branches_meta["sample_exists"] is True
    assert branches_meta["template_exists"] is True
    assert branches_meta["sample_row_count"] >= 12

    # 2. Download sample CSV & template CSV
    dl_sample = client.get("/api/samples/download/branches?kind=sample")
    assert dl_sample.status_code == 200
    assert "text/csv" in dl_sample.headers["content-type"]
    assert "branches.csv" in dl_sample.headers["content-disposition"]
    assert "branch_id,branch_name,city" in dl_sample.text

    dl_tpl = client.get("/api/samples/download/branches_template")
    assert dl_tpl.status_code == 200
    assert "branches_template.csv" in dl_tpl.headers["content-disposition"]
    assert len(dl_tpl.text.strip().splitlines()) == 1

    # 3. Unknown dataset returns 404
    assert client.get("/api/samples/download/nonexistent").status_code == 404

    # 4. Download ZIP archive
    dl_zip = client.get("/api/samples/download-zip")
    assert dl_zip.status_code == 200
    assert "application/zip" in dl_zip.headers["content-type"]
    with zipfile.ZipFile(io.BytesIO(dl_zip.content), "r") as zf:
        archive_names = set(zf.namelist())
        assert "samples/branches.csv" in archive_names
        assert "templates/branches_template.csv" in archive_names
        assert "samples/sale_items.csv" in archive_names


def test_preview_with_custom_headers_and_mapping_suggestion(test_client):
    client, _ = test_client
    csv_content = (
        "Branch ID,Branch Name,City,Region,Store Format,Area Sqft,Opened Date,Manager Name,Is Active\n"
        "BR101,InsightX Powai,Mumbai,West,Supermarket,12000,2023-01-15,Asha Nair,true\n"
        "BR102,InsightX Baner,Pune,West,Express,5500,2024-03-01,Rishi Rao,false\n"
    )
    resp = client.post(
        "/api/upload/preview",
        data={"dataset_type": "branches", "sample_limit": "5"},
        files={"file": ("custom_branches.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["upload_id"]) == 32
    assert data["total_rows"] == 2
    assert data["missing_required_columns"] == []
    assert data["suggested_mapping"]["Branch ID"] == "branch_id"
    assert data["inferred_types"]["Area Sqft"] == "integer"
    assert data["inferred_types"]["Opened Date"] == "date"
    assert data["inferred_types"]["Is Active"] == "boolean"

    # Non-CSV rejected
    bad_ext = client.post(
        "/api/upload/preview",
        data={"dataset_type": "branches"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400


def test_validate_detects_dirty_rows_fks_duplicates_and_outliers(test_client):
    client, _ = test_client

    # Seed one branch BR001 first
    branch_csv = (
        "branch_id,branch_name,city,region,store_format,area_sqft,opened_date,manager_name,is_active\n"
        "BR001,InsightX Andheri West,Mumbai,West,Hypermarket,18500,2021-04-12,Rohan Deshmukh,true\n"
    )
    seed_resp = client.post(
        "/api/upload/import",
        data={"dataset_type": "branches"},
        files={"file": ("branches.csv", branch_csv.encode("utf-8"), "text/csv")},
    )
    assert seed_resp.status_code == 201

    # Sales CSV with:
    # - 10 clean baseline rows (to establish IQR) + 1 extreme outlier (net_amount=99000)
    # - 1 cleanable row (casing "  upi " + non-ISO date "15-08-2025 14:20:00" + currency "₹1,200.00")
    # - 1 bad date ("2025-13-45 25:61:00")
    # - 1 invalid FK ("BR999")
    # - 1 duplicate ("SAL001")
    # - 1 missing required field (branch_id="")
    rows = [
        "sale_id,branch_id,sale_timestamp,payment_method,customer_segment,gross_amount,discount_amount,net_amount,total_items"
    ]
    for i in range(1, 11):
        rows.append(
            f"SAL{i:03d},BR001,2025-05-{i:02d} 11:00:00,UPI,Regular,500.00,25.00,475.00,2"
        )
    # Extreme outlier (valid types/FKs, flagged non-destructively)
    rows.append("SAL011,BR001,2025-05-12 18:30:00,Card,Bulk,100000.00,1000.00,99000.00,40")
    # Cleanable row
    rows.append('SAL012,BR001,15-08-2025 14:20:00,  upi ,Loyalty,"₹1,200.00",0.00,"₹1,200.00",3')
    # Bad date
    rows.append("SAL013,BR001,2025-13-45 25:61:00,UPI,Regular,300.00,0.00,300.00,1")
    # Invalid FK
    rows.append("SAL014,BR999,2025-05-14 10:00:00,Cash,Walk-in,200.00,0.00,200.00,1")
    # Duplicate
    rows.append("SAL001,BR001,2025-05-01 11:00:00,UPI,Regular,500.00,25.00,475.00,2")
    # Missing required branch_id
    rows.append("SAL015,,2025-05-15 10:00:00,UPI,Regular,250.00,0.00,250.00,1")

    sales_csv = "\n".join(rows) + "\n"
    val_resp = client.post(
        "/api/upload/validate",
        data={"dataset_type": "sales"},
        files={"file": ("dirty_sales.csv", sales_csv.encode("utf-8"), "text/csv")},
    )
    assert val_resp.status_code == 200
    report = val_resp.json()

    assert report["is_schema_valid"] is True
    assert report["total_rows"] == 16
    assert report["valid_rows"] == 11  # SAL001..SAL011
    assert report["cleanable_rows"] == 1  # SAL012
    assert report["duplicate_rows"] == 1  # duplicate SAL001
    assert report["invalid_rows"] == 3  # SAL013 (bad date), SAL014 (FK), SAL015 (missing)
    assert report["fk_error_rows"] == 1
    assert report["outlier_count"] >= 1
    assert any(o["record_id"] == "SAL011" for o in report["sample_outliers"])

    proposed_keys = {a["rule_key"] for a in report["proposed_cleaning_actions"]}
    assert {
        "trim_whitespace",
        "normalize_casing",
        "parse_flexible_dates",
        "strip_currency_symbols",
        "skip_duplicates",
        "reject_invalid_rows",
    }.issubset(proposed_keys)

    # Now import using the staged upload_id from /validate
    imp_resp = client.post(
        "/api/upload/import",
        data={
            "dataset_type": "sales",
            "upload_id": report["upload_id"],
            "cleaning_rules": json.dumps(
                {
                    "trim_whitespace": True,
                    "normalize_casing": True,
                    "parse_flexible_dates": True,
                    "strip_currency_symbols": True,
                    "skip_duplicates": True,
                    "reject_invalid_rows": True,
                }
            ),
            "uploaded_by": "qa_engineer",
        },
    )
    assert imp_resp.status_code == 201
    imp_data = imp_resp.json()
    assert imp_data["status"] == "completed_with_errors"
    assert imp_data["total_rows"] == 16
    assert imp_data["inserted_rows"] == 12  # 11 clean + 1 cleaned (including outlier preserved)
    assert imp_data["rejected_rows"] == 3
    assert imp_data["duplicate_rows"] == 1

    # Inspect quality report audit trail (cleaned vs rejected)
    batch_id = imp_data["batch_id"]
    qr_rejected = client.get(
        f"/api/upload/{batch_id}/quality-report",
        params={"record_status": "rejected"},
    )
    assert qr_rejected.status_code == 200
    rej_items = qr_rejected.json()["records"]
    assert len(rej_items) == 3
    assert all(r["cleaned_payload"] is None for r in rej_items)
    assert all(r["rejection_reasons"] for r in rej_items)

    qr_cleaned = client.get(
        f"/api/upload/{batch_id}/quality-report",
        params={"record_status": "cleaned"},
    )
    assert qr_cleaned.status_code == 200
    cleaned_sal012 = [
        r for r in qr_cleaned.json()["records"] if r["target_record_id"] == "SAL012"
    ][0]
    assert cleaned_sal012["original_payload"]["payment_method"] == "  upi "
    assert cleaned_sal012["cleaned_payload"]["payment_method"] == "UPI"
    assert cleaned_sal012["cleaned_payload"]["sale_timestamp"] == "2025-08-15 14:20:00"
    assert cleaned_sal012["cleaned_payload"]["net_amount"] == 1200.0
    assert len(cleaned_sal012["transformations_applied"]) >= 3


def test_atomic_failure_prevents_partial_import(test_client):
    client, SessionLocal = test_client

    dirty_branches = (
        "branch_id,branch_name,city,region,store_format,area_sqft,opened_date,manager_name,is_active\n"
        "BR201,InsightX Test 1,Mumbai,West,Supermarket,10000,2022-01-01,Mgr 1,true\n"
        "BR202,InsightX Test 2,Pune,West,Express,not_an_int,2022-02-01,Mgr 2,true\n"
    )
    # Strict mode: reject_invalid_rows=false must abort entire transaction with zero partial rows
    resp = client.post(
        "/api/upload/import",
        data={
            "dataset_type": "branches",
            "cleaning_rules": json.dumps({"reject_invalid_rows": False}),
        },
        files={"file": ("strict_fail.csv", dirty_branches.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 422

    with SessionLocal() as db:
        assert db.execute(select(Branch)).scalars().all() == []
        assert db.execute(select(UploadBatch)).scalars().all() == []
        assert db.execute(select(UploadBatchRecord)).scalars().all() == []


def test_rollback_deletes_only_batch_records_and_protects_fk_parents(test_client):
    client, SessionLocal = test_client

    batch_a_csv = (
        "branch_id,branch_name,city,region,store_format,area_sqft,opened_date,manager_name,is_active\n"
        "BR001,InsightX Andheri,Mumbai,West,Hypermarket,18000,2021-04-12,Rohan,true\n"
        "BR002,InsightX Bandra,Mumbai,West,Supermarket,11000,2022-01-18,Meera,true\n"
    )
    batch_b_csv = (
        "branch_id,branch_name,city,region,store_format,area_sqft,opened_date,manager_name,is_active\n"
        "BR003,InsightX Thane,Mumbai,West,Hypermarket,16000,2022-09-05,Vikram,true\n"
        "BR004,InsightX Koregaon,Pune,West,Supermarket,10400,2021-11-22,Sneha,true\n"
    )

    resp_a = client.post(
        "/api/upload/import",
        data={"dataset_type": "branches"},
        files={"file": ("batch_a.csv", batch_a_csv.encode("utf-8"), "text/csv")},
    )
    assert resp_a.status_code == 201
    batch_a_id = resp_a.json()["batch_id"]

    resp_b = client.post(
        "/api/upload/import",
        data={"dataset_type": "branches"},
        files={"file": ("batch_b.csv", batch_b_csv.encode("utf-8"), "text/csv")},
    )
    assert resp_b.status_code == 201
    batch_b_id = resp_b.json()["batch_id"]

    # Add a child sale referencing BR003
    sale_csv = (
        "sale_id,branch_id,sale_timestamp,payment_method,customer_segment,gross_amount,discount_amount,net_amount,total_items\n"
        "SAL500,BR003,2025-06-01 12:00:00,UPI,Regular,400.00,0.00,400.00,2\n"
    )
    resp_sale = client.post(
        "/api/upload/import",
        data={"dataset_type": "sales"},
        files={"file": ("sale.csv", sale_csv.encode("utf-8"), "text/csv")},
    )
    assert resp_sale.status_code == 201
    sale_batch_id = resp_sale.json()["batch_id"]

    # Attempting to roll back batch B while child sale exists must fail cleanly with 409
    blocked_rb = client.delete(f"/api/upload/{batch_b_id}/rollback")
    assert blocked_rb.status_code == 409

    # Roll back child sale batch first, then batch B
    assert client.delete(f"/api/upload/{sale_batch_id}/rollback").status_code == 200
    rb_b = client.delete(f"/api/upload/{batch_b_id}/rollback")
    assert rb_b.status_code == 200
    assert rb_b.json()["deleted_rows"] == 2
    assert rb_b.json()["new_status"] == "rolled_back"

    # Double rollback returns 409
    assert client.delete(f"/api/upload/{batch_b_id}/rollback").status_code == 409

    # Verify batch A's branches remain intact
    with SessionLocal() as db:
        remaining_ids = {b.branch_id for b in db.execute(select(Branch)).scalars().all()}
        assert remaining_ids == {"BR001", "BR002"}

    # Verify history & batch lookup
    hist = client.get("/api/upload/history", params={"limit": 10, "offset": 0})
    assert hist.status_code == 200
    assert hist.json()["total"] == 3

    single = client.get(f"/api/upload/{batch_a_id}")
    assert single.status_code == 200
    assert single.json()["inserted_rows"] == 2


def test_chunked_import_of_generated_sample_datasets(test_client):
    """End-to-end import of generated branches, products, sales, and ~9,500-row sale_items."""
    client, SessionLocal = test_client

    for name in ("branches", "products", "sales", "sale_items"):
        csv_path = SAMPLE_OUTPUT_DIR / f"{name}.csv"
        with csv_path.open("rb") as fh:
            resp = client.post(
                "/api/upload/import",
                data={"dataset_type": name},
                files={"file": (csv_path.name, fh, "text/csv")},
            )
        assert resp.status_code == 201, f"{name} failed: {resp.text}"
        body = resp.json()
        assert body["inserted_rows"] > 0

    with SessionLocal() as db:
        assert len(db.execute(select(Branch)).scalars().all()) == 12
        assert len(db.execute(select(Product)).scalars().all()) == 78
        # 4200 clean + 2 recoverable DQ rows (SAL900006 casing/whitespace, SAL900007 non-ISO date)
        assert len(db.execute(select(Sale)).scalars().all()) == 4202
        assert len(db.execute(select(SaleItem)).scalars().all()) == 9479
