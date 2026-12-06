import { apiClient } from "./client";
import { AnalyticsQueryParams } from "../types/analytics";
import {
  AiAskResponse,
  AiSuggestionsResponse,
  ComplaintsAnalyticsResponse,
  CorrelationsResponse,
  DescriptiveStatsResponse,
  HypothesisPresetItem,
  HypothesisTestResponse,
  InventoryAnalyticsResponse,
  SalesDistributionResponse,
  WastageAnalyticsResponse,
} from "../types/intelligence";

function cleanParams(params: AnalyticsQueryParams): Record<string, string> {
  const out: Record<string, string> = {};
  if (params.start_date) out.start_date = params.start_date;
  if (params.end_date) out.end_date = params.end_date;
  if (params.branch_id) out.branch_id = params.branch_id;
  if (params.category) out.category = params.category;
  if (params.product_id) out.product_id = params.product_id;
  return out;
}

export async function fetchInventoryAnalytics(
  params: AnalyticsQueryParams = {}
): Promise<InventoryAnalyticsResponse> {
  const { data } = await apiClient.get<InventoryAnalyticsResponse>(
    "/api/analytics/inventory",
    { params: cleanParams(params) }
  );
  return data;
}

export async function fetchWastageAnalytics(
  params: AnalyticsQueryParams = {},
  granularity: "day" | "week" | "month" = "month"
): Promise<WastageAnalyticsResponse> {
  const { data } = await apiClient.get<WastageAnalyticsResponse>(
    "/api/analytics/wastage",
    { params: { ...cleanParams(params), granularity } }
  );
  return data;
}

export async function fetchComplaintsAnalytics(
  params: AnalyticsQueryParams = {},
  granularity: "day" | "week" | "month" = "month"
): Promise<ComplaintsAnalyticsResponse> {
  const { data } = await apiClient.get<ComplaintsAnalyticsResponse>(
    "/api/analytics/complaints",
    { params: { ...cleanParams(params), granularity } }
  );
  return data;
}

export async function fetchSalesDistribution(
  params: AnalyticsQueryParams = {}
): Promise<SalesDistributionResponse> {
  const { data } = await apiClient.get<SalesDistributionResponse>(
    "/api/analytics/sales-distribution",
    { params: cleanParams(params) }
  );
  return data;
}

export async function fetchDescriptiveStats(
  dataset: string,
  params: AnalyticsQueryParams = {}
): Promise<DescriptiveStatsResponse> {
  const { data } = await apiClient.get<DescriptiveStatsResponse>(
    "/api/statistics/descriptive",
    { params: { ...cleanParams(params), dataset } }
  );
  return data;
}

export async function fetchCorrelations(
  dataset: string,
  params: AnalyticsQueryParams = {},
  xVar?: string,
  yVar?: string,
  method: "pearson" | "spearman" | "covariance" = "pearson"
): Promise<CorrelationsResponse> {
  const query: Record<string, string> = { ...cleanParams(params), dataset, method };
  if (xVar) query.x_var = xVar;
  if (yVar) query.y_var = yVar;
  const { data } = await apiClient.get<CorrelationsResponse>(
    "/api/statistics/correlations",
    { params: query }
  );
  return data;
}

export async function fetchHypothesisPresets(): Promise<HypothesisPresetItem[]> {
  const { data } = await apiClient.get<HypothesisPresetItem[]>(
    "/api/statistics/hypothesis-presets"
  );
  return data;
}

export async function runHypothesisTest(payload: {
  research_question: string;
  test_type: string;
  alpha: number;
  filters?: AnalyticsQueryParams;
}): Promise<HypothesisTestResponse> {
  const { data } = await apiClient.post<HypothesisTestResponse>(
    "/api/statistics/hypothesis-test",
    {
      research_question: payload.research_question,
      test_type: payload.test_type,
      alpha: payload.alpha,
    },
    { params: cleanParams(payload.filters || {}) }
  );
  return data;
}

export async function fetchAiSuggestions(): Promise<AiSuggestionsResponse> {
  const { data } = await apiClient.get<AiSuggestionsResponse>("/api/ai/suggestions");
  return data;
}

export async function askAiAnalyst(payload: {
  question: string;
  history: Array<{ role: "user" | "assistant"; content: string }>;
  filters?: AnalyticsQueryParams;
}): Promise<AiAskResponse> {
  const { data } = await apiClient.post<AiAskResponse>(
    "/api/ai/ask",
    {
      question: payload.question,
      history: payload.history,
      ...(payload.filters || {}),
    },
    { timeout: 60000 }
  );
  return data;
}
