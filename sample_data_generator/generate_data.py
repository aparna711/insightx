"""Deterministic realistic Indian supermarket dataset generator for InsightX.

Generates 8 relational CSVs in `sample_data_generator/output/` and clean
header-only CSV templates in `sample_data_generator/templates/`:
  - branches.csv
  - products.csv
  - sales.csv
  - sale_items.csv (up to ~10,000 rows)
  - inventory.csv
  - wastage.csv
  - complaints.csv
  - replacements.csv

Includes realistic seasonal/monthly demand, monsoon shrinkage spikes,
festive surges, and controlled data-quality issues for testing ingestion.
"""

from __future__ import annotations

import argparse
import csv
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"

# Exact schema headers matching backend/app/models.py
TABLE_HEADERS: dict[str, list[str]] = {
    "branches": [
        "branch_id",
        "branch_name",
        "city",
        "region",
        "store_format",
        "floor_area_sqft",
        "opening_date",
        "manager_name",
        "is_active",
    ],
    "products": [
        "product_id",
        "sku",
        "product_name",
        "category",
        "sub_category",
        "brand",
        "unit_of_measure",
        "cost_price",
        "selling_price",
        "gst_rate",
        "is_perishable",
        "shelf_life_days",
    ],
    "sales": [
        "sale_id",
        "branch_id",
        "sale_timestamp",
        "payment_method",
        "customer_segment",
        "gross_amount",
        "discount_amount",
        "net_amount",
        "total_items",
    ],
    "sale_items": [
        "sale_item_id",
        "sale_id",
        "branch_id",
        "product_id",
        "sale_date",
        "quantity",
        "unit_price",
        "unit_cost",
        "discount_amount",
        "net_revenue",
        "cogs",
    ],
    "inventory": [
        "inventory_id",
        "branch_id",
        "product_id",
        "snapshot_date",
        "opening_stock",
        "received_qty",
        "sold_qty",
        "wasted_qty",
        "closing_stock",
        "reorder_level",
        "stock_value",
    ],
    "wastage": [
        "wastage_id",
        "branch_id",
        "product_id",
        "wastage_date",
        "quantity_wasted",
        "unit_cost",
        "wastage_value",
        "reason",
        "recorded_by",
    ],
    "complaints": [
        "complaint_id",
        "branch_id",
        "product_id",
        "sale_id",
        "complaint_date",
        "issue_category",
        "severity",
        "status",
        "channel",
        "resolution_hours",
        "description",
    ],
    "replacements": [
        "replacement_id",
        "branch_id",
        "product_id",
        "sale_id",
        "complaint_id",
        "replacement_date",
        "quantity_replaced",
        "unit_cost",
        "unit_price",
        "replacement_value",
        "reason",
        "also_logged_as_wastage",
    ],
}

# Monthly seasonal demand multipliers across 2025 (Holi in Mar, Summer May-Jun,
# Monsoon Jul-Aug, Diwali/Navratri peak Oct-Nov, Year-end Dec).
MONTHLY_SALES_WEIGHTS: dict[int, float] = {
    1: 0.92,
    2: 0.88,
    3: 1.05,
    4: 0.96,
    5: 1.08,
    6: 1.04,
    7: 0.94,
    8: 0.98,
    9: 1.02,
    10: 1.28,
    11: 1.32,
    12: 1.16,
}

# Monsoon (Jul-Sep) and summer (May-Jun) perishable wastage multipliers
MONTHLY_WASTAGE_WEIGHTS: dict[int, float] = {
    1: 0.75,
    2: 0.78,
    3: 0.88,
    4: 1.05,
    5: 1.25,
    6: 1.30,
    7: 1.55,
    8: 1.62,
    9: 1.35,
    10: 1.05,
    11: 1.02,
    12: 0.85,
}


@dataclass(frozen=True)
class BranchSeed:
    branch_id: str
    branch_name: str
    city: str
    region: str
    store_format: str
    floor_area_sqft: int
    opening_date: str
    manager_name: str
    demand_factor: float
    wastage_risk: float


BRANCH_SEEDS: list[BranchSeed] = [
    BranchSeed("BR001", "InsightX Andheri West", "Mumbai", "West", "Hypermarket", 18500, "2021-04-12", "Rohan Deshmukh", 1.35, 1.30),
    BranchSeed("BR002", "InsightX Bandra Linking Rd", "Mumbai", "West", "Supermarket", 11200, "2022-01-18", "Meera Kulkarni", 1.15, 1.10),
    BranchSeed("BR003", "InsightX Thane Ghodbunder", "Mumbai", "West", "Hypermarket", 16800, "2022-09-05", "Vikram Joshi", 1.22, 1.38),
    BranchSeed("BR004", "InsightX Koregaon Park", "Pune", "West", "Supermarket", 10400, "2021-11-22", "Sneha Patwardhan", 1.02, 0.95),
    BranchSeed("BR005", "InsightX Hinjewadi Phase 2", "Pune", "West", "Express", 5600, "2023-03-10", "Aditya Gokhale", 0.86, 1.05),
    BranchSeed("BR006", "InsightX Kothrud", "Pune", "West", "Supermarket", 9800, "2022-06-14", "Priya Chitale", 0.94, 0.90),
    BranchSeed("BR007", "InsightX Connaught Place", "Delhi", "North", "Hypermarket", 19200, "2021-02-01", "Arjun Malhotra", 1.30, 1.15),
    BranchSeed("BR008", "InsightX Dwarka Sector 12", "Delhi", "North", "Supermarket", 12400, "2022-08-19", "Neha Kapoor", 1.08, 1.12),
    BranchSeed("BR009", "InsightX Saket Select", "Delhi", "North", "Express", 6200, "2023-05-27", "Siddharth Verma", 0.90, 0.98),
    BranchSeed("BR010", "InsightX Indiranagar 100ft", "Bengaluru", "South", "Hypermarket", 17400, "2021-07-09", "Karthik Rao", 1.28, 0.92),
    BranchSeed("BR011", "InsightX Whitefield Main", "Bengaluru", "South", "Supermarket", 13100, "2022-10-03", "Divya Menon", 1.14, 0.96),
    BranchSeed("BR012", "InsightX Koramangala 4th Block", "Bengaluru", "South", "Express", 5900, "2023-08-15", "Pranav Shetty", 0.95, 0.88),
]


# (product_name, category, sub_category, brand, unit, cost_price, selling_price, gst_rate, is_perishable, shelf_life_days)
PRODUCT_CATALOG: list[tuple[str, str, str, str, str, float, float, float, bool, int | None]] = [
    # Dairy & Eggs
    ("Amul Taaza Toned Milk 1L", "Dairy & Eggs", "Fresh Milk", "Amul", "litre", 48.0, 56.0, 0.0, True, 3),
    ("Amul Gold Full Cream Milk 1L", "Dairy & Eggs", "Fresh Milk", "Amul", "litre", 58.0, 68.0, 0.0, True, 3),
    ("Mother Dairy Classic Curd 400g", "Dairy & Eggs", "Curd & Yogurt", "Mother Dairy", "pack", 28.0, 35.0, 5.0, True, 7),
    ("Nandini Fresh Paneer 200g", "Dairy & Eggs", "Paneer & Cheese", "Nandini", "pack", 68.0, 88.0, 5.0, True, 10),
    ("Amul Pasteurised Butter 500g", "Dairy & Eggs", "Butter & Ghee", "Amul", "pack", 232.0, 275.0, 12.0, True, 90),
    ("Amul Cheese Slices 200g", "Dairy & Eggs", "Paneer & Cheese", "Amul", "pack", 112.0, 140.0, 12.0, True, 120),
    ("Gowardhan Pure Cow Ghee 1L", "Dairy & Eggs", "Butter & Ghee", "Gowardhan", "litre", 520.0, 645.0, 12.0, False, 270),
    ("Epigamia Greek Yogurt Strawberry 90g", "Dairy & Eggs", "Curd & Yogurt", "Epigamia", "pack", 34.0, 48.0, 5.0, True, 14),
    ("Keggs Farm Fresh Brown Eggs 12s", "Dairy & Eggs", "Eggs", "Keggs", "pack", 92.0, 120.0, 0.0, True, 14),
    ("Suguna White Eggs Tray 30s", "Dairy & Eggs", "Eggs", "Suguna", "pack", 168.0, 215.0, 0.0, True, 15),
    ("Milky Mist Fresh Cream 250ml", "Dairy & Eggs", "Cream", "Milky Mist", "pack", 52.0, 68.0, 5.0, True, 14),
    ("Amul Masti Spiced Buttermilk 1L", "Dairy & Eggs", "Dairy Beverages", "Amul", "litre", 45.0, 60.0, 5.0, True, 30),

    # Fresh Produce
    ("Nashik Red Onions 1kg", "Fresh Produce", "Vegetables", "FarmFresh", "kg", 26.0, 40.0, 0.0, True, 14),
    ("Agra Potatoes 1kg", "Fresh Produce", "Vegetables", "FarmFresh", "kg", 22.0, 34.0, 0.0, True, 21),
    ("Hybrid Tomatoes 1kg", "Fresh Produce", "Vegetables", "FarmFresh", "kg", 24.0, 38.0, 0.0, True, 6),
    ("Fresh Coriander Bunch 100g", "Fresh Produce", "Leafy Greens", "GreenLeaf", "pack", 8.0, 15.0, 0.0, True, 3),
    ("Organic Baby Spinach 250g", "Fresh Produce", "Leafy Greens", "GreenLeaf", "pack", 24.0, 39.0, 0.0, True, 4),
    ("Yelakki Bananas 1kg", "Fresh Produce", "Fruits", "FarmFresh", "kg", 54.0, 78.0, 0.0, True, 5),
    ("Shimla Royal Gala Apples 1kg", "Fresh Produce", "Fruits", "Himachal Gold", "kg", 145.0, 198.0, 0.0, True, 14),
    ("Nagpur Oranges 1kg", "Fresh Produce", "Fruits", "FarmFresh", "kg", 62.0, 92.0, 0.0, True, 10),
    ("Ratnagiri Alphonso Mangoes 1kg", "Fresh Produce", "Seasonal Fruits", "Konkan Pride", "kg", 290.0, 420.0, 0.0, True, 6),
    ("Fresh Okra Bhindi 500g", "Fresh Produce", "Vegetables", "FarmFresh", "pack", 22.0, 36.0, 0.0, True, 4),
    ("Ooty Carrots 500g", "Fresh Produce", "Vegetables", "FarmFresh", "pack", 24.0, 38.0, 0.0, True, 10),
    ("Sweet Lime Mosambi 1kg", "Fresh Produce", "Fruits", "FarmFresh", "kg", 58.0, 85.0, 0.0, True, 10),

    # Staples & Grains
    ("Aashirvaad Shudh Chakki Atta 5kg", "Staples & Grains", "Flour & Atta", "Aashirvaad", "pack", 215.0, 265.0, 0.0, False, 120),
    ("Aashirvaad Multigrain Atta 5kg", "Staples & Grains", "Flour & Atta", "Aashirvaad", "pack", 268.0, 330.0, 5.0, False, 120),
    ("Daawat Rozana Basmati Rice 5kg", "Staples & Grains", "Rice", "Daawat", "pack", 360.0, 455.0, 5.0, False, 365),
    ("India Gate Classic Basmati 5kg", "Staples & Grains", "Rice", "India Gate", "pack", 640.0, 795.0, 5.0, False, 365),
    ("Tata Sampann Toor Dal 1kg", "Staples & Grains", "Pulses & Dals", "Tata Sampann", "kg", 142.0, 182.0, 0.0, False, 240),
    ("Tata Sampann Moong Dal 1kg", "Staples & Grains", "Pulses & Dals", "Tata Sampann", "kg", 128.0, 165.0, 0.0, False, 240),
    ("Fortune Sunlite Sunflower Oil 1L", "Staples & Grains", "Cooking Oils", "Fortune", "litre", 112.0, 142.0, 5.0, False, 270),
    ("Saffola Gold Blended Oil 1L", "Staples & Grains", "Cooking Oils", "Saffola", "litre", 148.0, 185.0, 5.0, False, 270),
    ("Tata Iodised Salt 1kg", "Staples & Grains", "Salt & Sugar", "Tata", "kg", 19.0, 28.0, 0.0, False, 730),
    ("Madhur Pure Sugar 1kg", "Staples & Grains", "Salt & Sugar", "Madhur", "kg", 46.0, 60.0, 5.0, False, 540),
    ("Everest Garam Masala 100g", "Staples & Grains", "Spices", "Everest", "pack", 68.0, 92.0, 5.0, False, 365),
    ("MDH Deggi Mirch 100g", "Staples & Grains", "Spices", "MDH", "pack", 72.0, 96.0, 5.0, False, 365),

    # Beverages
    ("Tata Tea Gold 500g", "Beverages", "Tea", "Tata Tea", "pack", 220.0, 280.0, 5.0, False, 365),
    ("Brooke Bond Red Label 500g", "Beverages", "Tea", "Brooke Bond", "pack", 198.0, 250.0, 5.0, False, 365),
    ("Bru Instant Coffee 200g", "Beverages", "Coffee", "Bru", "pack", 285.0, 365.0, 18.0, False, 540),
    ("Nescafe Classic Jar 190g", "Beverages", "Coffee", "Nescafe", "bottle", 415.0, 525.0, 18.0, False, 540),
    ("Real Mixed Fruit Juice 1L", "Beverages", "Juices", "Real", "litre", 88.0, 125.0, 12.0, False, 180),
    ("Tropicana Orange Delight 1L", "Beverages", "Juices", "Tropicana", "litre", 92.0, 130.0, 12.0, False, 180),
    ("Paper Boat Aamras 250ml", "Beverages", "Traditional Drinks", "Paper Boat", "pack", 24.0, 35.0, 12.0, False, 180),
    ("Bisleri Mineral Water 1L", "Beverages", "Water", "Bisleri", "bottle", 12.0, 20.0, 18.0, False, 365),
    ("Thums Up Cola 1.25L", "Beverages", "Soft Drinks", "Coca-Cola", "bottle", 54.0, 75.0, 28.0, False, 180),
    ("Bournvita Health Drink 500g", "Beverages", "Health Drinks", "Cadbury", "pack", 210.0, 268.0, 18.0, False, 365),

    # Snacks & Packaged
    ("Parle-G Gold Biscuits 400g", "Snacks & Packaged", "Biscuits", "Parle", "pack", 38.0, 50.0, 18.0, False, 180),
    ("Britannia Good Day Cashew 200g", "Snacks & Packaged", "Biscuits", "Britannia", "pack", 36.0, 50.0, 18.0, False, 180),
    ("Haldiram Aloo Bhujia 400g", "Snacks & Packaged", "Namkeen", "Haldiram", "pack", 78.0, 105.0, 12.0, False, 150),
    ("Haldiram Khatta Meetha 400g", "Snacks & Packaged", "Namkeen", "Haldiram", "pack", 76.0, 102.0, 12.0, False, 150),
    ("Lays Classic Salted 90g", "Snacks & Packaged", "Chips", "Lays", "pack", 32.0, 50.0, 12.0, False, 120),
    ("Maggi 2-Minute Masala Noodles 560g", "Snacks & Packaged", "Instant Foods", "Maggi", "pack", 88.0, 114.0, 12.0, False, 270),
    ("Kissan Fresh Tomato Ketchup 850g", "Snacks & Packaged", "Sauces & Spreads", "Kissan", "bottle", 96.0, 132.0, 12.0, False, 270),
    ("Cadbury Dairy Milk Silk 150g", "Snacks & Packaged", "Chocolates", "Cadbury", "pack", 138.0, 185.0, 18.0, False, 270),
    ("Quaker Rolled Oats 1kg", "Snacks & Packaged", "Breakfast Cereals", "Quaker", "pack", 148.0, 199.0, 5.0, False, 365),
    ("Kelloggs Corn Flakes 475g", "Snacks & Packaged", "Breakfast Cereals", "Kelloggs", "pack", 155.0, 205.0, 18.0, False, 365),

    # Bakery
    ("Britannia 100% Whole Wheat Bread 400g", "Bakery", "Breads", "Britannia", "pack", 38.0, 52.0, 0.0, True, 5),
    ("Harvest Gold Brown Bread 400g", "Bakery", "Breads", "Harvest Gold", "pack", 36.0, 50.0, 0.0, True, 5),
    ("Modern Burger Buns 200g", "Bakery", "Buns & Pav", "Modern", "pack", 26.0, 38.0, 5.0, True, 5),
    ("Britannia Fruit Cake 150g", "Bakery", "Cakes", "Britannia", "pack", 38.0, 55.0, 18.0, True, 30),
    ("Theobroma Brownie Pack 180g", "Bakery", "Pastries", "Theobroma", "pack", 155.0, 220.0, 18.0, True, 6),
    ("Wibs Ladi Pav 250g", "Bakery", "Buns & Pav", "Wibs", "pack", 22.0, 32.0, 0.0, True, 4),

    # Personal Care
    ("Dettol Original Soap Pack of 4", "Personal Care", "Bath & Body", "Dettol", "pack", 125.0, 165.0, 18.0, False, 730),
    ("Dove Cream Beauty Bar 3x100g", "Personal Care", "Bath & Body", "Dove", "pack", 148.0, 195.0, 18.0, False, 730),
    ("Colgate Strong Teeth 200g", "Personal Care", "Oral Care", "Colgate", "pack", 92.0, 125.0, 18.0, False, 730),
    ("Clinic Plus Strong Shampoo 340ml", "Personal Care", "Hair Care", "Clinic Plus", "bottle", 158.0, 215.0, 18.0, False, 730),
    ("Parachute Pure Coconut Oil 500ml", "Personal Care", "Hair Care", "Parachute", "bottle", 165.0, 220.0, 18.0, False, 730),
    ("Nivea Soft Light Moisturiser 200ml", "Personal Care", "Skin Care", "Nivea", "bottle", 215.0, 299.0, 18.0, False, 730),
    ("Whisper Ultra Clean Pads 15s", "Personal Care", "Hygiene", "Whisper", "pack", 132.0, 175.0, 12.0, False, 1095),
    ("Lifebuoy Handwash Refill 750ml", "Personal Care", "Hand Care", "Lifebuoy", "pack", 88.0, 120.0, 18.0, False, 730),

    # Household & Cleaning
    ("Surf Excel Easy Wash 1.5kg", "Household & Cleaning", "Laundry", "Surf Excel", "pack", 172.0, 228.0, 18.0, False, 730),
    ("Ariel Matic Front Load 2kg", "Household & Cleaning", "Laundry", "Ariel", "pack", 345.0, 449.0, 18.0, False, 730),
    ("Vim Dishwash Gel Lemon 750ml", "Household & Cleaning", "Dishwash", "Vim", "bottle", 125.0, 168.0, 18.0, False, 730),
    ("Harpic Power Plus Toilet Cleaner 1L", "Household & Cleaning", "Surface Care", "Harpic", "bottle", 142.0, 195.0, 18.0, False, 730),
    ("Lizol Disinfectant Citrus 975ml", "Household & Cleaning", "Surface Care", "Lizol", "bottle", 156.0, 210.0, 18.0, False, 730),
    ("Scotch-Brite Scrub Pad Pack of 3", "Household & Cleaning", "Accessories", "Scotch-Brite", "pack", 48.0, 68.0, 18.0, False, 1095),
    ("Origami Soft Facial Tissues 200s", "Household & Cleaning", "Paper Goods", "Origami", "pack", 68.0, 99.0, 12.0, False, 1095),
    ("Good Knight Gold Flash Refill", "Household & Cleaning", "Pest Control", "Good Knight", "pack", 64.0, 88.0, 18.0, False, 730),
]

STAFF_NAMES = [
    "Suresh Nair",
    "Kavita Sharma",
    "Deepak Patil",
    "Anjali Iyer",
    "Rajesh Gupta",
    "Pooja Verma",
    "Manoj Kulkarni",
    "Sunita Reddy",
]

PAYMENT_METHODS = ["UPI", "Card", "Cash", "Wallet"]
PAYMENT_WEIGHTS = [0.54, 0.24, 0.14, 0.08]
CUSTOMER_SEGMENTS = ["Regular", "Loyalty", "Walk-in", "Bulk"]
SEGMENT_WEIGHTS = [0.42, 0.31, 0.20, 0.07]

COMPLAINT_DESCRIPTIONS = {
    "Expired Item": "Customer reported best-before date had lapsed on shelf stock.",
    "Damaged Packaging": "Outer pouch/carton arrived torn or crushed at checkout.",
    "Billing Discrepancy": "Promotional shelf discount did not reflect on POS receipt.",
    "Missing Item": "One unit from multi-pack order missing after home delivery.",
    "Quality Issue": "Fresh produce bruising or off-odor noticed shortly after purchase.",
    "Staff Behaviour": "Long billing queue delay and unhelpful counter response.",
}


def _weighted_choice(rng: random.Random, items: list[Any], weights: list[float]) -> Any:
    return rng.choices(items, weights=weights, k=1)[0]


def _pick_date_in_2025(rng: random.Random, weights: dict[int, float]) -> date:
    months = list(weights.keys())
    month_weights = list(weights.values())
    month = _weighted_choice(rng, months, month_weights)
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    day = rng.randint(1, days_in_month)
    return date(2025, month, day)


def _write_csv(path: Path, headers: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def generate_sample_files(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    """Generate lightweight sample CSVs (all required columns, max 5 rows, '/' multi-option values)."""
    sample_datasets: dict[str, list[dict[str, Any]]] = {
        "branches": [
            {
                "branch_id": "BR001",
                "branch_name": "InsightX Andheri West",
                "city": "Mumbai/Pune/Delhi/Bengaluru",
                "region": "West/North/South/East",
                "store_format": "Hypermarket/Supermarket/Express",
                "floor_area_sqft": 18500,
                "opening_date": "2021-04-12",
                "manager_name": "Rohan Deshmukh",
                "is_active": "true/false",
            },
            {
                "branch_id": "BR002",
                "branch_name": "InsightX Koregaon Park",
                "city": "Pune/Mumbai/Delhi/Bengaluru",
                "region": "West/North/South",
                "store_format": "Supermarket/Hypermarket/Express",
                "floor_area_sqft": 10400,
                "opening_date": "2021-11-22",
                "manager_name": "Sneha Patwardhan",
                "is_active": "true/false",
            },
            {
                "branch_id": "BR003",
                "branch_name": "InsightX Connaught Place",
                "city": "Delhi/Mumbai/Pune/Bengaluru",
                "region": "North/West/South",
                "store_format": "Hypermarket/Supermarket/Express",
                "floor_area_sqft": 19200,
                "opening_date": "2021-02-01",
                "manager_name": "Arjun Malhotra",
                "is_active": "true/false",
            },
            {
                "branch_id": "BR004",
                "branch_name": "InsightX Indiranagar 100ft",
                "city": "Bengaluru/Mumbai/Pune/Delhi",
                "region": "South/West/North",
                "store_format": "Supermarket/Hypermarket/Express",
                "floor_area_sqft": 17400,
                "opening_date": "2021-07-09",
                "manager_name": "Karthik Rao",
                "is_active": "true/false",
            },
            {
                "branch_id": "BR005",
                "branch_name": "InsightX Hinjewadi Phase 2",
                "city": "Pune/Mumbai/Bengaluru",
                "region": "West/South/North",
                "store_format": "Express/Supermarket/Hypermarket",
                "floor_area_sqft": 5600,
                "opening_date": "2023-03-10",
                "manager_name": "Aditya Gokhale",
                "is_active": "false/true",
            },
        ],
        "products": [
            {
                "product_id": "PRD0001",
                "sku": "SKU-0001",
                "product_name": "Amul Taaza Toned Milk 1L",
                "category": "Dairy & Eggs/Fresh Produce/Bakery",
                "sub_category": "Fresh Milk",
                "brand": "Amul",
                "unit_of_measure": "litre/kg/pack/piece/bottle",
                "cost_price": "46.00",
                "selling_price": "56.00",
                "gst_rate": "0.00",
                "is_perishable": "true/false",
                "shelf_life_days": 3,
            },
            {
                "product_id": "PRD0002",
                "sku": "SKU-0002",
                "product_name": "Fresh Alphonso Tomatoes 1kg",
                "category": "Fresh Produce/Dairy & Eggs/Bakery",
                "sub_category": "Vegetables",
                "brand": "FarmFresh",
                "unit_of_measure": "kg/litre/pack/piece",
                "cost_price": "28.00",
                "selling_price": "42.00",
                "gst_rate": "0.00",
                "is_perishable": "true/false",
                "shelf_life_days": 4,
            },
            {
                "product_id": "PRD0003",
                "sku": "SKU-0003",
                "product_name": "Aashirvaad Shudh Chakki Atta 5kg",
                "category": "Staples & Grains/Snacks & Packaged",
                "sub_category": "Atta & Flour",
                "brand": "Aashirvaad",
                "unit_of_measure": "pack/kg/piece",
                "cost_price": "210.00",
                "selling_price": "265.00",
                "gst_rate": "5.00",
                "is_perishable": "false/true",
                "shelf_life_days": 180,
            },
            {
                "product_id": "PRD0004",
                "sku": "SKU-0004",
                "product_name": "Real Mixed Fruit Juice 1L",
                "category": "Beverages/Snacks & Packaged",
                "sub_category": "Juices",
                "brand": "Real",
                "unit_of_measure": "bottle/litre/pack",
                "cost_price": "82.00",
                "selling_price": "115.00",
                "gst_rate": "12.00",
                "is_perishable": "false/true",
                "shelf_life_days": 240,
            },
            {
                "product_id": "PRD0005",
                "sku": "SKU-0005",
                "product_name": "Surf Excel Easy Wash 1kg",
                "category": "Household & Cleaning/Personal Care",
                "sub_category": "Detergents",
                "brand": "Surf Excel",
                "unit_of_measure": "pack/piece/bottle",
                "cost_price": "104.00",
                "selling_price": "138.00",
                "gst_rate": "18.00",
                "is_perishable": "false/true",
                "shelf_life_days": 730,
            },
        ],
        "sales": [
            {
                "sale_id": "SAL000001",
                "branch_id": "BR001",
                "sale_timestamp": "2025-10-12 10:15:00",
                "payment_method": "UPI/Card/Cash/Wallet",
                "customer_segment": "Regular/Loyalty/Walk-in/Bulk",
                "gross_amount": "560.00",
                "discount_amount": "20.00",
                "net_amount": "540.00",
                "total_items": 2,
            },
            {
                "sale_id": "SAL000002",
                "branch_id": "BR002",
                "sale_timestamp": "2025-10-12 12:40:00",
                "payment_method": "Card/UPI/Cash/Wallet",
                "customer_segment": "Loyalty/Regular/Walk-in/Bulk",
                "gross_amount": "420.00",
                "discount_amount": "0.00",
                "net_amount": "420.00",
                "total_items": 1,
            },
            {
                "sale_id": "SAL000003",
                "branch_id": "BR003",
                "sale_timestamp": "2025-10-13 16:05:00",
                "payment_method": "Cash/UPI/Card/Wallet",
                "customer_segment": "Walk-in/Regular/Loyalty",
                "gross_amount": "795.00",
                "discount_amount": "45.00",
                "net_amount": "750.00",
                "total_items": 3,
            },
            {
                "sale_id": "SAL000004",
                "branch_id": "BR004",
                "sale_timestamp": "2025-10-14 18:30:00",
                "payment_method": "Wallet/UPI/Card/Cash",
                "customer_segment": "Bulk/Loyalty/Regular",
                "gross_amount": "1150.00",
                "discount_amount": "50.00",
                "net_amount": "1100.00",
                "total_items": 2,
            },
            {
                "sale_id": "SAL000005",
                "branch_id": "BR005",
                "sale_timestamp": "2025-10-15 19:45:00",
                "payment_method": "UPI/Card/Cash",
                "customer_segment": "Regular/Walk-in",
                "gross_amount": "276.00",
                "discount_amount": "16.00",
                "net_amount": "260.00",
                "total_items": 2,
            },
        ],
        "sale_items": [
            {
                "sale_item_id": "SIT000001",
                "sale_id": "SAL000001",
                "branch_id": "BR001",
                "product_id": "PRD0001",
                "sale_date": "2025-10-12",
                "quantity": "10.000",
                "unit_price": "56.00",
                "unit_cost": "46.00",
                "discount_amount": "20.00",
                "net_revenue": "540.00",
                "cogs": "460.00",
            },
            {
                "sale_item_id": "SIT000002",
                "sale_id": "SAL000002",
                "branch_id": "BR002",
                "product_id": "PRD0002",
                "sale_date": "2025-10-12",
                "quantity": "10.000",
                "unit_price": "42.00",
                "unit_cost": "28.00",
                "discount_amount": "0.00",
                "net_revenue": "420.00",
                "cogs": "280.00",
            },
            {
                "sale_item_id": "SIT000003",
                "sale_id": "SAL000003",
                "branch_id": "BR003",
                "product_id": "PRD0003",
                "sale_date": "2025-10-13",
                "quantity": "3.000",
                "unit_price": "265.00",
                "unit_cost": "210.00",
                "discount_amount": "45.00",
                "net_revenue": "750.00",
                "cogs": "630.00",
            },
            {
                "sale_item_id": "SIT000004",
                "sale_id": "SAL000004",
                "branch_id": "BR004",
                "product_id": "PRD0004",
                "sale_date": "2025-10-14",
                "quantity": "10.000",
                "unit_price": "115.00",
                "unit_cost": "82.00",
                "discount_amount": "50.00",
                "net_revenue": "1100.00",
                "cogs": "820.00",
            },
            {
                "sale_item_id": "SIT000005",
                "sale_id": "SAL000005",
                "branch_id": "BR005",
                "product_id": "PRD0005",
                "sale_date": "2025-10-15",
                "quantity": "2.000",
                "unit_price": "138.00",
                "unit_cost": "104.00",
                "discount_amount": "16.00",
                "net_revenue": "260.00",
                "cogs": "208.00",
            },
        ],
        "inventory": [
            {
                "inventory_id": "INV000001",
                "branch_id": "BR001",
                "product_id": "PRD0001",
                "snapshot_date": "2025-10-31",
                "opening_stock": "120.000",
                "received_qty": "240.000",
                "sold_qty": "280.000",
                "wasted_qty": "15.000",
                "closing_stock": "65.000",
                "reorder_level": "80.000",
                "stock_value": "2990.00",
            },
            {
                "inventory_id": "INV000002",
                "branch_id": "BR002",
                "product_id": "PRD0002",
                "snapshot_date": "2025-10-31",
                "opening_stock": "90.000",
                "received_qty": "180.000",
                "sold_qty": "210.000",
                "wasted_qty": "12.000",
                "closing_stock": "48.000",
                "reorder_level": "60.000",
                "stock_value": "1344.00",
            },
            {
                "inventory_id": "INV000003",
                "branch_id": "BR003",
                "product_id": "PRD0003",
                "snapshot_date": "2025-10-31",
                "opening_stock": "80.000",
                "received_qty": "100.000",
                "sold_qty": "95.000",
                "wasted_qty": "1.000",
                "closing_stock": "84.000",
                "reorder_level": "40.000",
                "stock_value": "17640.00",
            },
            {
                "inventory_id": "INV000004",
                "branch_id": "BR004",
                "product_id": "PRD0004",
                "snapshot_date": "2025-10-31",
                "opening_stock": "110.000",
                "received_qty": "120.000",
                "sold_qty": "130.000",
                "wasted_qty": "2.000",
                "closing_stock": "98.000",
                "reorder_level": "45.000",
                "stock_value": "8036.00",
            },
            {
                "inventory_id": "INV000005",
                "branch_id": "BR005",
                "product_id": "PRD0005",
                "snapshot_date": "2025-10-31",
                "opening_stock": "60.000",
                "received_qty": "80.000",
                "sold_qty": "65.000",
                "wasted_qty": "0.000",
                "closing_stock": "75.000",
                "reorder_level": "35.000",
                "stock_value": "7800.00",
            },
        ],
        "wastage": [
            {
                "wastage_id": "WST000001",
                "branch_id": "BR001",
                "product_id": "PRD0001",
                "wastage_date": "2025-10-13",
                "quantity_wasted": "5.000",
                "unit_cost": "46.00",
                "wastage_value": "230.00",
                "reason": "Expired/Spoilage/Damaged/Handling Loss/Quality Rejection",
                "recorded_by": "Store Supervisor",
            },
            {
                "wastage_id": "WST000002",
                "branch_id": "BR002",
                "product_id": "PRD0002",
                "wastage_date": "2025-10-14",
                "quantity_wasted": "8.000",
                "unit_cost": "28.00",
                "wastage_value": "224.00",
                "reason": "Spoilage/Expired/Damaged/Handling Loss",
                "recorded_by": "Cold Chain Lead",
            },
            {
                "wastage_id": "WST000003",
                "branch_id": "BR003",
                "product_id": "PRD0003",
                "wastage_date": "2025-10-15",
                "quantity_wasted": "1.000",
                "unit_cost": "210.00",
                "wastage_value": "210.00",
                "reason": "Damaged/Handling Loss/Expired",
                "recorded_by": "Floor Manager",
            },
            {
                "wastage_id": "WST000004",
                "branch_id": "BR004",
                "product_id": "PRD0004",
                "wastage_date": "2025-10-16",
                "quantity_wasted": "2.000",
                "unit_cost": "82.00",
                "wastage_value": "164.00",
                "reason": "Handling Loss/Damaged/Spoilage",
                "recorded_by": "Inventory Clerk",
            },
            {
                "wastage_id": "WST000005",
                "branch_id": "BR005",
                "product_id": "PRD0005",
                "wastage_date": "2025-10-17",
                "quantity_wasted": "1.000",
                "unit_cost": "104.00",
                "wastage_value": "104.00",
                "reason": "Quality Rejection/Damaged/Expired",
                "recorded_by": "QA Lead",
            },
        ],
        "complaints": [
            {
                "complaint_id": "CMP000001",
                "branch_id": "BR001",
                "product_id": "PRD0001",
                "sale_id": "SAL000001",
                "complaint_date": "2025-10-13",
                "issue_category": "Expired Item/Damaged Packaging/Quality Issue",
                "severity": "High/Low/Medium/Critical",
                "status": "Resolved/Open/In Progress/Escalated",
                "channel": "In-Store/App/Phone/Email",
                "resolution_hours": "6.50",
                "description": "Customer reported pack close to expiry date.",
            },
            {
                "complaint_id": "CMP000002",
                "branch_id": "BR002",
                "product_id": "PRD0002",
                "sale_id": "SAL000002",
                "complaint_date": "2025-10-13",
                "issue_category": "Quality Issue/Expired Item/Damaged Packaging",
                "severity": "Medium/Low/High/Critical",
                "status": "Open/In Progress/Resolved/Escalated",
                "channel": "App/In-Store/Phone/Email",
                "resolution_hours": "",
                "description": "Fresh produce bruising reported after delivery.",
            },
            {
                "complaint_id": "CMP000003",
                "branch_id": "BR003",
                "product_id": "PRD0003",
                "sale_id": "SAL000003",
                "complaint_date": "2025-10-14",
                "issue_category": "Billing Discrepancy/Missing Item/Staff Behaviour",
                "severity": "Low/Medium/High/Critical",
                "status": "In Progress/Open/Resolved",
                "channel": "Phone/App/In-Store/Email",
                "resolution_hours": "",
                "description": "Promotional discount not reflected at checkout.",
            },
            {
                "complaint_id": "CMP000004",
                "branch_id": "BR004",
                "product_id": "PRD0004",
                "sale_id": "SAL000004",
                "complaint_date": "2025-10-15",
                "issue_category": "Damaged Packaging/Quality Issue/Missing Item",
                "severity": "Critical/High/Medium/Low",
                "status": "Escalated/Open/In Progress/Resolved",
                "channel": "Email/Phone/App/In-Store",
                "resolution_hours": "",
                "description": "Leaking carton seal observed upon unpacking.",
            },
            {
                "complaint_id": "CMP000005",
                "branch_id": "BR005",
                "product_id": "PRD0005",
                "sale_id": "SAL000005",
                "complaint_date": "2025-10-16",
                "issue_category": "Missing Item/Staff Behaviour/Billing Discrepancy",
                "severity": "Low/Medium/High",
                "status": "Resolved/Open/In Progress",
                "channel": "In-Store/App/Phone",
                "resolution_hours": "4.00",
                "description": "Missing pack resolved at customer desk.",
            },
        ],
        "replacements": [
            {
                "replacement_id": "REP000001",
                "branch_id": "BR001",
                "product_id": "PRD0001",
                "sale_id": "SAL000001",
                "complaint_id": "CMP000001",
                "replacement_date": "2025-10-13",
                "quantity_replaced": "1.000",
                "unit_cost": "46.00",
                "unit_price": "56.00",
                "replacement_value": "46.00",
                "reason": "Expired on Purchase/Defective/Wrong Item/Damaged in Transit",
                "also_logged_as_wastage": "true/false",
            },
            {
                "replacement_id": "REP000002",
                "branch_id": "BR002",
                "product_id": "PRD0002",
                "sale_id": "SAL000002",
                "complaint_id": "CMP000002",
                "replacement_date": "2025-10-14",
                "quantity_replaced": "1.000",
                "unit_cost": "28.00",
                "unit_price": "42.00",
                "replacement_value": "28.00",
                "reason": "Defective/Expired on Purchase/Wrong Item/Damaged in Transit",
                "also_logged_as_wastage": "false/true",
            },
            {
                "replacement_id": "REP000003",
                "branch_id": "BR003",
                "product_id": "PRD0003",
                "sale_id": "SAL000003",
                "complaint_id": "CMP000003",
                "replacement_date": "2025-10-14",
                "quantity_replaced": "1.000",
                "unit_cost": "210.00",
                "unit_price": "265.00",
                "replacement_value": "210.00",
                "reason": "Wrong Item/Defective/Damaged in Transit",
                "also_logged_as_wastage": "false/true",
            },
            {
                "replacement_id": "REP000004",
                "branch_id": "BR004",
                "product_id": "PRD0004",
                "sale_id": "SAL000004",
                "complaint_id": "CMP000004",
                "replacement_date": "2025-10-15",
                "quantity_replaced": "1.000",
                "unit_cost": "82.00",
                "unit_price": "115.00",
                "replacement_value": "82.00",
                "reason": "Damaged in Transit/Defective/Expired on Purchase",
                "also_logged_as_wastage": "true/false",
            },
            {
                "replacement_id": "REP000005",
                "branch_id": "BR005",
                "product_id": "PRD0005",
                "sale_id": "SAL000005",
                "complaint_id": "CMP000005",
                "replacement_date": "2025-10-16",
                "quantity_replaced": "1.000",
                "unit_cost": "104.00",
                "unit_price": "138.00",
                "replacement_value": "104.00",
                "reason": "Defective/Wrong Item/Expired on Purchase",
                "also_logged_as_wastage": "false/true",
            },
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    for table_name, rows in sample_datasets.items():
        csv_path = output_dir / f"{table_name}.csv"
        _write_csv(csv_path, TABLE_HEADERS[table_name], rows)
        summary[table_name] = {
            "path": str(csv_path),
            "total_rows": len(rows),
            "clean_rows": len(rows),
            "dq_issues": 0,
        }
    return summary


def generate_dataset(
    output_dir: Path,
    seed: int = 42,
    num_sales: int = 4200,
) -> dict[str, Any]:
    """Generate full benchmark Indian supermarket CSVs (~10,000+ rows) with DQ scenarios."""
    rng = random.Random(seed)

    dq_report: dict[str, dict[str, int]] = {}

    # 1. Branches (12 clean + 1 duplicate DQ row)
    branch_rows: list[dict[str, Any]] = []
    branch_map: dict[str, BranchSeed] = {}
    for b in BRANCH_SEEDS:
        branch_map[b.branch_id] = b
        branch_rows.append(
            {
                "branch_id": b.branch_id,
                "branch_name": b.branch_name,
                "city": b.city,
                "region": b.region,
                "store_format": b.store_format,
                "floor_area_sqft": b.floor_area_sqft,
                "opening_date": b.opening_date,
                "manager_name": b.manager_name,
                "is_active": "true",
            }
        )
    # Controlled DQ: 1 duplicate + 1 whitespace/casing city variant on duplicate
    dup_branch = dict(branch_rows[0])
    branch_rows.append(dup_branch)
    dq_report["branches"] = {"clean_rows": len(BRANCH_SEEDS), "dq_issues": 1}

    # 2. Products (80 SKUs + controlled casing/whitespace & missing optional issues)
    product_rows: list[dict[str, Any]] = []
    product_map: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(PRODUCT_CATALOG, start=1):
        (
            name,
            category,
            sub_cat,
            brand,
            unit,
            cost,
            sell,
            gst,
            perishable,
            shelf_life,
        ) = item
        pid = f"PRD{idx:04d}"
        sku = f"SKU-IX-{idx:05d}"
        row = {
            "product_id": pid,
            "sku": sku,
            "product_name": name,
            "category": category,
            "sub_category": sub_cat,
            "brand": brand,
            "unit_of_measure": unit,
            "cost_price": f"{cost:.2f}",
            "selling_price": f"{sell:.2f}",
            "gst_rate": f"{gst:.2f}",
            "is_perishable": "true" if perishable else "false",
            "shelf_life_days": "" if shelf_life is None else str(shelf_life),
        }
        product_map[pid] = {
            "cost": cost,
            "sell": sell,
            "category": category,
            "perishable": perishable,
            "name": name,
        }
        product_rows.append(row)

    # Controlled DQ on products: inconsistent category casing/whitespace on 6 rows + 1 duplicate
    casing_variants = [
        "dairy & eggs",
        "FRESH PRODUCE",
        "  beverages  ",
        "Snacks & packaged",
        "bakery ",
        "personal CARE",
    ]
    for idx, variant in enumerate(casing_variants):
        target = product_rows[(idx * 11) % len(product_rows)]
        target["category"] = variant
    product_rows.append(dict(product_rows[4]))  # duplicate product row
    dq_report["products"] = {"clean_rows": len(PRODUCT_CATALOG), "dq_issues": 7}

    # 3. Sales & Sale Items (up to ~10,000 sale_items across 4,200 sales)
    branch_ids = [b.branch_id for b in BRANCH_SEEDS]
    branch_weights = [b.demand_factor for b in BRANCH_SEEDS]
    product_ids = list(product_map.keys())
    perishable_pids = [pid for pid, p in product_map.items() if p["perishable"]]

    sales_rows: list[dict[str, Any]] = []
    sale_items_rows: list[dict[str, Any]] = []
    valid_sales_index: list[dict[str, Any]] = []
    item_counter = 1

    # Track monthly sold & wasted quantities per (branch_id, product_id, month) for inventory
    sold_agg: dict[tuple[str, str, int], float] = {}
    wasted_agg: dict[tuple[str, str, int], float] = {}

    for s_idx in range(1, num_sales + 1):
        sale_id = f"SAL{s_idx:06d}"
        branch_id = _weighted_choice(rng, branch_ids, branch_weights)
        b_seed = branch_map[branch_id]
        sale_dt = _pick_date_in_2025(rng, MONTHLY_SALES_WEIGHTS)
        hour = rng.randint(8, 21)
        minute = rng.randint(0, 59)
        second = rng.randint(0, 59)
        sale_ts = datetime(sale_dt.year, sale_dt.month, sale_dt.day, hour, minute, second)

        payment = _weighted_choice(rng, PAYMENT_METHODS, PAYMENT_WEIGHTS)
        segment = _weighted_choice(rng, CUSTOMER_SEGMENTS, SEGMENT_WEIGHTS)

        # Hypermarkets have slightly larger baskets (2-4 items) than Express (1-3)
        if b_seed.store_format == "Hypermarket":
            n_items = rng.choices([1, 2, 3, 4], weights=[0.18, 0.34, 0.30, 0.18], k=1)[0]
        elif b_seed.store_format == "Supermarket":
            n_items = rng.choices([1, 2, 3, 4], weights=[0.24, 0.38, 0.28, 0.10], k=1)[0]
        else:
            n_items = rng.choices([1, 2, 3], weights=[0.38, 0.42, 0.20], k=1)[0]

        chosen_pids = rng.sample(product_ids, k=n_items)
        basket_gross = 0.0
        basket_discount = 0.0

        for pid in chosen_pids:
            p_info = product_map[pid]
            qty = rng.choice([1, 1, 1, 2, 2, 3]) if segment != "Bulk" else rng.choice([2, 3, 4, 5])
            unit_price = p_info["sell"]
            unit_cost = p_info["cost"]
            line_gross = round(qty * unit_price, 2)

            # Festive months (Oct/Nov) and Loyalty/Bulk get higher discounts
            discount_pct = 0.0
            if sale_dt.month in (10, 11) or segment in ("Loyalty", "Bulk"):
                discount_pct = rng.choice([0.0, 0.03, 0.05, 0.08, 0.10])
            elif rng.random() < 0.18:
                discount_pct = rng.choice([0.02, 0.05])
            line_disc = round(line_gross * discount_pct, 2)
            line_net = round(line_gross - line_disc, 2)
            line_cogs = round(qty * unit_cost, 2)

            basket_gross += line_gross
            basket_discount += line_disc

            key = (branch_id, pid, sale_dt.month)
            sold_agg[key] = sold_agg.get(key, 0.0) + qty

            sale_items_rows.append(
                {
                    "sale_item_id": f"SIT{item_counter:06d}",
                    "sale_id": sale_id,
                    "branch_id": branch_id,
                    "product_id": pid,
                    "sale_date": sale_dt.isoformat(),
                    "quantity": f"{qty:.3f}",
                    "unit_price": f"{unit_price:.2f}",
                    "unit_cost": f"{unit_cost:.2f}",
                    "discount_amount": f"{line_disc:.2f}",
                    "net_revenue": f"{line_net:.2f}",
                    "cogs": f"{line_cogs:.2f}",
                }
            )
            item_counter += 1

        basket_net = round(basket_gross - basket_discount, 2)
        sales_rows.append(
            {
                "sale_id": sale_id,
                "branch_id": branch_id,
                "sale_timestamp": sale_ts.strftime("%Y-%m-%d %H:%M:%S"),
                "payment_method": payment,
                "customer_segment": segment,
                "gross_amount": f"{basket_gross:.2f}",
                "discount_amount": f"{basket_discount:.2f}",
                "net_amount": f"{basket_net:.2f}",
                "total_items": str(n_items),
            }
        )
        valid_sales_index.append(
            {
                "sale_id": sale_id,
                "branch_id": branch_id,
                "sale_date": sale_dt,
                "product_ids": chosen_pids,
            }
        )

    # Inject controlled DQ issues into sales.csv (bad dates, type mismatches, missing values, duplicates, invalid FK)
    sales_dq_count = 0
    bad_sales = [
        {**sales_rows[10], "sale_id": "SAL900001", "sale_timestamp": "2025-13-45 25:61:00"},  # bad date
        {**sales_rows[20], "sale_id": "SAL900002", "sale_timestamp": "not-a-date"},  # bad date
        {**sales_rows[30], "sale_id": "SAL900003", "branch_id": "BR999"},  # invalid FK
        {**sales_rows[40], "sale_id": "SAL900004", "net_amount": "₹1,250.00", "total_items": "three"},  # type mismatch
        {**sales_rows[50], "sale_id": "SAL900005", "gross_amount": "", "net_amount": ""},  # missing required numeric
        {**sales_rows[60], "sale_id": "SAL900006", "payment_method": "  upi ", "customer_segment": ""},  # casing + missing optional
        dict(sales_rows[5]),  # duplicate sale_id
        dict(sales_rows[15]),  # duplicate sale_id
        {**sales_rows[70], "sale_id": "SAL900007", "sale_timestamp": "15-08-2025 14:20:00"},  # non-ISO date format
        {**sales_rows[80], "sale_id": "SAL900008", "branch_id": ""},  # missing required FK
    ]
    sales_rows.extend(bad_sales)
    sales_dq_count += len(bad_sales)
    dq_report["sales"] = {"clean_rows": num_sales, "dq_issues": sales_dq_count}

    # Inject controlled DQ issues into sale_items.csv (keeping total <= 10,000 rows)
    clean_sale_item_count = len(sale_items_rows)
    bad_sale_items = [
        {**sale_items_rows[5], "sale_item_id": "SIT900001", "sale_date": "31/02/2025"},  # bad date
        {**sale_items_rows[15], "sale_item_id": "SIT900002", "product_id": "PRD9999"},  # invalid product FK
        {**sale_items_rows[25], "sale_item_id": "SIT900003", "sale_id": "SAL999999"},  # invalid sale FK
        {**sale_items_rows[35], "sale_item_id": "SIT900004", "quantity": "abc", "net_revenue": "N/A"},  # type mismatch
        {**sale_items_rows[45], "sale_item_id": "SIT900005", "unit_price": "", "cogs": ""},  # missing numeric
        dict(sale_items_rows[12]),  # duplicate sale_item_id
        dict(sale_items_rows[24]),  # duplicate sale_item_id
        {**sale_items_rows[55], "sale_item_id": "SIT900006", "branch_id": "BR999"},  # invalid branch FK
    ]
    # Trim clean items slightly only if adding bad rows would push above 10,000
    max_total_items = 10000
    if len(sale_items_rows) + len(bad_sale_items) > max_total_items:
        # Keep clean items under limit while preserving valid sale_item integrity
        sale_items_rows = sale_items_rows[: max_total_items - len(bad_sale_items)]
        clean_sale_item_count = len(sale_items_rows)
    sale_items_rows.extend(bad_sale_items)
    dq_report["sale_items"] = {
        "clean_rows": clean_sale_item_count,
        "dq_issues": len(bad_sale_items),
    }

    # 4. Wastage (~1,400 clean rows + 8 controlled DQ rows)
    wastage_reasons = [
        "Expired",
        "Spoilage",
        "Damaged",
        "Handling Loss",
        "Quality Rejection",
    ]
    wastage_reason_weights = [0.42, 0.28, 0.14, 0.10, 0.06]
    wastage_rows: list[dict[str, Any]] = []
    num_wastage = 1400
    wastage_branch_weights = [b.wastage_risk for b in BRANCH_SEEDS]

    for w_idx in range(1, num_wastage + 1):
        branch_id = _weighted_choice(rng, branch_ids, wastage_branch_weights)
        # 80% of wastage comes from perishables
        pid = rng.choice(perishable_pids) if rng.random() < 0.80 else rng.choice(product_ids)
        w_date = _pick_date_in_2025(rng, MONTHLY_WASTAGE_WEIGHTS)
        qty_w = round(rng.uniform(1.0, 14.0), 3)
        u_cost = product_map[pid]["cost"]
        w_val = round(qty_w * u_cost, 2)
        reason = _weighted_choice(rng, wastage_reasons, wastage_reason_weights)

        key = (branch_id, pid, w_date.month)
        wasted_agg[key] = wasted_agg.get(key, 0.0) + qty_w

        wastage_rows.append(
            {
                "wastage_id": f"WST{w_idx:06d}",
                "branch_id": branch_id,
                "product_id": pid,
                "wastage_date": w_date.isoformat(),
                "quantity_wasted": f"{qty_w:.3f}",
                "unit_cost": f"{u_cost:.2f}",
                "wastage_value": f"{w_val:.2f}",
                "reason": reason,
                "recorded_by": rng.choice(STAFF_NAMES),
            }
        )

    bad_wastage = [
        {**wastage_rows[2], "wastage_id": "WST900001", "wastage_date": "2025-02-30"},  # bad date
        {**wastage_rows[4], "wastage_id": "WST900002", "product_id": "PRD0000"},  # invalid FK
        {**wastage_rows[6], "wastage_id": "WST900003", "quantity_wasted": "five"},  # type mismatch
        {**wastage_rows[8], "wastage_id": "WST900004", "reason": "  expired ", "recorded_by": ""},  # casing + missing optional
        {**wastage_rows[10], "wastage_id": "WST900005", "branch_id": "BR404"},  # invalid FK
        {**wastage_rows[12], "wastage_id": "WST900006", "wastage_value": ""},  # missing value
        dict(wastage_rows[0]),  # duplicate
        dict(wastage_rows[1]),  # duplicate
    ]
    wastage_rows.extend(bad_wastage)
    dq_report["wastage"] = {"clean_rows": num_wastage, "dq_issues": len(bad_wastage)}

    # 5. Inventory (monthly snapshots across 12 months x 12 branches x 16 sampled SKUs = 2,304 clean rows + 6 DQ rows)
    inventory_rows: list[dict[str, Any]] = []
    sampled_inv_pids = product_ids[::5]  # 16 representative SKUs across all 8 categories
    inv_counter = 1
    for b_id in branch_ids:
        for pid in sampled_inv_pids:
            u_cost = product_map[pid]["cost"]
            is_perish = product_map[pid]["perishable"]
            closing_prev = float(rng.randint(35, 90) if is_perish else rng.randint(60, 160))
            reorder_lvl = 25.0 if is_perish else 40.0
            for month in range(1, 13):
                snap_day = 28 if month == 2 else (30 if month in (4, 6, 9, 11) else 31)
                snap_date = date(2025, month, snap_day)
                sold_q = round(sold_agg.get((b_id, pid, month), rng.uniform(8.0, 28.0)), 3)
                wasted_q = round(wasted_agg.get((b_id, pid, month), rng.uniform(0.0, 4.0) if is_perish else 0.0), 3)
                opening_q = round(closing_prev, 3)
                received_q = round(max(0.0, sold_q + wasted_q + rng.uniform(-10.0, 22.0)), 3)
                closing_q = round(max(0.0, opening_q + received_q - sold_q - wasted_q), 3)
                closing_prev = closing_q
                stock_val = round(closing_q * u_cost, 2)

                inventory_rows.append(
                    {
                        "inventory_id": f"INV{inv_counter:06d}",
                        "branch_id": b_id,
                        "product_id": pid,
                        "snapshot_date": snap_date.isoformat(),
                        "opening_stock": f"{opening_q:.3f}",
                        "received_qty": f"{received_q:.3f}",
                        "sold_qty": f"{sold_q:.3f}",
                        "wasted_qty": f"{wasted_q:.3f}",
                        "closing_stock": f"{closing_q:.3f}",
                        "reorder_level": f"{reorder_lvl:.3f}",
                        "stock_value": f"{stock_val:.2f}",
                    }
                )
                inv_counter += 1

    clean_inv_count = len(inventory_rows)
    bad_inventory = [
        {**inventory_rows[3], "inventory_id": "INV900001", "snapshot_date": "2025/99/01"},  # bad date
        {**inventory_rows[7], "inventory_id": "INV900002", "branch_id": "BR999"},  # invalid FK
        {**inventory_rows[11], "inventory_id": "INV900003", "closing_stock": "N/A"},  # type mismatch
        {**inventory_rows[15], "inventory_id": "INV900004", "stock_value": ""},  # missing value
        dict(inventory_rows[0]),  # duplicate
        dict(inventory_rows[2]),  # duplicate
    ]
    inventory_rows.extend(bad_inventory)
    dq_report["inventory"] = {"clean_rows": clean_inv_count, "dq_issues": len(bad_inventory)}

    # 6. Complaints (~850 clean rows + 8 controlled DQ rows)
    issue_categories = [
        "Expired Item",
        "Damaged Packaging",
        "Quality Issue",
        "Billing Discrepancy",
        "Missing Item",
        "Staff Behaviour",
    ]
    issue_weights = [0.26, 0.20, 0.24, 0.13, 0.10, 0.07]
    severities = ["Low", "Medium", "High", "Critical"]
    sev_weights = [0.28, 0.42, 0.22, 0.08]
    statuses = ["Resolved", "Resolved", "In Progress", "Open", "Escalated"]
    channels = ["In-Store", "App", "Phone", "Email"]
    channel_weights = [0.40, 0.36, 0.16, 0.08]

    complaints_rows: list[dict[str, Any]] = []
    valid_complaints_index: list[dict[str, Any]] = []
    num_complaints = 850

    for c_idx in range(1, num_complaints + 1):
        linked_sale = rng.choice(valid_sales_index)
        c_id = f"CMP{c_idx:06d}"
        branch_id = linked_sale["branch_id"]
        issue = _weighted_choice(rng, issue_categories, issue_weights)
        pid = (
            rng.choice(linked_sale["product_ids"])
            if issue not in ("Billing Discrepancy", "Staff Behaviour")
            else ""
        )
        c_date = linked_sale["sale_date"] + timedelta(days=rng.randint(0, 3))
        if c_date.year > 2025:
            c_date = date(2025, 12, 31)
        severity = _weighted_choice(rng, severities, sev_weights)
        status_val = rng.choice(statuses)
        res_hours = (
            f"{rng.uniform(1.5, 48.0):.2f}"
            if status_val == "Resolved"
            else ""
        )
        complaints_rows.append(
            {
                "complaint_id": c_id,
                "branch_id": branch_id,
                "product_id": pid,
                "sale_id": linked_sale["sale_id"],
                "complaint_date": c_date.isoformat(),
                "issue_category": issue,
                "severity": severity,
                "status": status_val,
                "channel": _weighted_choice(rng, channels, channel_weights),
                "resolution_hours": res_hours,
                "description": COMPLAINT_DESCRIPTIONS[issue],
            }
        )
        if pid:
            valid_complaints_index.append(
                {
                    "complaint_id": c_id,
                    "branch_id": branch_id,
                    "product_id": pid,
                    "sale_id": linked_sale["sale_id"],
                    "complaint_date": c_date,
                }
            )

    bad_complaints = [
        {**complaints_rows[1], "complaint_id": "CMP900001", "complaint_date": "invalid-date"},  # bad date
        {**complaints_rows[3], "complaint_id": "CMP900002", "branch_id": "BR999"},  # invalid FK
        {**complaints_rows[5], "complaint_id": "CMP900003", "sale_id": "SAL999999"},  # invalid FK
        {**complaints_rows[7], "complaint_id": "CMP900004", "resolution_hours": "two days"},  # type mismatch
        {**complaints_rows[9], "complaint_id": "CMP900005", "issue_category": "expired item ", "severity": "HIGH"},  # casing
        {**complaints_rows[11], "complaint_id": "CMP900006", "complaint_date": ""},  # missing required date
        dict(complaints_rows[0]),  # duplicate
        dict(complaints_rows[2]),  # duplicate
    ]
    complaints_rows.extend(bad_complaints)
    dq_report["complaints"] = {"clean_rows": num_complaints, "dq_issues": len(bad_complaints)}

    # 7. Replacements (~520 clean rows + 7 controlled DQ rows)
    replacement_reasons = [
        "Expired on Purchase",
        "Defective",
        "Damaged in Transit",
        "Wrong Item",
    ]
    replacements_rows: list[dict[str, Any]] = []
    num_replacements = 520

    for r_idx in range(1, num_replacements + 1):
        if valid_complaints_index and rng.random() < 0.72:
            cmp_ref = rng.choice(valid_complaints_index)
            branch_id = cmp_ref["branch_id"]
            pid = cmp_ref["product_id"]
            sale_id = cmp_ref["sale_id"]
            complaint_id = cmp_ref["complaint_id"]
            rep_date = cmp_ref["complaint_date"] + timedelta(days=rng.randint(0, 2))
        else:
            sale_ref = rng.choice(valid_sales_index)
            branch_id = sale_ref["branch_id"]
            pid = rng.choice(sale_ref["product_ids"])
            sale_id = sale_ref["sale_id"]
            complaint_id = ""
            rep_date = sale_ref["sale_date"] + timedelta(days=rng.randint(0, 2))

        if rep_date.year > 2025:
            rep_date = date(2025, 12, 31)

        p_info = product_map[pid]
        qty_rep = float(rng.choice([1, 1, 1, 2]))
        u_cost = p_info["cost"]
        u_price = p_info["sell"]
        rep_val = round(qty_rep * u_cost, 2)
        reason = rng.choice(replacement_reasons)
        # ~35% of replacements have returned item simultaneously written off in wastage
        also_wastage = "true" if (reason in ("Expired on Purchase", "Defective") and rng.random() < 0.55) else "false"

        replacements_rows.append(
            {
                "replacement_id": f"REP{r_idx:06d}",
                "branch_id": branch_id,
                "product_id": pid,
                "sale_id": sale_id,
                "complaint_id": complaint_id,
                "replacement_date": rep_date.isoformat(),
                "quantity_replaced": f"{qty_rep:.3f}",
                "unit_cost": f"{u_cost:.2f}",
                "unit_price": f"{u_price:.2f}",
                "replacement_value": f"{rep_val:.2f}",
                "reason": reason,
                "also_logged_as_wastage": also_wastage,
            }
        )

    bad_replacements = [
        {**replacements_rows[1], "replacement_id": "REP900001", "replacement_date": "2025-15-99"},  # bad date
        {**replacements_rows[3], "replacement_id": "REP900002", "product_id": "PRD9999"},  # invalid FK
        {**replacements_rows[5], "replacement_id": "REP900003", "complaint_id": "CMP999999"},  # invalid FK
        {**replacements_rows[7], "replacement_id": "REP900004", "quantity_replaced": "one", "replacement_value": "NaN"},  # type mismatch
        {**replacements_rows[9], "replacement_id": "REP900005", "branch_id": "BR999"},  # invalid FK
        dict(replacements_rows[0]),  # duplicate
        dict(replacements_rows[2]),  # duplicate
    ]
    replacements_rows.extend(bad_replacements)
    dq_report["replacements"] = {"clean_rows": num_replacements, "dq_issues": len(bad_replacements)}

    datasets: dict[str, list[dict[str, Any]]] = {
        "branches": branch_rows,
        "products": product_rows,
        "sales": sales_rows,
        "sale_items": sale_items_rows,
        "inventory": inventory_rows,
        "wastage": wastage_rows,
        "complaints": complaints_rows,
        "replacements": replacements_rows,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    for table_name, rows in datasets.items():
        csv_path = output_dir / f"{table_name}.csv"
        _write_csv(csv_path, TABLE_HEADERS[table_name], rows)
        summary[table_name] = {
            "path": str(csv_path),
            "total_rows": len(rows),
            **dq_report[table_name],
        }

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate InsightX Indian supermarket sample CSVs (max 5 rows) or full benchmark CSVs."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated CSV files.",
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "bulk"),
        default="sample",
        help="sample: max-5-row CSVs with '/' separated multi-option values; bulk: ~4,200 sales / ~9,500+ items benchmark CSVs.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible bulk dataset generation.",
    )
    parser.add_argument(
        "--num-sales",
        type=int,
        default=4200,
        help="Number of clean sales transactions to generate in bulk mode.",
    )
    args = parser.parse_args()

    if args.mode == "sample":
        summary = generate_sample_files(output_dir=args.output_dir)
    else:
        summary = generate_dataset(
            output_dir=args.output_dir,
            seed=args.seed,
            num_sales=args.num_sales,
        )
    print(f"InsightX Data Generation Summary (mode={args.mode})")
    print("=" * 60)
    for table_name, info in summary.items():
        print(
            f"{table_name:14s} | total={info['total_rows']:5d} | "
            f"clean={info['clean_rows']:5d} | dq_issues={info['dq_issues']:2d}"
        )


if __name__ == "__main__":
    main()
