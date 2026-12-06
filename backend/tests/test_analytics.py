"""Pytest suite for Stage 3 MySQL/SQLAlchemy BI analytics endpoints."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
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


@pytest.fixture()
def analytics_client(tmp_path: Path):
    """Create isolated SQLite database (with FK enforcement) and FastAPI TestClient."""
    db_path = tmp_path / "test_analytics.db"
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
                "full_name": "Analytics Test Admin",
                "email": "analytics.admin@insightx.in",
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


def _seed_sample_bi_data(SessionLocal) -> None:
    """Seed deterministic multi-branch, multi-period, multi-category supermarket data."""
    with SessionLocal() as db:
        db.add_all(
            [
                Branch(
                    branch_id="BR001",
                    branch_name="InsightX Andheri West",
                    city="Mumbai",
                    region="West",
                    store_format="Hypermarket",
                    floor_area_sqft=18500,
                    opening_date=date(2021, 4, 12),
                    manager_name="Rohan Deshmukh",
                    is_active=True,
                ),
                Branch(
                    branch_id="BR002",
                    branch_name="InsightX Indiranagar",
                    city="Bengaluru",
                    region="South",
                    store_format="Supermarket",
                    floor_area_sqft=12000,
                    opening_date=date(2022, 6, 1),
                    manager_name="Karthik Rao",
                    is_active=True,
                ),
            ]
        )
        db.add_all(
            [
                Product(
                    product_id="PRD001",
                    sku="SKU-001",
                    product_name="Amul Taaza Milk 1L",
                    category="Dairy & Eggs",
                    sub_category="Fresh Milk",
                    brand="Amul",
                    unit_of_measure="litre",
                    cost_price=Decimal("45.00"),
                    selling_price=Decimal("55.00"),
                    gst_rate=Decimal("0.00"),
                    is_perishable=True,
                    shelf_life_days=3,
                ),
                Product(
                    product_id="PRD002",
                    sku="SKU-002",
                    product_name="Aashirvaad Atta 5kg",
                    category="Staples & Grains",
                    sub_category="Flour",
                    brand="Aashirvaad",
                    unit_of_measure="pack",
                    cost_price=Decimal("200.00"),
                    selling_price=Decimal("250.00"),
                    gst_rate=Decimal("0.00"),
                    is_perishable=False,
                    shelf_life_days=120,
                ),
                Product(
                    product_id="PRD003",
                    sku="SKU-003",
                    product_name="Hybrid Tomatoes 1kg",
                    category="Fresh Produce",
                    sub_category="Vegetables",
                    brand="FarmFresh",
                    unit_of_measure="kg",
                    cost_price=Decimal("25.00"),
                    selling_price=Decimal("40.00"),
                    gst_rate=Decimal("0.00"),
                    is_perishable=True,
                    shelf_life_days=5,
                ),
            ]
        )

        # Previous period: 2025-05-01 .. 2025-05-10
        # SAL001 has basket-level discount of 100 across 2 items (net_amount=900, cogs=650)
        db.add_all(
            [
                Sale(
                    sale_id="SAL001",
                    branch_id="BR001",
                    sale_timestamp=datetime(2025, 5, 5, 10, 30, 0),
                    payment_method="UPI",
                    customer_segment="Loyalty",
                    gross_amount=Decimal("1000.00"),
                    discount_amount=Decimal("100.00"),
                    net_amount=Decimal("900.00"),
                    total_items=2,
                ),
                Sale(
                    sale_id="SAL002",
                    branch_id="BR002",
                    sale_timestamp=datetime(2025, 5, 8, 18, 15, 0),
                    payment_method="Card",
                    customer_segment="Regular",
                    gross_amount=Decimal("400.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("400.00"),
                    total_items=1,
                ),
                # Current period: 2025-05-11 .. 2025-05-20
                Sale(
                    sale_id="SAL003",
                    branch_id="BR001",
                    sale_timestamp=datetime(2025, 5, 12, 11, 0, 0),
                    payment_method="UPI",
                    customer_segment="Regular",
                    gross_amount=Decimal("1200.00"),
                    discount_amount=Decimal("200.00"),
                    net_amount=Decimal("1000.00"),
                    total_items=2,
                ),
                Sale(
                    sale_id="SAL004",
                    branch_id="BR002",
                    sale_timestamp=datetime(2025, 5, 16, 19, 45, 0),
                    payment_method="Cash",
                    customer_segment="Walk-in",
                    gross_amount=Decimal("3000.00"),
                    discount_amount=Decimal("0.00"),
                    net_amount=Decimal("3000.00"),
                    total_items=1,
                ),
            ]
        )

        db.add_all(
            [
                # SAL001 items (COGS = 400 + 250 = 650)
                SaleItem(
                    sale_item_id="SIT001",
                    sale_id="SAL001",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_date=date(2025, 5, 5),
                    quantity=Decimal("10.000"),
                    unit_price=Decimal("60.00"),
                    unit_cost=Decimal("40.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("600.00"),
                    cogs=Decimal("400.00"),
                ),
                SaleItem(
                    sale_item_id="SIT002",
                    sale_id="SAL001",
                    branch_id="BR001",
                    product_id="PRD002",
                    sale_date=date(2025, 5, 5),
                    quantity=Decimal("2.000"),
                    unit_price=Decimal("200.00"),
                    unit_cost=Decimal("125.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("400.00"),
                    cogs=Decimal("250.00"),
                ),
                # SAL002 item (COGS = 250)
                SaleItem(
                    sale_item_id="SIT003",
                    sale_id="SAL002",
                    branch_id="BR002",
                    product_id="PRD003",
                    sale_date=date(2025, 5, 8),
                    quantity=Decimal("10.000"),
                    unit_price=Decimal("40.00"),
                    unit_cost=Decimal("25.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("400.00"),
                    cogs=Decimal("250.00"),
                ),
                # SAL003 items (COGS = 450 + 200 = 650)
                SaleItem(
                    sale_item_id="SIT004",
                    sale_id="SAL003",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_date=date(2025, 5, 12),
                    quantity=Decimal("10.000"),
                    unit_price=Decimal("55.00"),
                    unit_cost=Decimal("45.00"),
                    discount_amount=Decimal("50.00"),
                    net_revenue=Decimal("500.00"),
                    cogs=Decimal("450.00"),
                ),
                SaleItem(
                    sale_item_id="SIT005",
                    sale_id="SAL003",
                    branch_id="BR001",
                    product_id="PRD002",
                    sale_date=date(2025, 5, 12),
                    quantity=Decimal("2.000"),
                    unit_price=Decimal("250.00"),
                    unit_cost=Decimal("100.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("500.00"),
                    cogs=Decimal("200.00"),
                ),
                # SAL004 item (COGS = 2400)
                SaleItem(
                    sale_item_id="SIT006",
                    sale_id="SAL004",
                    branch_id="BR002",
                    product_id="PRD002",
                    sale_date=date(2025, 5, 16),
                    quantity=Decimal("12.000"),
                    unit_price=Decimal("250.00"),
                    unit_cost=Decimal("200.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("3000.00"),
                    cogs=Decimal("2400.00"),
                ),
            ]
        )

        # Wastage: 120 in prev period, 80 in current period -> 200 total
        db.add_all(
            [
                Wastage(
                    wastage_id="WST001",
                    branch_id="BR001",
                    product_id="PRD001",
                    wastage_date=date(2025, 5, 6),
                    quantity_wasted=Decimal("3.000"),
                    unit_cost=Decimal("40.00"),
                    wastage_value=Decimal("120.00"),
                    reason="Expired",
                    recorded_by="Suresh",
                ),
                Wastage(
                    wastage_id="WST002",
                    branch_id="BR002",
                    product_id="PRD003",
                    wastage_date=date(2025, 5, 15),
                    quantity_wasted=Decimal("3.200"),
                    unit_cost=Decimal("25.00"),
                    wastage_value=Decimal("80.00"),
                    reason="Spoilage",
                    recorded_by="Kavita",
                ),
            ]
        )

        # Complaints: 1 in prev period, 1 in current period
        db.add_all(
            [
                Complaint(
                    complaint_id="CMP001",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_id="SAL001",
                    complaint_date=date(2025, 5, 6),
                    issue_category="Expired Item",
                    severity="High",
                    status="Resolved",
                    channel="In-Store",
                    resolution_hours=Decimal("6.00"),
                    description="Sour milk pouch",
                ),
                Complaint(
                    complaint_id="CMP002",
                    branch_id="BR002",
                    product_id="PRD003",
                    sale_id="SAL004",
                    complaint_date=date(2025, 5, 17),
                    issue_category="Quality Issue",
                    severity="Medium",
                    status="Open",
                    channel="App",
                    resolution_hours=None,
                    description="Bruised tomatoes",
                ),
            ]
        )

        # Replacements: REP001 overlap=True (100), REP002 overlap=False (50)
        db.add_all(
            [
                Replacement(
                    replacement_id="REP001",
                    branch_id="BR001",
                    product_id="PRD001",
                    sale_id="SAL001",
                    complaint_id="CMP001",
                    replacement_date=date(2025, 5, 6),
                    quantity_replaced=Decimal("2.500"),
                    unit_cost=Decimal("40.00"),
                    unit_price=Decimal("55.00"),
                    replacement_value=Decimal("100.00"),
                    reason="Expired on Purchase",
                    also_logged_as_wastage=True,
                ),
                Replacement(
                    replacement_id="REP002",
                    branch_id="BR002",
                    product_id="PRD003",
                    sale_id="SAL004",
                    complaint_id="CMP002",
                    replacement_date=date(2025, 5, 18),
                    quantity_replaced=Decimal("2.000"),
                    unit_cost=Decimal("25.00"),
                    unit_price=Decimal("40.00"),
                    replacement_value=Decimal("50.00"),
                    reason="Defective",
                    also_logged_as_wastage=False,
                ),
            ]
        )

        # Inventory: older snapshot + latest snapshot per (branch, product)
        db.add_all(
            [
                # Older snapshot (must be superseded by 2025-05-31)
                Inventory(
                    inventory_id="INV001",
                    branch_id="BR001",
                    product_id="PRD001",
                    snapshot_date=date(2025, 4, 30),
                    opening_stock=Decimal("50.000"),
                    received_qty=Decimal("20.000"),
                    sold_qty=Decimal("30.000"),
                    wasted_qty=Decimal("5.000"),
                    closing_stock=Decimal("35.000"),
                    reorder_level=Decimal("25.000"),
                    stock_value=Decimal("1575.00"),
                ),
                # Latest low stock item (closing 10 <= reorder 25)
                Inventory(
                    inventory_id="INV002",
                    branch_id="BR001",
                    product_id="PRD001",
                    snapshot_date=date(2025, 5, 31),
                    opening_stock=Decimal("35.000"),
                    received_qty=Decimal("0.000"),
                    sold_qty=Decimal("22.000"),
                    wasted_qty=Decimal("3.000"),
                    closing_stock=Decimal("10.000"),
                    reorder_level=Decimal("25.000"),
                    stock_value=Decimal("450.00"),
                ),
                # High-stock low-sales item (closing 200 > reorder*2=60, sold 10 < 200*0.25=50)
                Inventory(
                    inventory_id="INV003",
                    branch_id="BR002",
                    product_id="PRD002",
                    snapshot_date=date(2025, 5, 31),
                    opening_stock=Decimal("210.000"),
                    received_qty=Decimal("0.000"),
                    sold_qty=Decimal("10.000"),
                    wasted_qty=Decimal("0.000"),
                    closing_stock=Decimal("200.000"),
                    reorder_level=Decimal("30.000"),
                    stock_value=Decimal("40000.00"),
                ),
            ]
        )
        db.commit()


def test_empty_database_zero_safety_and_bad_date_range(analytics_client):
    client, _ = analytics_client

    endpoints = [
        "/api/dashboard/kpis",
        "/api/dashboard/revenue-trend?granularity=day",
        "/api/dashboard/revenue-trend?granularity=week",
        "/api/dashboard/revenue-trend?granularity=month",
        "/api/analytics/category-performance",
        "/api/analytics/top-products",
        "/api/analytics/branch-performance",
        "/api/analytics/inventory",
        "/api/analytics/wastage",
        "/api/analytics/complaints",
        "/api/analytics/sales-distribution",
    ]
    for url in endpoints:
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} failed: {resp.text}"

    kpi_data = client.get("/api/dashboard/kpis").json()["current_period"]
    assert kpi_data["total_revenue"] == 0.0
    assert kpi_data["gross_profit"] == 0.0
    assert kpi_data["operational_loss"] == 0.0
    assert kpi_data["complaint_rate_pct"] == 0.0
    assert kpi_data["wastage_rate_pct"] == 0.0

    bad_range = client.get(
        "/api/dashboard/kpis",
        params={"start_date": "2025-06-10", "end_date": "2025-06-01"},
    )
    assert bad_range.status_code == 400


def test_kpis_discounts_no_double_count_and_period_comparison(analytics_client):
    client, SessionLocal = analytics_client
    _seed_sample_bi_data(SessionLocal)

    # Full dataset KPIs:
    # Sales net_amount = 900 + 400 + 1000 + 3000 = 5300 (basket discounts applied once!)
    # COGS = 400 + 250 + 250 + 450 + 200 + 2400 = 3950
    # Gross Profit = 5300 - 3950 = 1350
    # Wastage = 200, Replacement = 150, Incremental Replacement (overlap=False) = 50
    # Operational Loss = 200 + 50 = 250
    # Complaints = 2, Transactions = 4 -> Complaint Rate = 50.0%
    full = client.get("/api/dashboard/kpis").json()
    curr = full["current_period"]
    assert curr["total_revenue"] == 5300.0
    assert curr["cogs"] == 3950.0
    assert curr["gross_profit"] == 1350.0
    assert curr["sales_transactions"] == 4
    assert curr["units_sold"] == 46.0
    assert curr["wastage_value"] == 200.0
    assert curr["replacement_value"] == 150.0
    assert curr["incremental_replacement_loss"] == 50.0
    assert curr["operational_loss"] == 250.0
    assert curr["total_complaints"] == 2
    assert curr["complaint_rate_pct"] == 50.0
    assert curr["wastage_rate_pct"] == round((200.0 / (3950.0 + 200.0)) * 100.0, 2)
    assert full["previous_period"] is None

    # Date-filtered KPIs with previous-period comparison (2025-05-11..2025-05-20 vs 2025-05-01..2025-05-10)
    comp = client.get(
        "/api/dashboard/kpis",
        params={"start_date": "2025-05-11", "end_date": "2025-05-20"},
    ).json()
    assert comp["comparison_start_date"] == "2025-05-01"
    assert comp["comparison_end_date"] == "2025-05-10"
    assert comp["current_period"]["total_revenue"] == 4000.0
    assert comp["current_period"]["cogs"] == 3050.0
    assert comp["current_period"]["gross_profit"] == 950.0
    assert comp["current_period"]["operational_loss"] == 130.0  # WST002 (80) + REP002 (50)
    assert comp["previous_period"]["total_revenue"] == 1300.0  # SAL001 (900) + SAL002 (400)
    assert comp["previous_period"]["cogs"] == 900.0
    assert comp["previous_period"]["gross_profit"] == 400.0
    assert comp["previous_period"]["operational_loss"] == 120.0  # WST001 (120), REP001 skipped
    assert comp["percentage_changes"]["total_revenue_pct"] == round(
        ((4000.0 - 1300.0) / 1300.0) * 100.0, 2
    )


def test_filter_combinations_and_all_analytics_endpoints(analytics_client):
    client, SessionLocal = analytics_client
    _seed_sample_bi_data(SessionLocal)

    # 1. Revenue trend across granularities
    for gran in ("day", "week", "month"):
        tr = client.get("/api/dashboard/revenue-trend", params={"granularity": gran})
        assert tr.status_code == 200
        series = tr.json()["series"]
        assert len(series) >= 1
        assert series[-1]["cumulative_revenue"] == 5300.0

    # 2. Category performance with branch filter (BR001)
    cat_resp = client.get(
        "/api/analytics/category-performance", params={"branch_id": "BR001"}
    )
    assert cat_resp.status_code == 200
    cats = {c["category"]: c for c in cat_resp.json()["categories"]}
    assert cats["Dairy & Eggs"]["net_revenue"] == 1100.0
    assert cats["Dairy & Eggs"]["wastage_value"] == 120.0
    assert cats["Staples & Grains"]["net_revenue"] == 900.0

    # 3. Top & bottom products
    top_resp = client.get(
        "/api/analytics/top-products", params={"sort_by": "profit", "limit": 2}
    )
    assert top_resp.status_code == 200
    assert top_resp.json()["top_products"][0]["product_id"] == "PRD002"
    assert top_resp.json()["bottom_products"][0]["product_id"] == "PRD003"

    # 4. Branch performance
    br_resp = client.get("/api/analytics/branch-performance")
    assert br_resp.status_code == 200
    brs = {b["branch_id"]: b for b in br_resp.json()["branches"]}
    assert brs["BR002"]["net_revenue"] == 3400.0
    assert brs["BR002"]["revenue_rank"] == 1
    assert brs["BR001"]["net_revenue"] == 1900.0
    assert brs["BR001"]["operational_loss"] == 120.0  # WST001 only (REP001 was overlap=True)
    assert brs["BR002"]["operational_loss"] == 130.0  # WST002 (80) + REP002 (50)

    # 5. Inventory latest snapshot, low stock, high-stock low-sales
    inv_resp = client.get("/api/analytics/inventory")
    assert inv_resp.status_code == 200
    inv = inv_resp.json()
    assert inv["summary"]["total_skus_tracked"] == 2  # INV001 superseded by INV002
    assert inv["summary"]["total_closing_stock"] == 210.0
    assert inv["summary"]["low_stock_count"] == 1
    assert inv["low_stock_items"][0]["product_id"] == "PRD001"
    assert inv["low_stock_items"][0]["deficit_qty"] == 15.0
    assert inv["summary"]["high_stock_low_sales_count"] == 1
    assert inv["high_stock_low_sales"][0]["product_id"] == "PRD002"

    # 6. Wastage analytics filtered by category
    wst_resp = client.get(
        "/api/analytics/wastage",
        params={"category": "Fresh Produce", "granularity": "month"},
    )
    assert wst_resp.status_code == 200
    wst = wst_resp.json()
    assert wst["summary"]["total_wastage_value"] == 80.0
    assert wst["summary"]["total_replacement_value"] == 50.0
    assert wst["summary"]["operational_loss"] == 130.0
    assert wst["by_reason"][0]["reason"] == "Spoilage"

    # 7. Complaints analytics filtered by product_id
    cmp_resp = client.get(
        "/api/analytics/complaints", params={"product_id": "PRD001"}
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["summary"]["total_complaints"] == 1
    assert cmp_data["summary"]["resolved_complaints"] == 1
    assert cmp_data["summary"]["avg_resolution_hours"] == 6.0
    assert cmp_data["by_type"][0]["label"] == "Expired Item"

    # 8. Sales distribution (buckets, payment methods, weekday, hourly)
    dist_resp = client.get(
        "/api/analytics/sales-distribution",
        params={"category": "Dairy & Eggs"},
    )
    assert dist_resp.status_code == 200
    dist = dist_resp.json()
    assert dist["total_transactions"] == 2  # SAL001 and SAL003 contain PRD001
    assert dist["payment_methods"][0]["payment_method"] == "UPI"
    assert len(dist["day_of_week"]) >= 1
    assert len(dist["hourly_breakdown"]) >= 1

    # 9. Data Explorer pagination, search, sorting, and filtering
    exp_resp = client.get(
        "/api/analytics/explorer",
        params={
            "dataset": "sale_items",
            "category": "Dairy & Eggs",
            "search": "SAL003",
            "sort_by": "net_revenue",
            "sort_dir": "desc",
            "page": 1,
            "page_size": 10,
        },
    )
    assert exp_resp.status_code == 200
    exp = exp_resp.json()
    assert exp["total"] == 1
    assert exp["rows"][0]["sale_item_id"] == "SIT004"
    assert exp["rows"][0]["net_revenue"] == 500.0

    # Empty search still works safely across other datasets
    exp_empty = client.get(
        "/api/analytics/explorer",
        params={"dataset": "branches", "search": "no_such_city"},
    )
    assert exp_empty.status_code == 200
    assert exp_empty.json()["total"] == 0
    assert exp_empty.json()["rows"] == []
