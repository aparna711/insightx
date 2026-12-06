"""Pytest suite for Stage 7 authentication, JWT verification, and branch-level RBAC."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import Branch, Complaint, Product, Sale, SaleItem, User, Wastage
from app.schemas.ai import PlanFilters, StructuredQueryPlan
from app.services import ai_analyst_service


@pytest.fixture()
def auth_client(tmp_path: Path):
    """Create isolated SQLite DB and FastAPI TestClient without auth overrides."""
    db_path = tmp_path / "test_auth.db"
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
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def _seed_multi_branch_data(SessionLocal) -> None:
    """Seed 3 branches (2 in West, 1 in South) and distinct sales/wastage data."""
    with SessionLocal() as db:
        db.add_all(
            [
                Branch(
                    branch_id="BR001",
                    branch_name="InsightX Andheri West",
                    city="Mumbai",
                    region="West",
                    store_format="Hypermarket",
                    floor_area_sqft=18000,
                    opening_date=date(2022, 1, 10),
                    manager_name="Aarav Mehta",
                    is_active=True,
                ),
                Branch(
                    branch_id="BR002",
                    branch_name="InsightX Indiranagar",
                    city="Bengaluru",
                    region="South",
                    store_format="Supermarket",
                    floor_area_sqft=12000,
                    opening_date=date(2022, 5, 15),
                    manager_name="Karthik Rao",
                    is_active=True,
                ),
                Branch(
                    branch_id="BR003",
                    branch_name="InsightX Koregaon Park",
                    city="Pune",
                    region="West",
                    store_format="Supermarket",
                    floor_area_sqft=11500,
                    opening_date=date(2023, 2, 1),
                    manager_name="Sneha Kulkarni",
                    is_active=True,
                ),
            ]
        )
        db.add(
            Product(
                product_id="PRD001",
                sku="SKU-001",
                product_name="Amul Taaza Milk 1L",
                category="Dairy & Eggs",
                sub_category="Milk",
                brand="Amul",
                unit_of_measure="litre",
                cost_price=Decimal("45.00"),
                selling_price=Decimal("55.00"),
                gst_rate=Decimal("0.00"),
                is_perishable=True,
                shelf_life_days=3,
            )
        )
        db.add_all(
            [
                Sale(
                    sale_id="SAL_BR1_1",
                    branch_id="BR001",
                    sale_timestamp=datetime(2025, 10, 5, 11, 0, 0),
                    payment_method="UPI",
                    customer_segment="Regular",
                    gross_amount=Decimal("1000.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("1000.00"),
                    total_items=1,
                ),
                Sale(
                    sale_id="SAL_BR1_2",
                    branch_id="BR001",
                    sale_timestamp=datetime(2025, 10, 6, 12, 0, 0),
                    payment_method="Card",
                    customer_segment="Regular",
                    gross_amount=Decimal("500.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("500.00"),
                    total_items=1,
                ),
                Sale(
                    sale_id="SAL_BR2_1",
                    branch_id="BR002",
                    sale_timestamp=datetime(2025, 10, 5, 14, 0, 0),
                    payment_method="UPI",
                    customer_segment="Loyalty",
                    gross_amount=Decimal("4000.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("4000.00"),
                    total_items=2,
                ),
                Sale(
                    sale_id="SAL_BR3_1",
                    branch_id="BR003",
                    sale_timestamp=datetime(2025, 10, 6, 16, 0, 0),
                    payment_method="Cash",
                    customer_segment="Walk-in",
                    gross_amount=Decimal("2000.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("2000.00"),
                    total_items=1,
                ),
            ]
        )
        db.add_all(
            [
                SaleItem(
                    sale_item_id="SIT_BR1_1",
                    sale_id="SAL_BR1_1",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_date=date(2025, 10, 5),
                    quantity=Decimal("10.000"),
                    unit_price=Decimal("100.00"),
                    unit_cost=Decimal("60.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("1000.00"),
                    cogs=Decimal("600.00"),
                ),
                SaleItem(
                    sale_item_id="SIT_BR1_2",
                    sale_id="SAL_BR1_2",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_date=date(2025, 10, 6),
                    quantity=Decimal("5.000"),
                    unit_price=Decimal("100.00"),
                    unit_cost=Decimal("60.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("500.00"),
                    cogs=Decimal("300.00"),
                ),
                SaleItem(
                    sale_item_id="SIT_BR2_1",
                    sale_id="SAL_BR2_1",
                    branch_id="BR002",
                    product_id="PRD001",
                    sale_date=date(2025, 10, 5),
                    quantity=Decimal("40.000"),
                    unit_price=Decimal("100.00"),
                    unit_cost=Decimal("60.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("4000.00"),
                    cogs=Decimal("2400.00"),
                ),
                SaleItem(
                    sale_item_id="SIT_BR3_1",
                    sale_id="SAL_BR3_1",
                    branch_id="BR003",
                    product_id="PRD001",
                    sale_date=date(2025, 10, 6),
                    quantity=Decimal("20.000"),
                    unit_price=Decimal("100.00"),
                    unit_cost=Decimal("60.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("2000.00"),
                    cogs=Decimal("1200.00"),
                ),
            ]
        )
        db.add_all(
            [
                Wastage(
                    wastage_id="WST_BR1",
                    branch_id="BR001",
                    product_id="PRD001",
                    wastage_date=date(2025, 10, 6),
                    quantity_wasted=Decimal("2.000"),
                    unit_cost=Decimal("45.00"),
                    wastage_value=Decimal("90.00"),
                    reason="Expired",
                ),
                Wastage(
                    wastage_id="WST_BR2",
                    branch_id="BR002",
                    product_id="PRD001",
                    wastage_date=date(2025, 10, 6),
                    quantity_wasted=Decimal("10.000"),
                    unit_cost=Decimal("45.00"),
                    wastage_value=Decimal("450.00"),
                    reason="Spoilage",
                ),
            ]
        )
        db.add(
            Complaint(
                complaint_id="CMP_BR2",
                branch_id="BR002",
                product_id="PRD001",
                sale_id="SAL_BR2_1",
                complaint_date=date(2025, 10, 6),
                issue_category="Quality Issue",
                severity="High",
                status="Open",
                channel="App",
                resolution_hours=Decimal("12.00"),
            )
        )
        db.commit()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_first_user_defaults_to_admin_login_and_jwt_validation(auth_client):
    client, SessionLocal = auth_client
    _seed_multi_branch_data(SessionLocal)

    # Public branch directory works before authentication for /signup dropdown
    branches_resp = client.get("/api/samples/branches")
    assert branches_resp.status_code == 200
    assert len(branches_resp.json()["branches"]) == 3

    # Protected routes reject unauthenticated requests
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/dashboard/kpis").status_code == 401
    assert client.get("/api/analytics/branch-performance").status_code == 401
    assert client.get("/api/statistics/descriptive").status_code == 401
    assert client.get("/api/ai/suggestions").status_code == 401
    assert client.get("/api/upload/history").status_code == 401

    # First user with omitted role defaults to admin
    signup_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Priya Nair",
            "email": "Priya.Nair@InsightX.in",
            "password": "StrongPassword123",
        },
    )
    assert signup_resp.status_code == 201
    body = signup_resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "priya.nair@insightx.in"
    assert body["user"]["role"] == "admin"
    assert body["user"]["branch_scope"]["scope_mode"] == "all"
    assert body["user"]["branch_scope"]["can_rollback"] is True
    assert "password_hash" not in body["user"]

    # Duplicate email returns 409
    dup_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Duplicate User",
            "email": "priya.nair@insightx.in",
            "password": "AnotherPassword1",
        },
    )
    assert dup_resp.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "priya.nair@insightx.in", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login returns fresh JWT
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "priya.nair@insightx.in", "password": "StrongPassword123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # /api/auth/me validates token and returns scope
    me_resp = client.get("/api/auth/me", headers=_auth_header(token))
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["role"] == "admin"
    assert me_resp.json()["branch_scope"]["scope_mode"] == "all"

    # Invalid JWT returns 401
    assert (
        client.get("/api/auth/me", headers=_auth_header("not.a.valid.jwt")).status_code
        == 401
    )

    # Expired JWT returns 401
    with SessionLocal() as db:
        admin_user = db.query(User).filter(User.email == "priya.nair@insightx.in").one()
        expired_payload = {
            "sub": admin_user.user_id,
            "email": admin_user.email,
            "role": admin_user.role,
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(minutes=5)).timestamp()),
        }
        expired_token = jwt.encode(
            expired_payload,
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
    assert (
        client.get("/api/auth/me", headers=_auth_header(expired_token)).status_code == 401
    )


def test_branch_manager_restricted_to_assigned_branch_across_all_routers(
    auth_client, monkeypatch
):
    client, SessionLocal = auth_client
    _seed_multi_branch_data(SessionLocal)

    # Branch manager without assigned_branch_id fails validation
    missing_branch = client.post(
        "/api/auth/signup",
        json={
            "full_name": "No Branch",
            "email": "nobranch@insightx.in",
            "password": "password123",
            "role": "branch_manager",
        },
    )
    assert missing_branch.status_code == 400

    # Branch manager with invalid branch_id fails validation
    unknown_branch = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Unknown Branch",
            "email": "unknown@insightx.in",
            "password": "password123",
            "role": "branch_manager",
            "assigned_branch_id": "BR999",
        },
    )
    assert unknown_branch.status_code == 400

    # Register Admin and Branch Manager (locked to BR001)
    admin_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Global Admin",
            "email": "admin@insightx.in",
            "password": "password123",
            "role": "admin",
        },
    )
    assert admin_resp.status_code == 201
    admin_token = admin_resp.json()["access_token"]

    bm_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Andheri Manager",
            "email": "br001.mgr@insightx.in",
            "password": "password123",
            "role": "branch_manager",
            "assigned_branch_id": "BR001",
        },
    )
    assert bm_resp.status_code == 201
    bm_body = bm_resp.json()
    assert bm_body["user"]["role"] == "branch_manager"
    assert bm_body["user"]["assigned_branch_id"] == "BR001"
    assert bm_body["user"]["branch_scope"]["scope_mode"] == "branch"
    bm_token = bm_body["access_token"]

    # Admin sees all branches (7500 total revenue across BR001+BR002+BR003)
    admin_kpis = client.get("/api/dashboard/kpis", headers=_auth_header(admin_token))
    assert admin_kpis.status_code == 200
    assert admin_kpis.json()["current_period"]["total_revenue"] == 7500.0

    # Branch Manager omitting branch_id is automatically scoped to BR001 (1500 revenue, 0 complaints)
    bm_kpis = client.get("/api/dashboard/kpis", headers=_auth_header(bm_token))
    assert bm_kpis.status_code == 200
    assert bm_kpis.json()["filters"]["branch_id"] == "BR001"
    assert bm_kpis.json()["current_period"]["total_revenue"] == 1500.0
    assert bm_kpis.json()["current_period"]["wastage_value"] == 90.0
    assert bm_kpis.json()["current_period"]["total_complaints"] == 0

    # Branch Manager querying own branch explicitly succeeds
    bm_own = client.get(
        "/api/analytics/branch-performance",
        params={"branch_id": "BR001"},
        headers=_auth_header(bm_token),
    )
    assert bm_own.status_code == 200
    assert [b["branch_id"] for b in bm_own.json()["branches"]] == ["BR001"]

    # Branch Manager querying another branch is rejected (403) across dashboard, analytics, stats, AI, upload
    assert (
        client.get(
            "/api/dashboard/kpis",
            params={"branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/analytics/branch-performance",
            params={"branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/analytics/explorer",
            params={"dataset": "sales", "branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/statistics/descriptive",
            params={"dataset": "sales", "branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/ai/ask",
            json={"question": "Show revenue", "branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/upload/history",
            params={"branch_id": "BR002"},
            headers=_auth_header(bm_token),
        ).status_code
        == 403
    )

    # AI Analyst: even if Gemini query plan tries to target BR002, backend forces BR001 scope
    monkeypatch.setattr(
        ai_analyst_service,
        "_generate_query_plan",
        lambda _req: StructuredQueryPlan(
            intent="query",
            base_table="sales",
            metrics=["net_revenue"],
            group_by="branch",
            filters=PlanFilters(branch_id="BR002", city="Bengaluru"),
            limit=10,
            chart_type="bar",
        ),
    )
    monkeypatch.setattr(
        ai_analyst_service,
        "_synthesize_answer",
        lambda **_kwargs: ("BR001 revenue is ₹1,500.00.", "Scoped to BR001.", []),
    )
    ai_resp = client.post(
        "/api/ai/ask",
        json={"question": "Compare revenue for BR002"},
        headers=_auth_header(bm_token),
    )
    assert ai_resp.status_code == 200
    ai_data = ai_resp.json()
    assert ai_data["validated_plan"]["filters"]["branch_id"] == "BR001"
    assert len(ai_data["verified_rows"]) == 1
    assert ai_data["verified_rows"][0]["branch_name"] == "InsightX Andheri West"
    assert ai_data["verified_rows"][0]["net_revenue"] == 1500.0

    # Upload: Branch Manager cannot upload rows belonging to BR002
    other_branch_csv = (
        "sale_id,branch_id,sale_timestamp,payment_method,customer_segment,gross_amount,discount_amount,net_amount,total_items\n"
        "SAL_NEW_2,BR002,2025-10-08 10:00:00,UPI,Regular,200.00,0.00,200.00,1\n"
    ).encode("utf-8")
    bad_upload = client.post(
        "/api/upload/import",
        data={"dataset_type": "sales"},
        files={"file": ("br2_sales.csv", other_branch_csv, "text/csv")},
        headers=_auth_header(bm_token),
    )
    assert bad_upload.status_code == 403

    # Upload: Admin uploads a BR002 batch, Branch Manager (BR001) cannot view or rollback it
    admin_upload = client.post(
        "/api/upload/import",
        data={"dataset_type": "sales"},
        files={"file": ("br2_sales.csv", other_branch_csv, "text/csv")},
        headers=_auth_header(admin_token),
    )
    assert admin_upload.status_code == 201
    br2_batch_id = admin_upload.json()["batch_id"]

    assert (
        client.get(
            f"/api/upload/{br2_batch_id}", headers=_auth_header(bm_token)
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/upload/{br2_batch_id}/rollback", headers=_auth_header(bm_token)
        ).status_code
        == 403
    )

    # Upload: Branch Manager (BR001) CAN import and rollback a BR001 batch
    own_branch_csv = (
        "sale_id,branch_id,sale_timestamp,payment_method,customer_segment,gross_amount,discount_amount,net_amount,total_items\n"
        "SAL_NEW_1,BR001,2025-10-08 10:00:00,UPI,Regular,350.00,0.00,350.00,1\n"
    ).encode("utf-8")
    own_upload = client.post(
        "/api/upload/import",
        data={"dataset_type": "sales"},
        files={"file": ("br1_sales.csv", own_branch_csv, "text/csv")},
        headers=_auth_header(bm_token),
    )
    assert own_upload.status_code == 201
    br1_batch_id = own_upload.json()["batch_id"]

    # History for Branch Manager only shows BR001 batch
    bm_hist = client.get("/api/upload/history", headers=_auth_header(bm_token))
    assert bm_hist.status_code == 200
    assert [b["batch_id"] for b in bm_hist.json()["items"]] == [br1_batch_id]

    own_rb = client.delete(
        f"/api/upload/{br1_batch_id}/rollback", headers=_auth_header(bm_token)
    )
    assert own_rb.status_code == 200


def test_analyst_read_only_and_regional_manager_scope(auth_client):
    client, SessionLocal = auth_client
    _seed_multi_branch_data(SessionLocal)

    admin_token = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Admin One",
            "email": "admin1@insightx.in",
            "password": "password123",
            "role": "admin",
        },
    ).json()["access_token"]

    analyst_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Data Analyst",
            "email": "analyst@insightx.in",
            "password": "password123",
            "role": "analyst",
        },
    )
    assert analyst_resp.status_code == 201
    analyst_token = analyst_resp.json()["access_token"]
    assert analyst_resp.json()["user"]["branch_scope"]["read_only"] is True
    assert analyst_resp.json()["user"]["branch_scope"]["can_rollback"] is False

    # Analyst can view all branches or filter any specific branch
    all_kpis = client.get("/api/dashboard/kpis", headers=_auth_header(analyst_token))
    assert all_kpis.status_code == 200
    assert all_kpis.json()["current_period"]["total_revenue"] == 7500.0

    br2_kpis = client.get(
        "/api/dashboard/kpis",
        params={"branch_id": "BR002"},
        headers=_auth_header(analyst_token),
    )
    assert br2_kpis.status_code == 200
    assert br2_kpis.json()["current_period"]["total_revenue"] == 4000.0

    # Admin creates a batch; Analyst can view history/quality-report but CANNOT upload or rollback
    csv_bytes = (
        "sale_id,branch_id,sale_timestamp,payment_method,customer_segment,gross_amount,discount_amount,net_amount,total_items\n"
        "SAL_ADM_1,BR002,2025-10-09 10:00:00,Card,Regular,500.00,0.00,500.00,1\n"
    ).encode("utf-8")
    adm_up = client.post(
        "/api/upload/import",
        data={"dataset_type": "sales"},
        files={"file": ("adm_sales.csv", csv_bytes, "text/csv")},
        headers=_auth_header(admin_token),
    )
    assert adm_up.status_code == 201
    batch_id = adm_up.json()["batch_id"]

    assert (
        client.get("/api/upload/history", headers=_auth_header(analyst_token)).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/upload/{batch_id}/rollback", headers=_auth_header(analyst_token)
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/upload/import",
            data={"dataset_type": "sales"},
            files={"file": ("adm_sales.csv", csv_bytes, "text/csv")},
            headers=_auth_header(analyst_token),
        ).status_code
        == 403
    )

    # Regional manager assigned to BR001 (West) sees BR001 + BR003 (1500 + 2000 = 3500) and is blocked on BR002 (South)
    reg_resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "West Regional Manager",
            "email": "west.rm@insightx.in",
            "password": "password123",
            "role": "regional_manager",
            "assigned_branch_id": "BR001",
        },
    )
    assert reg_resp.status_code == 201
    reg_token = reg_resp.json()["access_token"]
    assert set(reg_resp.json()["user"]["branch_scope"]["allowed_branch_ids"]) == {
        "BR001",
        "BR003",
    }

    reg_kpis = client.get("/api/dashboard/kpis", headers=_auth_header(reg_token))
    assert reg_kpis.status_code == 200
    assert reg_kpis.json()["current_period"]["total_revenue"] == 3500.0

    assert (
        client.get(
            "/api/dashboard/kpis",
            params={"branch_id": "BR003"},
            headers=_auth_header(reg_token),
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/dashboard/kpis",
            params={"branch_id": "BR002"},
            headers=_auth_header(reg_token),
        ).status_code
        == 403
    )
