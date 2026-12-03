import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  Building2,
  Database,
  Download,
  IndianRupee,
  MessageSquareWarning,
  Package,
  RefreshCw,
  Repeat2,
  ShieldAlert,
  ShoppingBag,
  Trash2,
  TrendingUp,
  UploadCloud,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchBranchPerformance,
  fetchCategoryPerformance,
  fetchDashboardKpis,
  fetchRevenueTrend,
  fetchTopProducts,
} from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { KpiCard } from "../components/dashboard/KpiCard";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { TimeframeKey } from "../components/layout/TopBar";
import { useAuth } from "../contexts/AuthContext";
import { useTheme } from "../hooks/useTheme";
import {
  AnalyticsQueryParams,
  BranchPerformanceItem,
  CategoryPerformanceItem,
  DashboardKpisResponse,
  ProductPerformanceItem,
  RevenueTrendPoint,
} from "../types/analytics";
import {
  downloadCsvFile,
  formatCompactINR,
  formatINR,
  formatNumber,
  formatPercent,
} from "../utils/format";

function computeDateWindow(
  timeframe: TimeframeKey,
  anchorEndDate: string | null
): { start_date?: string; end_date?: string; label: string | null } {
  if (timeframe === "all") {
    return { label: "All available dates" };
  }
  const endObj = anchorEndDate ? new Date(`${anchorEndDate}T00:00:00`) : new Date();
  const days = timeframe === "12m" ? 364 : timeframe === "90d" ? 89 : 29;
  const startObj = new Date(endObj);
  startObj.setDate(endObj.getDate() - days);

  const toIso = (d: Date) => d.toISOString().slice(0, 10);
  const startIso = toIso(startObj);
  const endIso = toIso(endObj);
  return {
    start_date: startIso,
    end_date: endIso,
    label: `${startIso} → ${endIso}`,
  };
}

function resolveAnchorEndDate(dailySeries: RevenueTrendPoint[]): string | null {
  if (!dailySeries.length) return null;
  const lastPeriod = dailySeries[dailySeries.length - 1].period;
  return /^\d{4}-\d{2}-\d{2}$/.test(lastPeriod) ? lastPeriod : null;
}

const OverviewSkeleton: React.FC = () => (
  <div className="space-y-6 animate-pulse">
    <div className="flex items-center justify-between gap-3">
      <div className="h-9 w-56 rounded-lg bg-elevated" />
      <div className="h-9 w-32 rounded-lg bg-elevated" />
    </div>
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {Array.from({ length: 8 }).map((_, idx) => (
        <div key={idx} className="insightx-card h-32 rounded-2xl p-4">
          <div className="h-3 w-28 rounded bg-elevated" />
          <div className="mt-5 h-7 w-36 rounded bg-elevated" />
          <div className="mt-4 h-3 w-40 rounded bg-elevated" />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <div className="insightx-card h-80 rounded-2xl p-5" />
      <div className="insightx-card h-80 rounded-2xl p-5" />
    </div>
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <div className="insightx-card h-96 rounded-2xl p-5" />
      <div className="insightx-card h-96 rounded-2xl p-5" />
    </div>
  </div>
);

export const OverviewPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel, setDataVerified } =
    useOutletContext<AppShellOutletContext>();
  const { isBranchLocked, lockedBranchId } = useAuth();
  const { resolvedTheme } = useTheme();

  const [selectedBranchId, setSelectedBranchId] = useState<string>(
    () => lockedBranchId || ""
  );
  const [granularity, setGranularity] = useState<"day" | "week" | "month">("month");
  const [anchorEndDate, setAnchorEndDate] = useState<string | null>(null);
  const [anchorReady, setAnchorReady] = useState<boolean>(false);

  useEffect(() => {
    if (isBranchLocked && lockedBranchId && selectedBranchId !== lockedBranchId) {
      setSelectedBranchId(lockedBranchId);
    }
  }, [isBranchLocked, lockedBranchId, selectedBranchId]);

  const [allBranches, setAllBranches] = useState<BranchPerformanceItem[]>([]);
  const [kpisData, setKpisData] = useState<DashboardKpisResponse | null>(null);
  const [trendSeries, setTrendSeries] = useState<RevenueTrendPoint[]>([]);
  const [categories, setCategories] = useState<CategoryPerformanceItem[]>([]);
  const [branches, setBranches] = useState<BranchPerformanceItem[]>([]);
  const [topProducts, setTopProducts] = useState<ProductPerformanceItem[]>([]);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Discover latest business date once so relative timeframes anchor cleanly to dataset dates
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [dailyRes, branchRes] = await Promise.all([
          fetchRevenueTrend({}, "day"),
          fetchBranchPerformance({}),
        ]);
        if (!active) return;
        setAnchorEndDate(resolveAnchorEndDate(dailyRes.series));
        setAllBranches(branchRes.branches);
      } catch {
        // Handled cleanly by main dashboard loader
      } finally {
        if (active) setAnchorReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const dateWindow = useMemo(
    () => computeDateWindow(timeframe, anchorEndDate),
    [timeframe, anchorEndDate]
  );

  useEffect(() => {
    setResolvedDateLabel(dateWindow.label);
  }, [dateWindow.label, setResolvedDateLabel]);

  const queryParams = useMemo<AnalyticsQueryParams>(() => {
    const params: AnalyticsQueryParams = {};
    if (dateWindow.start_date) params.start_date = dateWindow.start_date;
    if (dateWindow.end_date) params.end_date = dateWindow.end_date;
    if (selectedBranchId) params.branch_id = selectedBranchId;
    return params;
  }, [dateWindow.start_date, dateWindow.end_date, selectedBranchId]);

  const loadDashboard = useCallback(async () => {
    if (!anchorReady) return;
    setLoading(true);
    setError(null);
    try {
      const [kpisRes, trendRes, catRes, branchRes, prodRes] = await Promise.all([
        fetchDashboardKpis(queryParams),
        fetchRevenueTrend(queryParams, granularity),
        fetchCategoryPerformance(queryParams),
        fetchBranchPerformance(queryParams),
        fetchTopProducts(queryParams, "revenue", 8),
      ]);
      setKpisData(kpisRes);
      setTrendSeries(trendRes.series);
      setCategories(catRes.categories);
      setBranches(branchRes.branches);
      setTopProducts(prodRes.top_products);

      if (!selectedBranchId && branchRes.branches.length > 0 && allBranches.length === 0) {
        setAllBranches(branchRes.branches);
      }

      const hasData =
        kpisRes.current_period.sales_transactions > 0 ||
        branchRes.branches.length > 0;
      setDataVerified(hasData);
    } catch (err) {
      setDataVerified(false);
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [
    anchorReady,
    queryParams,
    granularity,
    selectedBranchId,
    allBranches.length,
    setDataVerified,
  ]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleExportCsv = () => {
    if (!kpisData) return;
    const k = kpisData.current_period;
    const headers = [
      "section",
      "name",
      "net_revenue_inr",
      "gross_profit_inr",
      "units_or_transactions",
      "wastage_value_inr",
      "operational_loss_inr",
      "notes",
    ];
    const rows: Array<Array<string | number>> = [
      [
        "KPI_SUMMARY",
        "Total Portfolio",
        k.total_revenue,
        k.gross_profit,
        k.sales_transactions,
        k.wastage_value,
        k.operational_loss,
        `Gross Margin ${k.gross_margin_pct}% | Complaint Rate ${k.complaint_rate_pct}%`,
      ],
      ...branches.map((b) => [
        "BRANCH",
        `${b.branch_name} (${b.city})`,
        b.net_revenue,
        b.gross_profit,
        b.sales_transactions,
        b.wastage_value,
        b.operational_loss,
        `Margin ${b.gross_margin_pct}% | Complaints ${b.total_complaints}`,
      ]),
      ...categories.map((c) => [
        "CATEGORY",
        c.category,
        c.net_revenue,
        c.gross_profit,
        c.units_sold,
        c.wastage_value,
        c.wastage_value,
        `Share ${c.revenue_share_pct}% | Wastage Rate ${c.wastage_rate_pct}%`,
      ]),
      ...topProducts.map((p) => [
        "TOP_PRODUCT",
        `${p.product_name} (${p.sku})`,
        p.net_revenue,
        p.gross_profit,
        p.units_sold,
        p.wastage_value,
        p.wastage_value,
        `Category ${p.category}`,
      ]),
    ];
    downloadCsvFile(
      `insightx_overview_${selectedBranchId || "all_branches"}.csv`,
      headers,
      rows
    );
  };

  const chartColors = useMemo(
    () => ({
      revenue: resolvedTheme === "dark" ? "#9185FF" : "#7565F6",
      profit: "#27B78A",
      sky: "#55A6F6",
      grid: resolvedTheme === "dark" ? "#222E46" : "#E8ECF4",
      axis: resolvedTheme === "dark" ? "#9AA8BD" : "#8490A5",
      tooltipBg: resolvedTheme === "dark" ? "#1B263B" : "#FFFFFF",
      tooltipBorder: resolvedTheme === "dark" ? "#263249" : "#E4E8F2",
    }),
    [resolvedTheme]
  );

  if (loading && !kpisData) {
    return <OverviewSkeleton />;
  }

  if (error) {
    return (
      <div className="mx-auto max-w-xl py-12">
        <div className="insightx-card rounded-2xl p-8 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-rose-500/12 text-rose-500">
            <AlertCircle className="h-6 w-6" />
          </div>
          <h2 className="text-lg font-bold text-ink-primary">
            Unable to load analytics data
          </h2>
          <p className="mt-1.5 text-sm text-ink-secondary">{error}</p>
          <button
            type="button"
            onClick={() => void loadDashboard()}
            className="mt-5 inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:opacity-90"
          >
            <RefreshCw className="h-4 w-4" />
            Retry connection
          </button>
        </div>
      </div>
    );
  }

  const kpis = kpisData?.current_period;
  const deltas = kpisData?.percentage_changes;
  const isDatabaseEmpty =
    kpis !== undefined &&
    kpis.sales_transactions === 0 &&
    kpis.wastage_value === 0 &&
    kpis.total_complaints === 0 &&
    branches.length === 0;

  if (isDatabaseEmpty) {
    return (
      <div className="mx-auto max-w-2xl py-12">
        <div className="insightx-card rounded-2xl p-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-soft text-brand">
            <Database className="h-6 w-6" />
          </div>
          <h2 className="text-xl font-bold text-ink-primary">
            No supermarket records found in MySQL
          </h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-secondary">
            Upload your store branches, product catalog, and POS transaction CSVs to
            populate live KPIs, revenue trends, category analytics, and shrinkage tracking.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Link
              to="/upload"
              className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:opacity-90"
            >
              <UploadCloud className="h-4 w-4" />
              Go to Data upload
            </Link>
            <button
              type="button"
              onClick={() => void loadDashboard()}
              className="inline-flex items-center gap-2 rounded-lg border border-borderc bg-elevated px-4 py-2 text-sm font-medium text-ink-primary hover:bg-card"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          </div>
        </div>
      </div>
    );
  }

  const maxBranchRevenue = Math.max(
    1,
    ...branches.map((b) => b.net_revenue)
  );

  return (
    <div className="space-y-6">
      {/* Toolbar: Branch filter + CSV Export */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 rounded-lg border border-borderc bg-card px-3 py-1.5 shadow-sm">
            <Building2 className="h-4 w-4 text-brand" />
            <label
              htmlFor="branch-filter"
              className="text-xs font-medium text-ink-secondary"
            >
              Branch
            </label>
            <select
              id="branch-filter"
              value={selectedBranchId}
              disabled={isBranchLocked}
              onChange={(e) => setSelectedBranchId(e.target.value)}
              className="cursor-pointer bg-transparent text-xs font-semibold text-ink-primary focus:outline-none disabled:cursor-not-allowed disabled:opacity-80"
            >
              {!isBranchLocked && (
                <option value="" className="bg-card text-ink-primary">
                  All branches ({allBranches.length || branches.length})
                </option>
              )}
              {(allBranches.length ? allBranches : branches).map((b) => (
                <option
                  key={b.branch_id}
                  value={b.branch_id}
                  className="bg-card text-ink-primary"
                >
                  {b.branch_name} · {b.city}
                </option>
              ))}
            </select>
          </div>
          {loading && (
            <span className="inline-flex items-center gap-1.5 text-xs text-ink-secondary">
              <RefreshCw className="h-3.5 w-3.5 animate-spin text-brand" />
              Updating...
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={handleExportCsv}
          disabled={!kpis}
          className="inline-flex items-center gap-2 rounded-lg border border-borderc bg-card px-3.5 py-2 text-xs font-semibold text-ink-primary shadow-sm hover:bg-elevated disabled:opacity-50"
        >
          <Download className="h-3.5 w-3.5 text-brand" />
          Export CSV
        </button>
      </div>

      {/* 2x4 KPI Card Grid */}
      {kpis && (
        <section
          aria-label="Key Performance Indicators"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
        >
          <KpiCard
            title="Total revenue"
            value={formatINR(kpis.total_revenue)}
            caption="Net sales after discounts"
            Icon={IndianRupee}
            deltaPct={deltas?.total_revenue_pct}
          />
          <KpiCard
            title="Estimated gross profit"
            value={formatINR(kpis.gross_profit)}
            caption={`Net revenue − COGS · ${formatPercent(kpis.gross_margin_pct)} margin`}
            Icon={TrendingUp}
            deltaPct={deltas?.gross_profit_pct}
          />
          <KpiCard
            title="Sales transactions"
            value={formatNumber(kpis.sales_transactions)}
            caption={`Avg ticket ${formatINR(kpis.average_transaction_value)}`}
            Icon={ShoppingBag}
            deltaPct={deltas?.sales_transactions_pct}
          />
          <KpiCard
            title="Units sold"
            value={formatNumber(kpis.units_sold)}
            caption="Total line-item units sold"
            Icon={Package}
            deltaPct={deltas?.units_sold_pct}
          />
          <KpiCard
            title="Wastage value"
            value={formatINR(kpis.wastage_value)}
            caption={`Wastage rate ${formatPercent(kpis.wastage_rate_pct)} of cost`}
            Icon={Trash2}
            deltaPct={deltas?.wastage_value_pct}
            invertDeltaColor
          />
          <KpiCard
            title="Replacement value"
            value={formatINR(kpis.replacement_value)}
            caption={`Non-wastage incremental ${formatINR(kpis.incremental_replacement_loss)}`}
            Icon={Repeat2}
            deltaPct={deltas?.replacement_value_pct}
            invertDeltaColor
          />
          <KpiCard
            title="Customer complaints"
            value={formatNumber(kpis.total_complaints)}
            caption={`Complaint rate ${formatPercent(kpis.complaint_rate_pct, 2)} of orders`}
            Icon={MessageSquareWarning}
            deltaPct={deltas?.total_complaints_pct}
            invertDeltaColor
          />
          <KpiCard
            title="Estimated operational loss"
            value={formatINR(kpis.operational_loss)}
            caption="Wastage + non-overlapping replacements"
            Icon={ShieldAlert}
            deltaPct={deltas?.operational_loss_pct}
            invertDeltaColor
          />
        </section>
      )}

      {/* 2-Column Chart Row */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Left: Revenue vs Gross Profit Dual Area/Line Chart */}
        <div className="insightx-card rounded-2xl p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-bold text-ink-primary">
                  Revenue vs gross profit
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-semibold text-brand">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#27B78A]" />
                  Live calculation
                </span>
              </div>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Net sales after discounts compared against gross profit (Net Revenue − COGS)
              </p>
            </div>

            <div className="inline-flex rounded-lg border border-borderc bg-elevated p-0.5 text-xs">
              {(["day", "week", "month"] as const).map((g) => (
                <button
                  key={g}
                  type="button"
                  onClick={() => setGranularity(g)}
                  className={`rounded-md px-2.5 py-1 font-medium capitalize ${
                    granularity === g
                      ? "bg-card text-brand shadow-sm"
                      : "text-ink-secondary hover:text-ink-primary"
                  }`}
                >
                  {g}
                </button>
              ))}
            </div>
          </div>

          <div className="h-72 w-full">
            {trendSeries.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-ink-secondary">
                No trend records in the selected timeframe.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={trendSeries}
                  margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={chartColors.revenue} stopOpacity={0.25} />
                      <stop offset="95%" stopColor={chartColors.revenue} stopOpacity={0.0} />
                    </linearGradient>
                    <linearGradient id="gpGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={chartColors.profit} stopOpacity={0.22} />
                      <stop offset="95%" stopColor={chartColors.profit} stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                  <XAxis
                    dataKey="period"
                    tick={{ fill: chartColors.axis, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={(v) => formatCompactINR(Number(v))}
                    tick={{ fill: chartColors.axis, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={68}
                  />
                  <Tooltip
                    content={({ active, payload, label }) => {
                      if (!active || !payload?.length) return null;
                      const pt = payload[0].payload as RevenueTrendPoint;
                      return (
                        <div
                          style={{
                            backgroundColor: chartColors.tooltipBg,
                            borderColor: chartColors.tooltipBorder,
                          }}
                          className="rounded-xl border p-3 text-xs shadow-lg"
                        >
                          <div className="mb-1.5 font-semibold text-ink-primary">
                            {label}
                          </div>
                          <div className="space-y-1 tabular-nums">
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Net revenue:</span>
                              <span className="font-semibold text-brand">
                                {formatINR(pt.net_revenue)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Gross profit:</span>
                              <span className="font-semibold text-[#27B78A]">
                                {formatINR(pt.gross_profit)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Gross margin:</span>
                              <span className="font-medium text-ink-primary">
                                {formatPercent(pt.gross_margin_pct)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Transactions:</span>
                              <span className="font-medium text-ink-primary">
                                {formatNumber(pt.sales_transactions)}
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="net_revenue"
                    name="Net revenue"
                    stroke={chartColors.revenue}
                    strokeWidth={2.25}
                    fill="url(#revGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="gross_profit"
                    name="Gross profit"
                    stroke={chartColors.profit}
                    strokeWidth={2.25}
                    fill="url(#gpGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Right: Category Performance Bar Chart */}
        <div className="insightx-card rounded-2xl p-5">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-ink-primary">
                Category performance
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Net revenue and gross profit contribution across supermarket categories
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-ink-secondary">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#7565F6]" />
                Revenue
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#27B78A]" />
                Gross profit
              </span>
            </div>
          </div>

          <div className="h-72 w-full">
            {categories.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-ink-secondary">
                No category performance data available.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={categories}
                  margin={{ top: 8, right: 12, left: 4, bottom: 18 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                  <XAxis
                    dataKey="category"
                    tick={{ fill: chartColors.axis, fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    interval={0}
                    angle={-18}
                    textAnchor="end"
                    height={48}
                  />
                  <YAxis
                    tickFormatter={(v) => formatCompactINR(Number(v))}
                    tick={{ fill: chartColors.axis, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={68}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const cat = payload[0].payload as CategoryPerformanceItem;
                      return (
                        <div
                          style={{
                            backgroundColor: chartColors.tooltipBg,
                            borderColor: chartColors.tooltipBorder,
                          }}
                          className="rounded-xl border p-3 text-xs shadow-lg"
                        >
                          <div className="mb-1.5 font-semibold text-ink-primary">
                            {cat.category}
                          </div>
                          <div className="space-y-1 tabular-nums">
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Net revenue:</span>
                              <span className="font-semibold text-brand">
                                {formatINR(cat.net_revenue)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Gross profit:</span>
                              <span className="font-semibold text-[#27B78A]">
                                {formatINR(cat.gross_profit)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Gross margin:</span>
                              <span className="font-medium text-ink-primary">
                                {formatPercent(cat.gross_margin_pct)}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-4">
                              <span className="text-ink-secondary">Wastage:</span>
                              <span className="font-medium text-[#F4AD4E]">
                                {formatINR(cat.wastage_value)} ({formatPercent(cat.wastage_rate_pct)})
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    }}
                  />
                  <Bar
                    dataKey="net_revenue"
                    name="Net revenue"
                    fill={chartColors.revenue}
                    radius={[6, 6, 0, 0]}
                    maxBarSize={26}
                  />
                  <Bar
                    dataKey="gross_profit"
                    name="Gross profit"
                    fill={chartColors.profit}
                    radius={[6, 6, 0, 0]}
                    maxBarSize={26}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </section>

      {/* 2-Column Bottom Row: Branch Performance + Top Products */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Branch Performance with Progress Bars */}
        <div className="insightx-card rounded-2xl p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-ink-primary">
                Branch performance
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Store ranking by net revenue, gross margin, and complaint rate
              </p>
            </div>
            <span className="text-xs font-medium text-ink-secondary tabular-nums">
              {branches.length} stores
            </span>
          </div>

          <div className="space-y-3.5">
            {branches.length === 0 ? (
              <div className="py-10 text-center text-xs text-ink-secondary">
                No branch activity for this filter.
              </div>
            ) : (
              branches.map((branch) => {
                const widthPct = Math.max(
                  4,
                  Math.round((branch.net_revenue / maxBranchRevenue) * 100)
                );
                return (
                  <div
                    key={branch.branch_id}
                    className="rounded-xl border border-borderc/70 bg-elevated/40 px-3.5 py-2.5"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-sm font-semibold text-ink-primary">
                            {branch.branch_name}
                          </span>
                          <span className="rounded bg-brand-soft px-1.5 py-0.5 text-[10px] font-medium text-brand">
                            {branch.city}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-ink-secondary tabular-nums">
                          {branch.store_format} · {formatNumber(branch.sales_transactions)} orders · Avg{" "}
                          {formatINR(branch.average_transaction_value)}
                        </div>
                      </div>

                      <div className="shrink-0 text-right tabular-nums">
                        <div className="text-sm font-bold text-ink-primary">
                          {formatINR(branch.net_revenue)}
                        </div>
                        <div className="text-[11px] text-ink-secondary">
                          <span className="text-[#27B78A]">
                            {formatPercent(branch.gross_margin_pct)} margin
                          </span>{" "}
                          · {formatPercent(branch.complaint_rate_pct, 1)} cmp
                        </div>
                      </div>
                    </div>

                    {/* Horizontal progress bar directly beneath branch name */}
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-borderc">
                      <div
                        style={{ width: `${widthPct}%` }}
                        className="h-full rounded-full bg-gradient-to-r from-[#7565F6] to-[#55A6F6]"
                      />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Top Products Numbered 01-08 */}
        <div className="insightx-card rounded-2xl p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-ink-primary">
                Top products
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Top 8 SKUs by net revenue with unit volume and wastage cost
              </p>
            </div>
            <span className="text-xs font-medium text-ink-secondary">
              Ranked 01–08
            </span>
          </div>

          <div className="divide-y divide-borderc/80">
            {topProducts.length === 0 ? (
              <div className="py-10 text-center text-xs text-ink-secondary">
                No product sales recorded for this filter.
              </div>
            ) : (
              topProducts.slice(0, 8).map((prod, idx) => {
                const rankLabel = String(idx + 1).padStart(2, "0");
                return (
                  <div
                    key={prod.product_id}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-elevated text-xs font-bold text-brand tabular-nums">
                        {rankLabel}
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-ink-primary">
                          {prod.product_name}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-ink-secondary tabular-nums">
                          <span>{prod.category}</span>
                          <span>·</span>
                          <span>{formatNumber(prod.units_sold)} units</span>
                          <span>·</span>
                          <span className="text-[#F4AD4E]">
                            Wastage {formatINR(prod.wastage_value)}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="shrink-0 text-right tabular-nums">
                      <div className="text-sm font-bold text-ink-primary">
                        {formatINR(prod.net_revenue)}
                      </div>
                      <div className="text-[11px] text-[#27B78A]">
                        GP {formatINR(prod.gross_profit)}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </section>
    </div>
  );
};
