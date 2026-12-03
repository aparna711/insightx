import { apiClient } from "./client";
import {
  AnalyticsQueryParams,
  BranchPerformanceResponse,
  CategoryPerformanceResponse,
  DashboardKpisResponse,
  ExplorerDatasetName,
  ExplorerResponse,
  RevenueTrendResponse,
  TopProductsResponse,
} from "../types/analytics";

function cleanParams(params: AnalyticsQueryParams): Record<string, string> {
  const cleaned: Record<string, string> = {};
  if (params.start_date) cleaned.start_date = params.start_date;
  if (params.end_date) cleaned.end_date = params.end_date;
  if (params.branch_id) cleaned.branch_id = params.branch_id;
  if (params.category) cleaned.category = params.category;
  if (params.product_id) cleaned.product_id = params.product_id;
  return cleaned;
}

export async function fetchDashboardKpis(
  params: AnalyticsQueryParams = {}
): Promise<DashboardKpisResponse> {
  const { data } = await apiClient.get<DashboardKpisResponse>("/api/dashboard/kpis", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchRevenueTrend(
  params: AnalyticsQueryParams = {},
  granularity: "day" | "week" | "month" = "month"
): Promise<RevenueTrendResponse> {
  const { data } = await apiClient.get<RevenueTrendResponse>(
    "/api/dashboard/revenue-trend",
    {
      params: { ...cleanParams(params), granularity },
    }
  );
  return data;
}

export async function fetchCategoryPerformance(
  params: AnalyticsQueryParams = {}
): Promise<CategoryPerformanceResponse> {
  const { data } = await apiClient.get<CategoryPerformanceResponse>(
    "/api/analytics/category-performance",
    {
      params: cleanParams(params),
    }
  );
  return data;
}

export async function fetchTopProducts(
  params: AnalyticsQueryParams = {},
  sortBy: "revenue" | "profit" | "units" = "revenue",
  limit = 8
): Promise<TopProductsResponse> {
  const { data } = await apiClient.get<TopProductsResponse>(
    "/api/analytics/top-products",
    {
      params: { ...cleanParams(params), sort_by: sortBy, limit },
    }
  );
  return data;
}

export async function fetchBranchPerformance(
  params: AnalyticsQueryParams = {}
): Promise<BranchPerformanceResponse> {
  const { data } = await apiClient.get<BranchPerformanceResponse>(
    "/api/analytics/branch-performance",
    {
      params: cleanParams(params),
    }
  );
  return data;
}

export async function fetchExplorerRecords(
  params: AnalyticsQueryParams & {
    dataset: ExplorerDatasetName;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    page?: number;
    page_size?: number;
  }
): Promise<ExplorerResponse> {
  const query: Record<string, string | number> = {
    ...cleanParams(params),
    dataset: params.dataset,
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    sort_dir: params.sort_dir ?? "desc",
  };
  if (params.search?.trim()) query.search = params.search.trim();
  if (params.sort_by) query.sort_by = params.sort_by;

  const { data } = await apiClient.get<ExplorerResponse>(
    "/api/analytics/explorer",
    { params: query }
  );
  return data;
}
