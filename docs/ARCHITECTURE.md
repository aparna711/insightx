# InsightX — System Architecture & Technical Specification

> **Tagline:** *Turn business data into clarity*
> **Domain:** Indian Supermarket Business Intelligence & Decision Support Platform
> **Currency:** INR (`₹`) | **Target Cities:** Mumbai, Pune, Delhi, Bengaluru

---

## 1. Repository & Folder Structure

```text
insightx/
├── README.md
├── LICENSE
├── .gitignore
├── docs/
│   └── ARCHITECTURE.md                 # System architecture, schema, formulas, API contract
├── backend/
│   ├── requirements.txt                # Python dependencies (FastAPI, SQLAlchemy, PyMySQL, SciPy, google-genai)
│   ├── .env.example                    # Environment template (DATABASE_URL, GEMINI_API_KEY, CORS_ORIGINS)
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py                   # Pydantic Settings configuration loader
│   │   ├── database.py                 # SQLAlchemy engine, session factory, Base, get_db dependency
│   │   ├── models.py                   # ORM models for all 10 relational tables
│   │   ├── main.py                     # FastAPI entrypoint, CORS middleware, /api/health, startup DDL
│   │   ├── schemas/                    # [Stage 2+] Pydantic request/response DTOs
│   │   ├── services/                   # [Stage 2+] Ingestion/cleaning, KPI engine, SciPy stats, Gemini AI
│   │   └── routers/                    # [Stage 2+] /api/uploads, /api/analytics, /api/statistics, /api/ai
│   └── tests/                          # [Stage 2+] Pytest integration & unit test suite
├── frontend/                           # [Stage 3+] React + TypeScript + Vite + Tailwind CSS UI
│   ├── package.json
│   ├── index.html
│   └── src/
│       ├── api/                        # Typed API client
│       ├── components/                 # KPI cards, charts, data quality inspector, AI analyst drawer
│       ├── pages/                      # Dashboard, Upload Center, Branch Deep-Dive, Statistics, AI Analyst
│       └── App.tsx
└── sample_data_generator/
    ├── README.md                       # Column specs, FK relationships, upload order
    ├── generate_data.py                # 5-row '/' sample generator (--mode sample) & bulk generator (--mode bulk)
    └── output/                         # Generated 5-row sample CSVs (created by generate_data.py)
        ├── branches.csv
        ├── products.csv
        ├── sales.csv
        ├── sale_items.csv
        ├── inventory.csv
        ├── wastage.csv
        ├── complaints.csv
        └── replacements.csv
```

---

## 2. MySQL Relational Schema

All tables use `InnoDB` with `utf8mb4` collation. String columns define explicit `VARCHAR` lengths for full MySQL 8.0+ compatibility.

### 2.1 Entity-Relationship Diagram

```mermaid
erDiagram
    branches ||--o{ sales : "records"
    branches ||--o{ sale_items : "tracks"
    branches ||--o{ inventory : "holds"
    branches ||--o{ wastage : "incurs"
    branches ||--o{ complaints : "receives"
    branches ||--o{ replacements : "issues"
    products ||--o{ sale_items : "sold_in"
    products ||--o{ inventory : "stocked_as"
    products ||--o{ wastage : "lost_in"
    products ||--o{ complaints : "subject_of"
    products ||--o{ replacements : "replaced_in"
    sales ||--o{ sale_items : "contains"
    sales ||--o{ complaints : "referenced_by"
    sales ||--o{ replacements : "referenced_by"
    complaints ||--o{ replacements : "resolved_via"
    upload_batches ||--o{ upload_batch_records : "audits"
```

### 2.2 Table Definitions

#### 1. `branches`
Master table of physical supermarket stores.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `branch_id` | `VARCHAR(32)` | `PRIMARY KEY` | Unique store code (e.g., `BR001`) |
| `branch_name` | `VARCHAR(120)` | `NOT NULL` | Store display name |
| `city` | `VARCHAR(64)` | `NOT NULL, INDEX` | `Mumbai`, `Pune`, `Delhi`, or `Bengaluru` |
| `region` | `VARCHAR(64)` | `NOT NULL` | `West`, `North`, or `South` |
| `store_format` | `VARCHAR(40)` | `NOT NULL` | `Hypermarket`, `Supermarket`, or `Express` |
| `floor_area_sqft` | `INT` | `NOT NULL` | Retail floor area in square feet |
| `opening_date` | `DATE` | `NOT NULL` | Store launch date |
| `manager_name` | `VARCHAR(100)` | `NULL` | Store manager full name |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Operational status |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

#### 2. `products`
Master SKU catalog with baseline pricing, cost, and perishability attributes.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `product_id` | `VARCHAR(32)` | `PRIMARY KEY` | Unique product identifier (e.g., `PRD0001`) |
| `sku` | `VARCHAR(64)` | `NOT NULL, UNIQUE, INDEX` | Stock-keeping unit barcode/code |
| `product_name` | `VARCHAR(180)` | `NOT NULL` | Product display title |
| `category` | `VARCHAR(80)` | `NOT NULL, INDEX` | Normalized top-level category |
| `sub_category` | `VARCHAR(80)` | `NULL` | Secondary category |
| `brand` | `VARCHAR(80)` | `NOT NULL` | Manufacturer or private-label brand |
| `unit_of_measure` | `VARCHAR(24)` | `NOT NULL` | `kg`, `litre`, `pack`, `piece`, `bottle` |
| `cost_price` | `DECIMAL(12,2)` | `NOT NULL` | Standard unit COGS (`₹`) |
| `selling_price` | `DECIMAL(12,2)` | `NOT NULL` | Standard unit MRP / selling price (`₹`) |
| `gst_rate` | `DECIMAL(5,2)` | `NOT NULL, DEFAULT 5.00` | Applicable GST percentage |
| `is_perishable` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Perishability flag |
| `shelf_life_days` | `INT` | `NULL` | Expected shelf life in days |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

#### 3. `sales`
Transaction-level POS basket headers.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `sale_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique POS receipt ID (e.g., `SAL000001`) |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Selling branch |
| `sale_timestamp` | `DATETIME` | `NOT NULL, INDEX` | Transaction timestamp |
| `payment_method` | `VARCHAR(32)` | `NOT NULL` | `UPI`, `Card`, `Cash`, `Wallet` |
| `customer_segment` | `VARCHAR(32)` | `NULL` | `Regular`, `Loyalty`, `Walk-in`, `Bulk` |
| `gross_amount` | `DECIMAL(14,2)` | `NOT NULL` | Pre-discount basket total (`₹`) |
| `discount_amount` | `DECIMAL(12,2)` | `NOT NULL, DEFAULT 0.00` | Total discount applied (`₹`) |
| `net_amount` | `DECIMAL(14,2)` | `NOT NULL` | `gross_amount - discount_amount` (`₹`) |
| `total_items` | `INT` | `NOT NULL, DEFAULT 0` | Line item count in basket |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_sales_branch_timestamp (branch_id, sale_timestamp)`.

#### 4. `sale_items`
Line-item granularity for SKU-level revenue and COGS computation.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `sale_item_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique line-item ID (e.g., `SIT000001`) |
| `sale_id` | `VARCHAR(36)` | `NOT NULL, FK -> sales(sale_id), INDEX` | Parent sale transaction |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Store branch |
| `product_id` | `VARCHAR(32)` | `NOT NULL, FK -> products(product_id), INDEX` | Sold product |
| `sale_date` | `DATE` | `NOT NULL, INDEX` | Calendar date of sale |
| `quantity` | `DECIMAL(12,3)` | `NOT NULL` | Units sold |
| `unit_price` | `DECIMAL(12,2)` | `NOT NULL` | Realized unit selling price (`₹`) |
| `unit_cost` | `DECIMAL(12,2)` | `NOT NULL` | Unit COGS at sale time (`₹`) |
| `discount_amount` | `DECIMAL(12,2)` | `NOT NULL, DEFAULT 0.00` | Line-level discount (`₹`) |
| `net_revenue` | `DECIMAL(14,2)` | `NOT NULL` | `quantity * unit_price - discount_amount` (`₹`) |
| `cogs` | `DECIMAL(14,2)` | `NOT NULL` | `quantity * unit_cost` (`₹`) |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_sale_items_branch_date (branch_id, sale_date)`, `ix_sale_items_product_date (product_id, sale_date)`.

#### 5. `inventory`
Periodic (monthly/weekly) branch-product stock ledger snapshots.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `inventory_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique snapshot ID (e.g., `INV000001`) |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Store branch |
| `product_id` | `VARCHAR(32)` | `NOT NULL, FK -> products(product_id), INDEX` | Product SKU |
| `snapshot_date` | `DATE` | `NOT NULL, INDEX` | Snapshot date |
| `opening_stock` | `DECIMAL(12,3)` | `NOT NULL` | Opening units |
| `received_qty` | `DECIMAL(12,3)` | `NOT NULL, DEFAULT 0.000` | Restocked units |
| `sold_qty` | `DECIMAL(12,3)` | `NOT NULL, DEFAULT 0.000` | Units sold in period |
| `wasted_qty` | `DECIMAL(12,3)` | `NOT NULL, DEFAULT 0.000` | Units written off in period |
| `closing_stock` | `DECIMAL(12,3)` | `NOT NULL` | Closing units |
| `reorder_level` | `DECIMAL(12,3)` | `NOT NULL` | Safety stock threshold |
| `stock_value` | `DECIMAL(14,2)` | `NOT NULL` | Closing stock value at cost (`₹`) |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_inventory_branch_prod_date (branch_id, product_id, snapshot_date)`.

#### 6. `wastage`
Shrinkage, expiry, spoilage, and handling loss events valued at cost.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `wastage_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique wastage log ID (e.g., `WST000001`) |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Store branch |
| `product_id` | `VARCHAR(32)` | `NOT NULL, FK -> products(product_id), INDEX` | Wasted product |
| `wastage_date` | `DATE` | `NOT NULL, INDEX` | Date wastage was logged |
| `quantity_wasted` | `DECIMAL(12,3)` | `NOT NULL` | Units wasted |
| `unit_cost` | `DECIMAL(12,2)` | `NOT NULL` | Unit COGS at write-off (`₹`) |
| `wastage_value` | `DECIMAL(14,2)` | `NOT NULL` | `quantity_wasted * unit_cost` (`₹`) |
| `reason` | `VARCHAR(64)` | `NOT NULL` | `Expired`, `Damaged`, `Spoilage`, `Handling Loss`, `Quality Rejection` |
| `recorded_by` | `VARCHAR(100)` | `NULL` | Staff name or supervisor ID |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_wastage_branch_date (branch_id, wastage_date)`.

#### 7. `complaints`
Customer service tickets linked to branches, and optionally to products and sales.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `complaint_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique complaint ID (e.g., `CMP000001`) |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Store branch |
| `product_id` | `VARCHAR(32)` | `NULL, FK -> products(product_id), INDEX` | Product if SKU-specific |
| `sale_id` | `VARCHAR(36)` | `NULL, FK -> sales(sale_id), INDEX` | Originating receipt if known |
| `complaint_date` | `DATE` | `NOT NULL, INDEX` | Date filed |
| `issue_category` | `VARCHAR(64)` | `NOT NULL` | `Expired Item`, `Damaged Packaging`, `Billing Discrepancy`, `Missing Item`, `Quality Issue`, `Staff Behaviour` |
| `severity` | `VARCHAR(24)` | `NOT NULL` | `Low`, `Medium`, `High`, `Critical` |
| `status` | `VARCHAR(24)` | `NOT NULL` | `Open`, `In Progress`, `Resolved`, `Escalated` |
| `channel` | `VARCHAR(32)` | `NOT NULL` | `In-Store`, `App`, `Phone`, `Email` |
| `resolution_hours` | `DECIMAL(8,2)` | `NULL` | Time to resolution in hours |
| `description` | `TEXT` | `NULL` | Customer issue summary |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_complaints_branch_date (branch_id, complaint_date)`.

#### 8. `replacements`
Customer product replacements issued due to defects, expiry at purchase, or wrong delivery.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `replacement_id` | `VARCHAR(36)` | `PRIMARY KEY` | Unique replacement ID (e.g., `REP000001`) |
| `branch_id` | `VARCHAR(32)` | `NOT NULL, FK -> branches(branch_id), INDEX` | Store branch |
| `product_id` | `VARCHAR(32)` | `NOT NULL, FK -> products(product_id), INDEX` | Replaced product |
| `sale_id` | `VARCHAR(36)` | `NULL, FK -> sales(sale_id), INDEX` | Original sale reference |
| `complaint_id` | `VARCHAR(36)` | `NULL, FK -> complaints(complaint_id), INDEX` | Linked complaint ticket |
| `replacement_date` | `DATE` | `NOT NULL, INDEX` | Date replacement issued |
| `quantity_replaced` | `DECIMAL(12,3)` | `NOT NULL` | Units replaced |
| `unit_cost` | `DECIMAL(12,2)` | `NOT NULL` | Unit COGS of replacement stock (`₹`) |
| `unit_price` | `DECIMAL(12,2)` | `NOT NULL` | Retail selling price of unit (`₹`) |
| `replacement_value` | `DECIMAL(14,2)` | `NOT NULL` | `quantity_replaced * unit_cost` (`₹`) |
| `reason` | `VARCHAR(64)` | `NOT NULL` | `Defective`, `Expired on Purchase`, `Wrong Item`, `Damaged in Transit` |
| `also_logged_as_wastage` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | `TRUE` if the returned item was already written off in `wastage` (prevents double-counting in Operational Loss) |
| `upload_batch_id` | `VARCHAR(36)` | `NULL, FK -> upload_batches(batch_id) ON DELETE SET NULL, INDEX` | Originating CSV upload batch |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Row creation timestamp |

Indexes: `ix_replacements_branch_date (branch_id, replacement_date)`.

#### 9. `upload_batches`
Tracks every CSV ingestion job, summary counts, and status.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `batch_id` | `VARCHAR(36)` | `PRIMARY KEY` | UUID for the upload batch |
| `entity_type` | `VARCHAR(40)` | `NOT NULL, INDEX` | Target table (`branches`, `products`, `sales`, `sale_items`, `inventory`, `wastage`, `complaints`, `replacements`) |
| `filename` | `VARCHAR(255)` | `NOT NULL` | Uploaded filename |
| `file_size_bytes` | `INT` | `NOT NULL` | Payload size in bytes |
| `status` | `VARCHAR(24)` | `NOT NULL, INDEX` | `pending`, `processing`, `completed`, `completed_with_errors`, `failed` |
| `total_rows` | `INT` | `NOT NULL, DEFAULT 0` | Total rows parsed from CSV |
| `cleaned_rows` | `INT` | `NOT NULL, DEFAULT 0` | Valid rows after cleaning |
| `inserted_rows` | `INT` | `NOT NULL, DEFAULT 0` | Rows committed to target table |
| `rejected_rows` | `INT` | `NOT NULL, DEFAULT 0` | Rows rejected by validation or FK checks |
| `duplicate_rows` | `INT` | `NOT NULL, DEFAULT 0` | Duplicate rows detected and skipped |
| `error_summary` | `JSON` | `NULL` | Aggregated error counts by rule |
| `uploaded_by` | `VARCHAR(100)` | `NULL` | Uploader identifier |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP, INDEX` | Batch start timestamp |
| `completed_at` | `DATETIME` | `NULL` | Batch completion timestamp |

#### 10. `upload_batch_records`
Row-level audit log capturing original, cleaned, and rejected records for full data lineage.

| Column | MySQL Type | Constraints | Description |
|---|---|---|---|
| `record_id` | `BIGINT` | `PRIMARY KEY, AUTO_INCREMENT` | Surrogate audit key |
| `batch_id` | `VARCHAR(36)` | `NOT NULL, FK -> upload_batches(batch_id) ON DELETE CASCADE, INDEX` | Parent upload batch |
| `row_number` | `INT` | `NOT NULL` | 1-based CSV data row number |
| `record_status` | `VARCHAR(24)` | `NOT NULL, INDEX` | `cleaned`, `rejected`, or `duplicate` |
| `target_record_id` | `VARCHAR(64)` | `NULL, INDEX` | Target PK if accepted |
| `original_payload` | `JSON` | `NOT NULL` | Raw CSV row dictionary before cleaning |
| `cleaned_payload` | `JSON` | `NULL` | Normalized row dictionary after cleaning |
| `rejection_reasons` | `JSON` | `NULL` | Structured list of validation/FK failure reasons |
| `transformations_applied` | `JSON` | `NULL` | List of auto-cleaning operations performed |
| `created_at` | `DATETIME` | `NOT NULL, DEFAULT CURRENT_TIMESTAMP` | Audit creation timestamp |

Indexes: `ix_batch_records_batch_status (batch_id, record_status)`.

---

## 3. Exact Financial & Operational Metric Formulas

> **Accounting Guardrail:** InsightX tracks **Gross Profit** (`Net Revenue - COGS`). Store operating expenses (rent, payroll, utilities, marketing) are not modeled in transactional tables, so **Gross Profit must NEVER be labeled or reported as Net Profit**.

Let $S$ be the filtered set of `sales`, $I$ be the filtered set of `sale_items`, $W$ be `wastage`, $C$ be `complaints`, and $R$ be `replacements` over a given scope (date range, branch, city, or category).

### 3.1 Net Revenue (After Discounts)
- **At line-item (`sale_items`) granularity:**
  $$\text{Net Revenue} = \sum_{i \in I} \left(\text{quantity}_i \times \text{unit\_price}_i - \text{discount\_amount}_i\right) = \sum_{i \in I} \text{net\_revenue}_i$$
- **At basket (`sales`) granularity:**
  $$\text{Net Revenue} = \sum_{s \in S} \left(\text{gross\_amount}_s - \text{discount\_amount}_s\right) = \sum_{s \in S} \text{net\_amount}_s$$

### 3.2 Cost of Goods Sold (COGS) & Gross Profit
- **COGS:**
  $$\text{COGS} = \sum_{i \in I} \left(\text{quantity}_i \times \text{unit\_cost}_i\right) = \sum_{i \in I} \text{cogs}_i$$
- **Gross Profit:**
  $$\text{Gross Profit} = \text{Net Revenue} - \text{COGS}$$
- **Gross Margin (%):**
  $$\text{Gross Margin (\%)} = \begin{cases} \dfrac{\text{Gross Profit}}{\text{Net Revenue}} \times 100 & \text{if } \text{Net Revenue} > 0 \\ 0 & \text{otherwise} \end{cases}$$

### 3.3 Wastage Value
$$\text{Wastage Value} = \sum_{w \in W} \left(\text{quantity\_wasted}_w \times \text{unit\_cost}_w\right) = \sum_{w \in W} \text{wastage\_value}_w$$

### 3.4 Replacement Value
$$\text{Replacement Value} = \sum_{r \in R} \left(\text{quantity\_replaced}_r \times \text{unit\_cost}_r\right) = \sum_{r \in R} \text{replacement\_value}_r$$

### 3.5 Operational Loss (Without Double-Counting)
When a defective or expired returned item is replaced for a customer **and** the returned physical unit is also written off in `wastage`, summing total `Wastage Value` and total `Replacement Value` would count the same lost inventory cost twice.

Each replacement row carries `also_logged_as_wastage`:
- When `also_logged_as_wastage = TRUE`, the cost of that returned item is already captured in `wastage.wastage_value`.
- When `also_logged_as_wastage = FALSE`, the replacement represents incremental unrecorded stock loss.

$$\text{Incremental Replacement Loss} = \sum_{\substack{r \in R \\ r.\text{also\_logged\_as\_wastage} = \text{FALSE}}} \text{replacement\_value}_r$$

$$\text{Operational Loss} = \text{Wastage Value} + \text{Incremental Replacement Loss}$$

*(If `also_logged_as_wastage` is unknown in an external upload, ingestion defaults it to `FALSE`, or deduplicates if a matching `(branch_id, product_id, date)` wastage entry is explicitly linked.)*

### 3.6 Complaint Rate
Measured as complaints per 100 sale transactions (percentage):
$$\text{Complaint Rate (\%)} = \begin{cases} \dfrac{|C|}{|S|} \times 100 & \text{if } |S| > 0 \\ 0 & \text{otherwise} \end{cases}$$
*(Also reported as Complaints per 1,000 Transactions $= \text{Complaint Rate (\%)} \times 10$.)*

### 3.7 Wastage Rate
- **Financial Wastage Rate (%) (Primary):** Proportion of total depleted inventory cost (sold COGS + wasted cost) lost to wastage:
  $$\text{Wastage Rate (\%)} = \begin{cases} \dfrac{\text{Wastage Value}}{\text{COGS} + \text{Wastage Value}} \times 100 & \text{if } (\text{COGS} + \text{Wastage Value}) > 0 \\ 0 & \text{otherwise} \end{cases}$$
- **Unit Wastage Rate (%) (Secondary):**
  $$\text{Unit Wastage Rate (\%)} = \begin{cases} \dfrac{\sum_{w \in W} \text{quantity\_wasted}_w}{\sum_{i \in I} \text{quantity}_i + \sum_{w \in W} \text{quantity\_wasted}_w} \times 100 & \text{if denominator} > 0 \\ 0 & \text{otherwise} \end{cases}$$

---

## 4. REST API Contract

Base prefix: `/api`. All timestamps use ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`), dates use `YYYY-MM-DD`, and currency amounts are returned as floats/decimals in `INR`.

### 4.1 System Health

| Method | Endpoint | Description | Response |
|---|---|---|---|
| `GET` | `/api/health` | Liveness & DB connectivity check | `{"status": "ok", "database": "connected", "app": "InsightX", "version": "1.0.0"}` |

### 4.2 Upload & Data Cleaning Pipeline

| Method | Endpoint | Request / Query | Response |
|---|---|---|---|
| `POST` | `/api/uploads/{entity_type}` | Multipart `file` (`.csv`), optional `uploaded_by` | `201 Created` with `batch_id`, `status`, `total_rows`, `cleaned_rows`, `inserted_rows`, `rejected_rows`, `duplicate_rows`, `error_summary` |
| `GET` | `/api/uploads/batches` | Query: `entity_type`, `status`, `limit`, `offset` | Paginated list of `upload_batches` |
| `GET` | `/api/uploads/batches/{batch_id}` | Path: `batch_id` | Full batch metadata + error breakdown |
| `GET` | `/api/uploads/batches/{batch_id}/records` | Query: `record_status` (`cleaned`/`rejected`/`duplicate`), `limit`, `offset` | Row-level `original_payload`, `cleaned_payload`, `rejection_reasons`, `transformations_applied` |
| `GET` | `/api/samples/list` | None | List 5-row sample CSVs and required-column specs |
| `GET` | `/api/samples/download/{entity_type}` | Path: `entity_type` | `text/csv` 5-row sample CSV download |
| `GET` | `/api/samples/download-zip` | None | ZIP archive of all 8 sample CSVs |

### 4.3 Business Intelligence Analytics

Common optional filters across analytics endpoints: `start_date`, `end_date`, `branch_id`, `city`, `category`.

| Method | Endpoint | Description | Key Response Fields |
|---|---|---|---|
| `GET` | `/api/analytics/overview` | Executive KPI summary | `net_revenue`, `cogs`, `gross_profit`, `gross_margin_pct`, `wastage_value`, `replacement_value`, `operational_loss`, `wastage_rate_pct`, `complaint_rate_pct`, `total_transactions`, `total_complaints` |
| `GET` | `/api/analytics/timeseries` | Monthly/weekly/daily trend series (`granularity=day\|week\|month`) | Array of `{period, net_revenue, cogs, gross_profit, wastage_value, operational_loss, complaints_count}` |
| `GET` | `/api/analytics/branches` | Branch & city performance leaderboard | Per-branch revenue, gross profit, margin %, wastage rate %, complaint rate %, operational loss |
| `GET` | `/api/analytics/products` | Top/bottom SKUs by revenue, gross profit, wastage, and replacements (`limit`, `sort_by`) | Array of SKU metrics |
| `GET` | `/api/analytics/categories` | Category mix, margin contribution, and shrinkage | Array of category metrics |
| `GET` | `/api/analytics/operations` | Wastage reasons, complaint severity/status, replacement drivers, low-stock alerts | Breakdown aggregations & reorder alerts |

### 4.4 Statistical Analysis & Decision Support (SciPy / NumPy)

| Method | Endpoint | Request / Query | Response |
|---|---|---|---|
| `GET` | `/api/statistics/summary` | Filters: `start_date`, `end_date`, `branch_id`, `city` | Mean, median, std dev, IQR, skewness, kurtosis for basket size, daily revenue, wastage value, resolution hours |
| `GET` | `/api/statistics/anomalies` | Query: `metric` (`revenue`\|`wastage`\|`complaints`), `z_threshold` (default `2.5`) | Z-score & IQR outliers by branch/date with severity classification |
| `GET` | `/api/statistics/correlations` | Filters: `start_date`, `end_date`, `city` | Pearson $r$, Spearman $\rho$, and $p$-values across branch metrics (e.g., wastage rate vs complaint rate, discount % vs gross margin) |
| `GET` | `/api/statistics/branch-benchmark` | Query: `metric`, `group_by` (`city`\|`store_format`) | One-way ANOVA / Kruskal-Wallis $F$/$H$ statistic and $p$-value across cities or store formats |

### 4.5 AI Data Analyst (Gemini)

| Method | Endpoint | Request Body | Response |
|---|---|---|---|
| `POST` | `/api/ai/query` | `{"question": "...", "start_date": "...", "end_date": "...", "branch_id": "...", "city": "..."}` | `{"answer": "...", "sql_or_metrics_used": {...}, "charts": [...], "follow_up_questions": [...]}` |
| `GET` | `/api/ai/suggestions` | Optional `branch_id`, `city` | Context-aware recommended executive questions based on live anomalies |
