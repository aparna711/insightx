export interface AnalyticsFilters {
  start_date: string | null;
  end_date: string | null;
  branch_id: string | null;
  category: string | null;
  product_id: string | null;
}

export interface AnalyticsQueryParams {
  start_date?: string;
  end_date?: string;
  branch_id?: string;
  category?: string;
  product_id?: string;
}

export interface CoreKpiMetrics {
  total_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  sales_transactions: number;
  units_sold: number;
  average_transaction_value: number;
  wastage_value: number;
  replacement_value: number;
  incremental_replacement_loss: number;
  operational_loss: number;
  total_complaints: number;
  complaint_rate_pct: number;
  wastage_rate_pct: number;
}

export interface KpiPercentageChanges {
  total_revenue_pct: number | null;
  gross_profit_pct: number | null;
  sales_transactions_pct: number | null;
  units_sold_pct: number | null;
  wastage_value_pct: number | null;
  replacement_value_pct: number | null;
  operational_loss_pct: number | null;
  total_complaints_pct: number | null;
  complaint_rate_pct_delta: number | null;
  wastage_rate_pct_delta: number | null;
}

export interface DashboardKpisResponse {
  filters: AnalyticsFilters;
  current_period: CoreKpiMetrics;
  comparison_start_date: string | null;
  comparison_end_date: string | null;
  previous_period: CoreKpiMetrics | null;
  percentage_changes: KpiPercentageChanges | null;
}

export interface RevenueTrendPoint {
  period: string;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  sales_transactions: number;
  units_sold: number;
  cumulative_revenue: number;
}

export interface RevenueTrendResponse {
  filters: AnalyticsFilters;
  granularity: "day" | "week" | "month";
  series: RevenueTrendPoint[];
}

export interface CategoryPerformanceItem {
  category: string;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  units_sold: number;
  wastage_value: number;
  wastage_qty: number;
  wastage_rate_pct: number;
  revenue_share_pct: number;
}

export interface CategoryPerformanceResponse {
  filters: AnalyticsFilters;
  categories: CategoryPerformanceItem[];
}

export interface ProductPerformanceItem {
  product_id: string;
  sku: string;
  product_name: string;
  category: string;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  units_sold: number;
  wastage_value: number;
  rank: number;
}

export interface TopProductsResponse {
  filters: AnalyticsFilters;
  sort_by: "revenue" | "profit" | "units";
  limit: number;
  top_products: ProductPerformanceItem[];
  bottom_products: ProductPerformanceItem[];
}

export interface BranchPerformanceItem {
  branch_id: string;
  branch_name: string;
  city: string;
  region: string;
  store_format: string;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  sales_transactions: number;
  average_transaction_value: number;
  units_sold: number;
  wastage_value: number;
  wastage_rate_pct: number;
  operational_loss: number;
  total_complaints: number;
  complaint_rate_pct: number;
  revenue_rank: number;
}

export interface BranchPerformanceResponse {
  filters: AnalyticsFilters;
  branches: BranchPerformanceItem[];
}

export type ExplorerDatasetName =
  | "branches"
  | "products"
  | "sales"
  | "sale_items"
  | "inventory"
  | "wastage"
  | "complaints"
  | "replacements";

export interface ExplorerColumnMeta {
  key: string;
  label: string;
  data_type: "string" | "currency" | "number" | "date" | "datetime" | "boolean" | string;
}

export interface ExplorerResponse {
  dataset: ExplorerDatasetName;
  filters: AnalyticsFilters;
  columns: ExplorerColumnMeta[];
  rows: Array<Record<string, unknown>>;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  sort_by: string;
  sort_dir: "asc" | "desc";
}
