# InsightX Sample Data Generator & CSV Specifications

This folder provides a deterministic Indian supermarket dataset generator (`generate_data.py`). By default (`--mode sample`), it creates lightweight 5-row sample CSVs in `output/` containing all required columns and `/` separated option hints (e.g., `Mumbai/Pune/Delhi/Bengaluru`, `UPI/Card/Cash/Wallet`). Use `--mode bulk` to generate a ~10,000+ row benchmark dataset.

## Quick Start

```bash
# Generate 5-row sample CSVs into sample_data_generator/output/
python sample_data_generator/generate_data.py

# Optional: generate full ~10,000+ row benchmark dataset into a separate folder
python sample_data_generator/generate_data.py --mode bulk --output-dir sample_data_generator/bulk_output
```

---

## Upload Order (Foreign Key Dependencies)

Because MySQL enforces foreign key constraints across tables, CSVs must be uploaded in topological order:

| Step | CSV File | Parent Dependencies | Description |
|---|---|---|---|
| 1 | `branches.csv` | None | Store master across Mumbai, Pune, Delhi, Bengaluru |
| 2 | `products.csv` | None | Indian supermarket SKU catalog (8 categories, INR pricing) |
| 3 | `sales.csv` | `branches` | POS basket headers with gross, discount, and net revenue |
| 4 | `sale_items.csv` | `sales`, `branches`, `products` | Line-item sales carrying realized `unit_price` and `unit_cost` |
| 5 | `inventory.csv` | `branches`, `products` | Monthly opening/received/sold/wasted/closing stock ledger |
| 6 | `wastage.csv` | `branches`, `products` | Shrinkage, expiry, and spoilage write-offs valued at cost |
| 7 | `complaints.csv` | `branches`, `products` *(optional)*, `sales` *(optional)* | Customer service tickets across store/app/phone/email |
| 8 | `replacements.csv` | `branches`, `products`, `sales` *(optional)*, `complaints` *(optional)* | Replacements issued with `also_logged_as_wastage` flag |

---

## Column Reference by Table

### 1. `branches.csv`
- `branch_id` *(PK, string)*: Unique store ID (`BR001`–`BR012`)
- `branch_name` *(string)*: Store name
- `city` *(string)*: `Mumbai`, `Pune`, `Delhi`, or `Bengaluru`
- `region` *(string)*: `West`, `North`, or `South`
- `store_format` *(string)*: `Hypermarket`, `Supermarket`, or `Express`
- `floor_area_sqft` *(int)*: Store floor area
- `opening_date` *(date, YYYY-MM-DD)*: Store launch date
- `manager_name` *(string, optional)*: Store manager
- `is_active` *(boolean)*: `true` / `false`

### 2. `products.csv`
- `product_id` *(PK, string)*: Unique product ID (`PRD0001`–`PRD0080`)
- `sku` *(unique string)*: Barcode / SKU code
- `product_name` *(string)*: Display title
- `category` *(string)*: `Dairy & Eggs`, `Fresh Produce`, `Staples & Grains`, `Beverages`, `Snacks & Packaged`, `Bakery`, `Personal Care`, `Household & Cleaning`
- `sub_category` *(string, optional)*: Sub-category
- `brand` *(string)*: Brand name
- `unit_of_measure` *(string)*: `kg`, `litre`, `pack`, `bottle`, `piece`
- `cost_price` *(decimal)*: Standard unit COGS (`₹`)
- `selling_price` *(decimal)*: Standard unit selling price (`₹`)
- `gst_rate` *(decimal)*: GST percentage
- `is_perishable` *(boolean)*: `true` / `false`
- `shelf_life_days` *(int, optional)*: Expected shelf life in days

### 3. `sales.csv`
- `sale_id` *(PK, string)*: Transaction ID
- `branch_id` *(FK -> `branches.branch_id`)*
- `sale_timestamp` *(datetime, YYYY-MM-DD HH:MM:SS)*
- `payment_method` *(string)*: `UPI`, `Card`, `Cash`, `Wallet`
- `customer_segment` *(string, optional)*: `Regular`, `Loyalty`, `Walk-in`, `Bulk`
- `gross_amount` *(decimal)*: Pre-discount basket total (`₹`)
- `discount_amount` *(decimal)*: Basket discount (`₹`)
- `net_amount` *(decimal)*: `gross_amount - discount_amount` (`₹`)
- `total_items` *(int)*: Number of line items in basket

### 4. `sale_items.csv`
- `sale_item_id` *(PK, string)*
- `sale_id` *(FK -> `sales.sale_id`)*
- `branch_id` *(FK -> `branches.branch_id`)*
- `product_id` *(FK -> `products.product_id`)*
- `sale_date` *(date, YYYY-MM-DD)*
- `quantity` *(decimal)*: Units sold
- `unit_price` *(decimal)*: Selling price per unit (`₹`)
- `unit_cost` *(decimal)*: COGS per unit (`₹`)
- `discount_amount` *(decimal)*: Line discount (`₹`)
- `net_revenue` *(decimal)*: `quantity * unit_price - discount_amount` (`₹`)
- `cogs` *(decimal)*: `quantity * unit_cost` (`₹`)

### 5. `inventory.csv`
- `inventory_id` *(PK, string)*
- `branch_id` *(FK -> `branches.branch_id`)*
- `product_id` *(FK -> `products.product_id`)*
- `snapshot_date` *(date, YYYY-MM-DD)*
- `opening_stock`, `received_qty`, `sold_qty`, `wasted_qty`, `closing_stock`, `reorder_level` *(decimal)*
- `stock_value` *(decimal)*: `closing_stock * unit_cost` (`₹`)

### 6. `wastage.csv`
- `wastage_id` *(PK, string)*
- `branch_id` *(FK -> `branches.branch_id`)*
- `product_id` *(FK -> `products.product_id`)*
- `wastage_date` *(date, YYYY-MM-DD)*
- `quantity_wasted` *(decimal)*
- `unit_cost` *(decimal)*
- `wastage_value` *(decimal)*: `quantity_wasted * unit_cost` (`₹`)
- `reason` *(string)*: `Expired`, `Spoilage`, `Damaged`, `Handling Loss`, `Quality Rejection`
- `recorded_by` *(string, optional)*

### 7. `complaints.csv`
- `complaint_id` *(PK, string)*
- `branch_id` *(FK -> `branches.branch_id`)*
- `product_id` *(FK -> `products.product_id`, optional)*
- `sale_id` *(FK -> `sales.sale_id`, optional)*
- `complaint_date` *(date, YYYY-MM-DD)*
- `issue_category` *(string)*: `Expired Item`, `Damaged Packaging`, `Quality Issue`, `Billing Discrepancy`, `Missing Item`, `Staff Behaviour`
- `severity` *(string)*: `Low`, `Medium`, `High`, `Critical`
- `status` *(string)*: `Open`, `In Progress`, `Resolved`, `Escalated`
- `channel` *(string)*: `In-Store`, `App`, `Phone`, `Email`
- `resolution_hours` *(decimal, optional)*
- `description` *(text, optional)*

### 8. `replacements.csv`
- `replacement_id` *(PK, string)*
- `branch_id` *(FK -> `branches.branch_id`)*
- `product_id` *(FK -> `products.product_id`)*
- `sale_id` *(FK -> `sales.sale_id`, optional)*
- `complaint_id` *(FK -> `complaints.complaint_id`, optional)*
- `replacement_date` *(date, YYYY-MM-DD)*
- `quantity_replaced` *(decimal)*
- `unit_cost`, `unit_price`, `replacement_value` *(decimal)*: `replacement_value = quantity_replaced * unit_cost`
- `reason` *(string)*: `Expired on Purchase`, `Defective`, `Damaged in Transit`, `Wrong Item`
- `also_logged_as_wastage` *(boolean)*: `true` if returned stock was also written off in `wastage.csv`

---

## Controlled Data-Quality Scenarios Injected

To test InsightX's cleaning and quarantine pipeline (`upload_batches` & `upload_batch_records`), `generate_data.py` deliberately injects realistic imperfections:
- **Duplicates:** Repeated primary keys in `branches`, `products`, `sales`, `sale_items`, `inventory`, `wastage`, `complaints`, and `replacements`.
- **Inconsistent Casing & Whitespace:** Variants like `"dairy & eggs"`, `"FRESH PRODUCE"`, `"  beverages  "`, `"  upi "`, `"  expired "`.
- **Malformed & Non-ISO Dates:** Invalid dates (`2025-13-45`, `31/02/2025`, `2025-02-30`, `not-a-date`) and non-ISO strings (`15-08-2025 14:20:00`).
- **Type Mismatches:** Currency symbols or text in numeric fields (`"₹1,250.00"`, `"three"`, `"abc"`, `"N/A"`, `"two days"`).
- **Missing Required Fields:** Blank `branch_id`, `gross_amount`, `unit_price`, `complaint_date`, or `stock_value`.
- **Invalid Foreign Keys:** Orphan `branch_id` (`BR999`, `BR404`), `product_id` (`PRD9999`, `PRD0000`), `sale_id` (`SAL999999`), and `complaint_id` (`CMP999999`).
