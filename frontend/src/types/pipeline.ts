export interface SampleDatasetInfo {
  dataset_name: string;
  upload_order: number;
  description: string;
  dependencies: string[];
  expected_columns: string[];
  required_columns: string[];
  sample_filename: string;
  sample_exists: boolean;
  sample_row_count: number;
  sample_size_bytes: number;
  template_filename: string;
  template_exists: boolean;
  sample_download_url: string;
  template_download_url: string;
}

export interface SampleListResponse {
  datasets: SampleDatasetInfo[];
  total_datasets: number;
  zip_download_url: string;
}

export interface CleaningRules {
  trim_whitespace: boolean;
  normalize_casing: boolean;
  parse_flexible_dates: boolean;
  strip_currency_symbols: boolean;
  recalculate_derived_totals: boolean;
  skip_duplicates: boolean;
  reject_invalid_rows: boolean;
}

export interface PreviewResponse {
  upload_id: string;
  dataset_type: string;
  filename: string;
  file_size_bytes: number;
  headers: string[];
  expected_columns: string[];
  missing_required_columns: string[];
  unmapped_columns: string[];
  suggested_mapping: Record<string, string>;
  total_rows: number;
  sample_rows: Array<Record<string, unknown>>;
  inferred_types: Record<string, string>;
}

export interface ProposedCleaningAction {
  rule_key: keyof CleaningRules | string;
  title: string;
  description: string;
  affected_rows: number;
  sample_examples: string[];
  recommended: boolean;
}

export interface IssueDetail {
  row_number: number;
  column?: string | null;
  issue_type: string;
  message: string;
  raw_value?: unknown;
  suggested_value?: unknown;
}

export interface OutlierNotice {
  row_number: number;
  record_id?: string | null;
  column: string;
  value: number;
  lower_bound: number;
  upper_bound: number;
  method: string;
}

export interface ValidationResponse {
  upload_id: string;
  dataset_type: string;
  filename: string;
  is_schema_valid: boolean;
  missing_required_columns: string[];
  unmapped_columns: string[];
  applied_mapping: Record<string, string>;
  total_rows: number;
  valid_rows: number;
  cleanable_rows: number;
  invalid_rows: number;
  duplicate_rows: number;
  fk_error_rows: number;
  outlier_count: number;
  issue_counts_by_type: Record<string, number>;
  proposed_cleaning_actions: ProposedCleaningAction[];
  sample_issues: IssueDetail[];
  sample_outliers: OutlierNotice[];
  can_import_with_cleaning: boolean;
}

export interface ImportResponse {
  batch_id: string;
  dataset_type: string;
  filename: string;
  status: string;
  total_rows: number;
  cleaned_rows: number;
  inserted_rows: number;
  rejected_rows: number;
  duplicate_rows: number;
  error_summary: Record<string, unknown>;
  created_at: string;
  completed_at?: string | null;
}

export interface UploadBatchSummary {
  batch_id: string;
  entity_type: string;
  filename: string;
  file_size_bytes: number;
  status: string;
  total_rows: number;
  cleaned_rows: number;
  inserted_rows: number;
  rejected_rows: number;
  duplicate_rows: number;
  error_summary?: Record<string, unknown> | null;
  uploaded_by?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface UploadHistoryResponse {
  items: UploadBatchSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface BatchRecordAudit {
  record_id: number;
  row_number: number;
  record_status: "cleaned" | "rejected" | "duplicate" | string;
  target_record_id?: string | null;
  original_payload: Record<string, unknown>;
  cleaned_payload?: Record<string, unknown> | null;
  rejection_reasons?: string[] | null;
  transformations_applied?: string[] | null;
}

export interface QualityReportResponse {
  batch: UploadBatchSummary;
  records: BatchRecordAudit[];
  total_matching_records: number;
  limit: number;
  offset: number;
}

export interface RollbackResponse {
  batch_id: string;
  entity_type: string;
  previous_status: string;
  new_status: string;
  deleted_rows: number;
  message: string;
}
