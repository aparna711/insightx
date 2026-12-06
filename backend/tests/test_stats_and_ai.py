"""Pytest suite for Stage 6 SciPy statistics, hypothesis testing, and mocked Gemini AI Analyst."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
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
from app.schemas.ai import PlanFilters, StructuredQueryPlan
from app.services import ai_analyst_service


@pytest.fixture()
def stage6_client(tmp_path: Path):
    """Create isolated SQLite DB with FK enforcement and FastAPI TestClient."""
    db_path = tmp_path / "test_stage6.db"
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
                "full_name": "Stats Test Admin",
                "email": "stats.admin@insightx.in",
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


def _seed_stage6_data(SessionLocal) -> None:
    """Seed realistic multi-city, multi-format, multi-category supermarket data."""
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
                Branch(
                    branch_id="BR003",
                    branch_name="InsightX Connaught Place",
                    city="Delhi",
                    region="North",
                    store_format="Hypermarket",
                    floor_area_sqft=19000,
                    opening_date=date(2021, 2, 1),
                    manager_name="Arjun Malhotra",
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
                    selling_price=Decimal("56.00"),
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
                    selling_price=Decimal("265.00"),
                    gst_rate=Decimal("0.00"),
                    is_perishable=False,
                    shelf_life_days=120,
                ),
            ]
        )

        sales_list = []
        items_list = []
        wastage_list = []
        inv_list = []
        # Create clear city & format differences (Mumbai Hypermarket high baskets, Bengaluru Supermarket lower baskets)
        for idx in range(1, 16):
            br = "BR001" if idx <= 5 else ("BR002" if idx <= 10 else "BR003")
            net_amt = (
                Decimal(str(1800 + idx * 40))
                if br == "BR001"
                else (Decimal(str(600 + idx * 15)) if br == "BR002" else Decimal(str(1300 + idx * 25)))
            )
            disc = Decimal(str(50 if br == "BR001" else 10))
            gross = net_amt + disc
            pm = "UPI" if br == "BR002" else ("Card" if idx % 2 == 0 else "Cash")
            sid = f"SAL{idx:03d}"
            sales_list.append(
                Sale(
                    sale_id=sid,
                    branch_id=br,
                    sale_timestamp=datetime(2025, 6, idx, 14, 0, 0),
                    payment_method=pm,
                    customer_segment="Regular",
                    gross_amount=gross,
                    discount_amount=disc,
                    net_amount=net_amt,
                    total_items=2,
                )
            )
            items_list.append(
                SaleItem(
                    sale_item_id=f"SIT{idx:03d}A",
                    sale_id=sid,
                    branch_id=br,
                    product_id="PRD001",
                    sale_date=date(2025, 6, idx),
                    quantity=Decimal("4.000"),
                    unit_price=Decimal("56.00"),
                    unit_cost=Decimal("45.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=Decimal("224.00"),
                    cogs=Decimal("180.00"),
                )
            )
            items_list.append(
                SaleItem(
                    sale_item_id=f"SIT{idx:03d}B",
                    sale_id=sid,
                    branch_id=br,
                    product_id="PRD002",
                    sale_date=date(2025, 6, idx),
                    quantity=Decimal("2.000"),
                    unit_price=Decimal("265.00"),
                    unit_cost=Decimal("200.00"),
                    discount_amount=Decimal("0.00"),
                    net_revenue=net_amt - Decimal("224.00"),
                    cogs=Decimal("400.00"),
                )
            )

        for w_idx in range(1, 9):
            is_perish = w_idx <= 4
            wastage_list.append(
                Wastage(
                    wastage_id=f"WST{w_idx:03d}",
                    branch_id="BR001" if w_idx % 2 == 0 else "BR002",
                    product_id="PRD001" if is_perish else "PRD002",
                    wastage_date=date(2025, 6, w_idx),
                    quantity_wasted=Decimal("5.000") if is_perish else Decimal("1.000"),
                    unit_cost=Decimal("45.00") if is_perish else Decimal("200.00"),
                    wastage_value=Decimal(str(225 + w_idx * 10)) if is_perish else Decimal(str(80 + w_idx * 5)),
                    reason="Expired" if is_perish else "Damaged",
                    recorded_by="Suresh",
                )
            )

        for i_idx in range(1, 7):
            inv_list.append(
                Inventory(
                    inventory_id=f"INV{i_idx:03d}",
                    branch_id="BR001" if i_idx <= 3 else "BR002",
                    product_id="PRD001" if i_idx % 2 == 1 else "PRD002",
                    snapshot_date=date(2025, 6, i_idx * 4),
                    opening_stock=Decimal(str(100 + i_idx * 5)),
                    received_qty=Decimal("10.000"),
                    sold_qty=Decimal("45.000"),
                    wasted_qty=Decimal("5.000"),
                    closing_stock=Decimal(str(60 + i_idx * 5)),
                    reorder_level=Decimal("30.000"),
                    stock_value=Decimal("3500.00"),
                )
            )

        db.add_all(sales_list)
        db.add_all(items_list)
        db.add_all(wastage_list)
        db.add_all(inv_list)
        db.add(
            Complaint(
                complaint_id="CMP001",
                branch_id="BR001",
                product_id="PRD001",
                sale_id="SAL001",
                complaint_date=date(2025, 6, 2),
                issue_category="Expired Item",
                severity="High",
                status="Resolved",
                channel="In-Store",
                resolution_hours=Decimal("5.50"),
                description="Milk expired",
            )
        )
        db.add(
            Replacement(
                replacement_id="REP001",
                branch_id="BR001",
                product_id="PRD001",
                sale_id="SAL001",
                complaint_id="CMP001",
                replacement_date=date(2025, 6, 2),
                quantity_replaced=Decimal("1.000"),
                unit_cost=Decimal("45.00"),
                unit_price=Decimal("56.00"),
                replacement_value=Decimal("45.00"),
                reason="Expired on Purchase",
                also_logged_as_wastage=True,
            )
        )
        db.commit()


def test_descriptive_stats_and_correlations(stage6_client):
    client, SessionLocal = stage6_client

    # Empty DB safety
    empty_desc = client.get("/api/statistics/descriptive", params={"dataset": "sales"})
    assert empty_desc.status_code == 200
    assert empty_desc.json()["row_count"] == 0

    _seed_stage6_data(SessionLocal)

    desc_resp = client.get("/api/statistics/descriptive", params={"dataset": "sales"})
    assert desc_resp.status_code == 200
    desc = desc_resp.json()
    assert desc["row_count"] == 15
    net_var = [v for v in desc["variables"] if v["variable"] == "net_amount"][0]
    assert net_var["unit"] == "₹"
    assert net_var["count"] == 15
    assert net_var["iqr"] == pytest.approx(net_var["q3"] - net_var["q1"], abs=0.05)
    assert len(net_var["histogram"]) >= 3
    assert len(desc["frequency_distributions"]) >= 1
    pm_freq = [g for g in desc["frequency_distributions"] if g["field"] == "payment_method"][0]
    assert pm_freq["total_count"] == 15
    assert pm_freq["unit"] == "records"

    corr_resp = client.get(
        "/api/statistics/correlations",
        params={"dataset": "branch_metrics", "method": "spearman"},
    )
    assert corr_resp.status_code == 200
    corr = corr_resp.json()
    assert corr["method"] == "spearman"
    assert corr["metric_unit"] == "dimensionless"
    assert len(corr["variables"]) == 6
    assert any(v["key"] == "net_revenue" and v["unit"] == "₹" for v in corr["variables"])
    assert len(corr["matrix"]) == 36
    assert len(corr["notable_pairs"]) >= 1
    assert corr["notable_pairs"][0]["direction"] in ("positive", "negative", "neutral")
    assert len(corr["scatter_points"]) == 3  # 3 branches


def test_all_hypothesis_tests_on_live_data(stage6_client):
    client, SessionLocal = stage6_client
    _seed_stage6_data(SessionLocal)

    presets = client.get("/api/statistics/hypothesis-presets")
    assert presets.status_code == 200
    assert len(presets.json()) >= 4

    test_cases = [
        ("anova", "Does average revenue differ significantly across cities?", "₹"),
        ("independent_t", "Does basket net revenue differ between Hypermarket and Supermarket?", "₹"),
        ("paired_t", "Is there a paired shift between opening and closing stock?", "units"),
        ("chi_square", "Is payment method associated with city?", "records"),
        ("pearson", "Is basket discount correlated with net amount?", "₹"),
        ("spearman", "Is there a monotonic relationship between discount and net amount?", "₹"),
    ]
    for test_type, question, expected_unit in test_cases:
        resp = client.post(
            "/api/statistics/hypothesis-test",
            json={
                "research_question": question,
                "test_type": test_type,
                "alpha": 0.05,
            },
        )
        assert resp.status_code == 200, f"{test_type} failed: {resp.text}"
        body = resp.json()
        assert body["null_hypothesis"].startswith("H₀")
        assert body["alternative_hypothesis"].startswith("H₁")
        assert body["decision"] in ("reject_h0", "fail_to_reject_h0")
        assert "proven" not in body["statistical_interpretation"].lower()
        assert body["sample_size"] > 0
        assert len(body["chart_data"]) >= 1
        assert body["metric_unit"] == expected_unit
        assert body["y_unit"] == expected_unit
        assert body["x_label"]
        assert body["y_label"]


def test_ai_analyst_grounded_pipeline_with_mocked_gemini(stage6_client, monkeypatch):
    client, SessionLocal = stage6_client
    _seed_stage6_data(SessionLocal)

    # 1. Suggestions endpoint returns prompts and boolean status (never key)
    sug = client.get("/api/ai/suggestions")
    assert sug.status_code == 200
    assert len(sug.json()["suggestions"]) >= 4
    assert "gemini_configured" in sug.json()

    # 2. Strict Pydantic allowlist rejects arbitrary/unknown tables or metrics
    with pytest.raises(ValidationError):
        StructuredQueryPlan(base_table="users", metrics=["drop_table"])  # type: ignore[arg-type]

    # 3. Mock Gemini planner & synthesizer for grounded top-products query
    def _mock_plan(_req):
        return StructuredQueryPlan(
            intent="query",
            base_table="sale_items",
            metrics=["net_revenue", "gross_profit", "units_sold"],
            group_by="product",
            filters=PlanFilters(),
            order_by="net_revenue",
            order_dir="desc",
            limit=5,
            chart_type="bar",
        )

    def _mock_synth(*, question, plan, verified_rows):
        top = verified_rows[0]
        return (
            f"Verified top product is {top['product_name']} with ₹{top['net_revenue']} net revenue.",
            "Focus replenishment on top-revenue SKUs while monitoring perishable wastage.",
            ["Show the monthly revenue trend."],
        )

    monkeypatch.setattr(ai_analyst_service, "_generate_query_plan", _mock_plan)
    monkeypatch.setattr(ai_analyst_service, "_synthesize_answer", _mock_synth)

    resp = client.post(
        "/api/ai/ask",
        json={"question": "Which five products generated the highest revenue?", "history": []},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["clarification_needed"] is False
    assert body["trust_metadata"]["grounded"] is True
    assert body["trust_metadata"]["read_only"] is True
    assert len(body["verified_rows"]) == 2  # PRD001, PRD002
    assert body["verified_rows"][0]["product_name"] == "Aashirvaad Atta 5kg"
    assert body["chart_config"]["chart_type"] == "bar"

    # 4. Clarification path executes zero DB queries
    def _mock_clarify(_req):
        return StructuredQueryPlan(
            intent="clarify",
            clarification_question="Which metric would you like to compare across stores: revenue, gross profit, or wastage?",
        )

    monkeypatch.setattr(ai_analyst_service, "_generate_query_plan", _mock_clarify)
    clarify_resp = client.post(
        "/api/ai/ask",
        json={"question": "How are we doing?"},
    )
    assert clarify_resp.status_code == 200
    c_body = clarify_resp.json()
    assert c_body["clarification_needed"] is True
    assert c_body["trust_metadata"]["rows_returned"] == 0
