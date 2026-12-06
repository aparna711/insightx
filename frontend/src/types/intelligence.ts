import { AnalyticsFilters } from "./analytics";

export interface InventorySummary {
  total_skus_tracked: number;
  total_closing_stock: number;
  total_stock_value: number;
  low_stock_count: number;
  out_of_stock_count: number;
  high_stock_low_sales_count: number;
}

export interface InventoryItemAlert {
  branch_id: string;
  branch_name: string;
  city: string;
  product_id: string;
  product_name: string;
  category: string;
  snapshot_date: string;
  closing_stock: number;
  reorder_level: number;
  sold_qty: number;
  stock_value: number;
  deficit_qty: number;
}

export interface InventoryBreakdownItem {
  label: string;
  secondary_label?: string | null;
  sku_count: number;
  closing_stock: number;
  stock_value: number;
  low_stock_count: number;
}

export interface InventoryAnalyticsResponse {
  filters: AnalyticsFilters;
  summary: InventorySummary;
  low_stock_items: InventoryItemAlert[];
  category_breakdown: InventoryBreakdownItem[];
  branch_breakdown: InventoryBreakdownItem[];
  high_stock_low_sales: InventoryItemAlert[];
}

export interface WastageSummary {
  total_wastage_value: number;
  total_quantity_wasted: number;
  total_wastage_events: number;
  total_replacement_value: number;
  total_quantity_replaced: number;
  incremental_replacement_loss: number;
  operational_loss: number;
}

export interface WastageByProductItem {
  product_id: string;
  product_name: string;
  category: string;
  quantity_wasted: number;
  wastage_value: number;
  event_count: number;
}

export interface WastageByBranchItem {
  branch_id: string;
  branch_name: string;
  city: string;
  quantity_wasted: number;
  wastage_value: number;
  replacement_value: number;
  operational_loss: number;
}

export interface WastageByReasonItem {
  reason: string;
  quantity_wasted: number;
  wastage_value: number;
  event_count: number;
  share_pct: number;
}

export interface WastageTrendPoint {
  period: string;
  wastage_value: number;
  quantity_wasted: number;
  replacement_value: number;
  quantity_replaced: number;
}

export interface WastageAnalyticsResponse {
  filters: AnalyticsFilters;
  granularity: string;
  summary: WastageSummary;
  by_product: WastageByProductItem[];
  by_branch: WastageByBranchItem[];
  by_reason: WastageByReasonItem[];
  trend: WastageTrendPoint[];
}

export interface ComplaintsSummary {
  total_complaints: number;
  open_complaints: number;
  resolved_complaints: number;
  escalated_complaints: number;
  avg_resolution_hours?: number | null;
  complaint_rate_pct: number;
}

export interface ComplaintGroupItem {
  label: string;
  count: number;
  share_pct: number;
  avg_resolution_hours?: number | null;
}

export interface ComplaintByBranchItem {
  branch_id: string;
  branch_name: string;
  city: string;
  total_complaints: number;
  unresolved_complaints: number;
  sales_transactions: number;
  complaint_rate_pct: number;
}

export interface ComplaintTrendPoint {
  period: string;
  total_complaints: number;
  resolved_complaints: number;
  avg_resolution_hours?: number | null;
}

export interface ComplaintsAnalyticsResponse {
  filters: AnalyticsFilters;
  granularity: string;
  summary: ComplaintsSummary;
  by_type: ComplaintGroupItem[];
  by_branch: ComplaintByBranchItem[];
  by_status: ComplaintGroupItem[];
  by_severity: ComplaintGroupItem[];
  trend: ComplaintTrendPoint[];
}

export interface TransactionBucketItem {
  bucket: string;
  transaction_count: number;
  total_revenue: number;
  share_pct: number;
}

export interface PaymentMethodItem {
  payment_method: string;
  transaction_count: number;
  total_revenue: number;
  average_transaction_value: number;
  share_pct: number;
}

export interface DayOfWeekSalesItem {
  day_index: number;
  day_name: string;
  transaction_count: number;
  total_revenue: number;
  average_transaction_value: number;
}

export interface HourlySalesItem {
  hour: number;
  hour_label: string;
  transaction_count: number;
  total_revenue: number;
}

export interface SalesDistributionResponse {
  filters: AnalyticsFilters;
  total_transactions: number;
  transaction_buckets: TransactionBucketItem[];
  payment_methods: PaymentMethodItem[];
  day_of_week: DayOfWeekSalesItem[];
  hourly_breakdown: HourlySalesItem[];
}

export interface HistogramBin {
  bin_label: string;
  bin_start: number;
  bin_end: number;
  count: number;
}

export interface VariableDescriptiveStats {
  variable: string;
  label: string;
  unit?: string;
  count: number;
  mean: number;
  median: number;
  mode?: number | null;
  min: number;
  max: number;
  range: number;
  variance: number;
  std_dev: number;
  q1: number;
  q3: number;
  p10: number;
  p90: number;
  iqr: number;
  cv_pct?: number | null;
  skewness: number;
  kurtosis: number;
  outliers_count: number;
  histogram: HistogramBin[];
}

export interface FrequencyValueItem {
  value: string;
  count: number;
  share_pct: number;
  unit?: string;
}

export interface CategoryFrequencyGroup {
  field: string;
  label: string;
  unit?: string;
  total_count: number;
  items: FrequencyValueItem[];
}

export interface DescriptiveStatsResponse {
  dataset: string;
  filters: AnalyticsFilters;
  row_count: number;
  variables: VariableDescriptiveStats[];
  frequency_distributions?: CategoryFrequencyGroup[];
}

export interface CorrelationCell {
  var_x: string;
  var_y: string;
  value?: number;
  p_value?: number | null;
  pearson_r: number;
  pearson_p_value: number;
  spearman_rho: number;
  spearman_p_value: number;
  covariance: number;
  sample_size: number;
}

export interface NotableCorrelationPair {
  var_x: string;
  var_y: string;
  label_x: string;
  label_y: string;
  unit_x?: string;
  unit_y?: string;
  metric_unit?: string;
  value: number;
  p_value?: number | null;
  sample_size: number;
  direction: "positive" | "negative" | "neutral";
  strength: "strong" | "moderate" | "weak";
}

export interface ScatterPoint {
  x: number;
  y: number;
  label?: string | null;
}

export interface CorrelationsResponse {
  dataset: string;
  method?: "pearson" | "spearman" | "covariance";
  metric_unit?: string;
  filters: AnalyticsFilters;
  variables: Array<{ key: string; label: string; unit?: string }>;
  matrix: CorrelationCell[];
  notable_pairs?: NotableCorrelationPair[];
  scatter_x: string;
  scatter_y: string;
  scatter_points: ScatterPoint[];
}

export interface HypothesisPresetItem {
  id: string;
  research_question: string;
  recommended_test: string;
  description: string;
}

export interface HypothesisGroupSummary {
  group: string;
  n: number;
  mean?: number | null;
  std_dev?: number | null;
  median?: number | null;
  extra?: Record<string, unknown>;
}

export interface HypothesisTestResponse {
  research_question: string;
  null_hypothesis: string;
  alternative_hypothesis: string;
  alpha: number;
  test_type: string;
  test_name: string;
  selection_reason: string;
  assumptions: string[];
  sample_size: number;
  statistic_name: string;
  test_statistic: number;
  p_value: number;
  degrees_of_freedom?: string | null;
  confidence_interval?: number[] | null;
  decision: "reject_h0" | "fail_to_reject_h0";
  decision_label: string;
  statistical_interpretation: string;
  business_implications: string;
  group_summaries: HypothesisGroupSummary[];
  chart_type: "bar" | "scatter" | "grouped_bar";
  chart_data: Array<Record<string, unknown>>;
  metric_unit?: string;
  x_unit?: string;
  y_unit?: string;
  x_label?: string;
  y_label?: string;
}

export interface StructuredQueryPlan {
  intent: string;
  base_table: string;
  metrics: string[];
  group_by?: string | null;
  filters: Record<string, unknown>;
  order_by?: string | null;
  order_dir: string;
  limit: number;
  chart_type: string;
  clarification_question?: string | null;
  rationale?: string | null;
}

export interface AiChartConfig {
  chart_type: "bar" | "line";
  title: string;
  x_key: string;
  y_keys: string[];
}

export interface AiTrustMetadata {
  grounded: boolean;
  read_only: boolean;
  row_limit_applied: number;
  rows_returned: number;
  validated_table: string;
  audit_query_summary: string;
}

export interface AiAskResponse {
  question: string;
  clarification_needed: boolean;
  clarification_question?: string | null;
  verified_summary: string;
  interpretation: string;
  answer: string;
  validated_plan: StructuredQueryPlan;
  columns: string[];
  verified_rows: Array<Record<string, unknown>>;
  chart_config?: AiChartConfig | null;
  follow_up_questions: string[];
  trust_metadata: AiTrustMetadata;
}

export interface AiSuggestionsResponse {
  gemini_configured: boolean;
  suggestions: string[];
}
