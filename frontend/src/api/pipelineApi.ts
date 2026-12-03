import { apiClient } from "./client";
import {
  CleaningRules,
  ImportResponse,
  PreviewResponse,
  QualityReportResponse,
  RollbackResponse,
  SampleListResponse,
  UploadBatchSummary,
  UploadHistoryResponse,
  ValidationResponse,
} from "../types/pipeline";

const API_BASE = import.meta.env.VITE_API_BASE_URL?.trim() || "";

export function getSampleDownloadUrl(
  datasetName: string,
  kind: "sample" | "template"
): string {
  return `${API_BASE}/api/samples/download/${encodeURIComponent(datasetName)}?kind=${kind}`;
}

export function getSamplesZipDownloadUrl(
  include: "all" | "samples" | "templates" = "all"
): string {
  return `${API_BASE}/api/samples/download-zip?include=${include}`;
}

export async function fetchSamplesList(): Promise<SampleListResponse> {
  const { data } = await apiClient.get<SampleListResponse>("/api/samples/list");
  return data;
}

export async function previewUploadCsv(
  file: File,
  datasetType: string,
  sampleLimit = 10
): Promise<PreviewResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("dataset_type", datasetType);
  form.append("sample_limit", String(sampleLimit));

  const { data } = await apiClient.post<PreviewResponse>(
    "/api/upload/preview",
    form,
    {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120000,
    }
  );
  return data;
}

export async function validateUploadCsv(params: {
  datasetType: string;
  uploadId?: string;
  file?: File;
  columnMapping?: Record<string, string>;
}): Promise<ValidationResponse> {
  const form = new FormData();
  form.append("dataset_type", params.datasetType);
  if (params.uploadId) form.append("upload_id", params.uploadId);
  if (params.file) form.append("file", params.file);
  if (params.columnMapping && Object.keys(params.columnMapping).length > 0) {
    form.append("column_mapping", JSON.stringify(params.columnMapping));
  }

  const { data } = await apiClient.post<ValidationResponse>(
    "/api/upload/validate",
    form,
    {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120000,
    }
  );
  return data;
}

export async function importUploadCsv(params: {
  datasetType: string;
  uploadId?: string;
  file?: File;
  columnMapping?: Record<string, string>;
  cleaningRules?: CleaningRules;
  uploadedBy?: string;
}): Promise<ImportResponse> {
  const form = new FormData();
  form.append("dataset_type", params.datasetType);
  if (params.uploadId) form.append("upload_id", params.uploadId);
  if (params.file) form.append("file", params.file);
  if (params.columnMapping && Object.keys(params.columnMapping).length > 0) {
    form.append("column_mapping", JSON.stringify(params.columnMapping));
  }
  if (params.cleaningRules) {
    form.append("cleaning_rules", JSON.stringify(params.cleaningRules));
  }
  if (params.uploadedBy) {
    form.append("uploaded_by", params.uploadedBy);
  }

  const { data } = await apiClient.post<ImportResponse>(
    "/api/upload/import",
    form,
    {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 180000,
    }
  );
  return data;
}

export async function fetchUploadHistory(params?: {
  datasetType?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<UploadHistoryResponse> {
  const query: Record<string, string | number> = {
    limit: params?.limit ?? 50,
    offset: params?.offset ?? 0,
  };
  if (params?.datasetType) query.dataset_type = params.datasetType;
  if (params?.status) query.status = params.status;

  const { data } = await apiClient.get<UploadHistoryResponse>(
    "/api/upload/history",
    { params: query }
  );
  return data;
}

export async function fetchUploadBatch(
  batchId: string
): Promise<UploadBatchSummary> {
  const { data } = await apiClient.get<UploadBatchSummary>(
    `/api/upload/${encodeURIComponent(batchId)}`
  );
  return data;
}

export async function fetchBatchQualityReport(
  batchId: string,
  params?: {
    recordStatus?: "cleaned" | "rejected" | "duplicate";
    limit?: number;
    offset?: number;
  }
): Promise<QualityReportResponse> {
  const query: Record<string, string | number> = {
    limit: params?.limit ?? 50,
    offset: params?.offset ?? 0,
  };
  if (params?.recordStatus) query.record_status = params.recordStatus;

  const { data } = await apiClient.get<QualityReportResponse>(
    `/api/upload/${encodeURIComponent(batchId)}/quality-report`,
    { params: query }
  );
  return data;
}

export async function rollbackBatch(batchId: string): Promise<RollbackResponse> {
  const { data } = await apiClient.delete<RollbackResponse>(
    `/api/upload/${encodeURIComponent(batchId)}/rollback`
  );
  return data;
}
