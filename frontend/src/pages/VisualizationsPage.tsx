import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  Building2,
  Filter,
  Loader2,
  RefreshCw,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchBranchPerformance,
  fetchCategoryPerformance,
  fetchRevenueTrend,
  fetchTopProducts,
} from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import {
  fetchComplaintsAnalytics,
  fetchInventoryAnalytics,
  fetchSalesDistribution,
  fetchWastageAnalytics,
} from "../api/intelligenceApi";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { useAuth } from "../contexts/AuthContext";
import { useTheme } from "../hooks/useTheme";
import {
  AnalyticsQueryParams,
  BranchPerformanceItem,
  CategoryPerformanceItem,
  ProductPerformanceItem,
  RevenueTrendPoint,
} from "../types/analytics";
import {
  ComplaintsAnalyticsResponse,
  InventoryAnalyticsResponse,
  SalesDistributionResponse,
  WastageAnalyticsResponse,
} from "../types/intelligence";
import { formatCompactINR, formatINR, formatNumber, formatPercent } from "../utils/format";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

const PIE_COLORS = ["#7565F6", "#27B78A", "#55A6F6", "#F4AD4E", "#EF4444", "#A855F7"];

export const VisualizationsPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel, setDataVerified } =
    useOutletContext<AppShellOutletContext>();
  const { isBranchLocked, lockedBranchId } = useAuth();
  const { resolvedTheme } = useTheme();

  const [branchId, setBranchId] = useState<string>(() => lockedBranchId || "");
  const [category, setCategory] = useState<string>("");
  const [granularity, setGranularity] = useState<"day" | "week" | "month">("month");
  const [anchorEnd, setAnchorEnd] = useState<string | null>(null);
  const [anchorReady, setAnchorReady] = useState<boolean>(false);

  useEffect(() => {
    if (isBranchLocked && lockedBranchId && branchId !== lockedBranchId) {
      setBranchId(lockedBranchId);
    }
  }, [isBranchLocked, lockedBranchId, branchId]);

  const [allBranches, setAllBranches] = useState<BranchPerformanceItem[]>([]);
  const [allCategories, setAllCategories] = useState<string[]>([]);

  const [trend, setTrend] = useState<RevenueTrendPoint[]>([]);
  const [categories, setCategories] = useState<CategoryPerformanceItem[]>([]);
  const [topProducts, setTopProducts] = useState<ProductPerformanceItem[]>([]);
  const [bottomProducts, setBottomProducts] = useState<ProductPerformanceItem[]>([]);
  const [branches, setBranches] = useState<BranchPerformanceItem[]>([]);
  const [inventory, setInventory] = useState<InventoryAnalyticsResponse | null>(null);
  const [wastage, setWastage] = useState<WastageAnalyticsResponse | null>(null);
  const [complaints, setComplaints] = useState<ComplaintsAnalyticsResponse | null>(null);
  const [salesDist, setSalesDist] = useState<SalesDistributionResponse | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [dailyRes, brRes, catRes] = await Promise.all([
          fetchRevenueTrend({}, "day"),
          fetchBranchPerformance({}),
          fetchCategoryPerformance({}),
        ]);
        if (!active) return;
        setAnchorEnd(resolveAnchorEndDate(dailyRes.series));
        setAllBranches(brRes.branches);
        setAllCategories(catRes.categories.map((c) => c.category));
      } catch {
        // Surfaced by main fetch
      } finally {
        if (active) setAnchorReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const dateWindow = useMemo(
    () => computeDateWindow(timeframe, anchorEnd),
    [timeframe, anchorEnd]
  );

  useEffect(() => {
    setResolvedDateLabel(dateWindow.label);
  }, [dateWindow.label, setResolvedDateLabel]);

  const filters = useMemo<AnalyticsQueryParams>(() => {
    const p: AnalyticsQueryParams = {};
    if (dateWindow.start_date) p.start_date = dateWindow.start_date;
    if (dateWindow.end_date) p.end_date = dateWindow.end_date;
    if (branchId) p.branch_id = branchId;
    if (category) p.category = category;
    return p;
  }, [dateWindow.start_date, dateWindow.end_date, branchId, category]);

  const loadAll = useCallback(async () => {
    if (!anchorReady) return;
    setLoading(true);
    setError(null);
    try {
      const [
        trendRes,
        catRes,
        prodRes,
        brRes,
        invRes,
        wstRes,
        cmpRes,
        distRes,
      ] = await Promise.all([
        fetchRevenueTrend(filters, granularity),
        fetchCategoryPerformance(filters),
        fetchTopProducts(filters, "revenue", 8),
        fetchBranchPerformance(filters),
        fetchInventoryAnalytics(filters),
        fetchWastageAnalytics(filters, granularity),
        fetchComplaintsAnalytics(filters, granularity),
        fetchSalesDistribution(filters),
      ]);
      setTrend(trendRes.series);
      setCategories(catRes.categories);
      setTopProducts(prodRes.top_products);
      setBottomProducts(prodRes.bottom_products);
      setBranches(brRes.branches);
      setInventory(invRes);
      setWastage(wstRes);
      setComplaints(cmpRes);
      setSalesDist(distRes);
      setDataVerified(trendRes.series.length > 0 || brRes.branches.length > 0);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [anchorReady, filters, granularity, setDataVerified]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const colors = useMemo(
    () => ({
      violet: resolvedTheme === "dark" ? "#9185FF" : "#7565F6",
      emerald: "#27B78A",
      sky: "#55A6F6",
      amber: "#F4AD4E",
      rose: "#EF4444",
      grid: resolvedTheme === "dark" ? "#222E46" : "#E8ECF4",
      axis: resolvedTheme === "dark" ? "#9AA8BD" : "#8490A5",
      tooltipBg: resolvedTheme === "dark" ? "#1B263B" : "#FFFFFF",
      tooltipBorder: resolvedTheme === "dark" ? "#263249" : "#E4E8F2",
    }),
    [resolvedTheme]
  );

  const inventoryComparisonData = useMemo(() => {
    if (!inventory) return [];
    const items =
      inventory.low_stock_items.length > 0
        ? inventory.low_stock_items.slice(0, 8)
        : inventory.high_stock_low_sales.slice(0, 8);
    return items.map((item) => ({
      name:
        item.product_name.length > 18
          ? `${item.product_name.slice(0, 16)}…`
          : item.product_name,
      closing_stock: item.closing_stock,
      reorder_level: item.reorder_level,
      branch: item.branch_name,
    }));
  }, [inventory]);

  const maxHourlyTx = useMemo(() => {
    if (!salesDist?.hourly_breakdown.length) return 1;
    return Math.max(1, ...salesDist.hourly_breakdown.map((h) => h.transaction_count));
  }, [salesDist]);

  return (
    <div className="space-y-6">
      {/* Filter Toolbar */}
      <div className="insightx-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-1.5">
            <Building2 className="h-3.5 w-3.5 text-brand" />
            <select
              aria-label="Filter by branch"
              value={branchId}
              disabled={isBranchLocked}
              onChange={(e) => setBranchId(e.target.value)}
              className="bg-transparent text-xs font-semibold text-ink-primary focus:outline-none disabled:cursor-not-allowed disabled:opacity-80"
            >
              {!isBranchLocked && (
                <option value="" className="bg-card">
                  All branches ({allBranches.length})
                </option>
              )}
              {allBranches.map((b) => (
                <option key={b.branch_id} value={b.branch_id} className="bg-card">
                  {b.branch_name} ({b.city})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-1.5">
            <Filter className="h-3.5 w-3.5 text-brand" />
            <select
              aria-label="Filter by category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="bg-transparent text-xs font-semibold text-ink-primary focus:outline-none"
            >
              <option value="" className="bg-card">
                All categories ({allCategories.length})
              </option>
              {allCategories.map((c) => (
                <option key={c} value={c} className="bg-card">
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div className="inline-flex rounded-xl border border-borderc bg-elevated p-0.5 text-xs">
            {(["day", "week", "month"] as const).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => setGranularity(g)}
                className={`rounded-lg px-2.5 py-1 font-semibold capitalize ${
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

        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card"
        >
          <RefreshCw className={`h-3.5 w-3.5 text-brand ${loading ? "animate-spin" : ""}`} />
          Refresh charts
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-500">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && categories.length === 0 ? (
        <div className="flex items-center justify-center py-20 text-xs text-ink-secondary">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-brand" />
          Loading live MySQL visualizations...
        </div>
      ) : (
        <>
          {/* Hero Chart: Revenue and wastage by category (visualizations.png style) */}
          <section className="insightx-card rounded-2xl p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Revenue and wastage by category
                </h2>
                <p className="mt-0.5 text-xs text-ink-secondary">
                  Grouped comparison of net revenue, gross profit, and wastage value across product categories
                </p>
              </div>
              <span className="rounded-full bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand">
                Live MySQL aggregation
              </span>
            </div>
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categories} margin={{ top: 10, right: 16, left: 6, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                  <XAxis
                    dataKey="category"
                    tick={{ fill: colors.axis, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    interval={0}
                    angle={-14}
                    textAnchor="end"
                    height={52}
                  />
                  <YAxis
                    tickFormatter={(v) => formatCompactINR(Number(v))}
                    tick={{ fill: colors.axis, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={72}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const cat = payload[0].payload as CategoryPerformanceItem;
                      return (
                        <div
                          style={{
                            backgroundColor: colors.tooltipBg,
                            borderColor: colors.tooltipBorder,
                          }}
                          className="rounded-xl border p-3 text-xs shadow-lg tabular-nums"
                        >
                          <div className="mb-1.5 font-bold text-ink-primary">{cat.category}</div>
                          <div className="space-y-1">
                            <div className="flex justify-between gap-4">
                              <span className="text-ink-secondary">Net revenue:</span>
                              <span className="font-semibold text-brand">{formatINR(cat.net_revenue)}</span>
                            </div>
                            <div className="flex justify-between gap-4">
                              <span className="text-ink-secondary">Gross profit:</span>
                              <span className="font-semibold text-[#27B78A]">{formatINR(cat.gross_profit)}</span>
                            </div>
                            <div className="flex justify-between gap-4">
                              <span className="text-ink-secondary">Wastage value:</span>
                              <span className="font-semibold text-[#F4AD4E]">{formatINR(cat.wastage_value)}</span>
                            </div>
                            <div className="flex justify-between gap-4">
                              <span className="text-ink-secondary">Wastage rate:</span>
                              <span className="font-medium text-ink-primary">{formatPercent(cat.wastage_rate_pct)}</span>
                            </div>
                          </div>
                        </div>
                      );
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="net_revenue" name="Net revenue (₹)" fill={colors.violet} radius={[5, 5, 0, 0]} />
                  <Bar dataKey="gross_profit" name="Gross profit (₹)" fill={colors.emerald} radius={[5, 5, 0, 0]} />
                  <Bar dataKey="wastage_value" name="Wastage value (₹)" fill={colors.amber} radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Row 2: Revenue vs Gross Profit Trend + Branch Performance */}
          <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">
                Revenue vs gross profit trend
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Time-series trajectory ({granularity}) of net sales and gross profit
              </p>
              <div className="mt-4 h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={trend} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                    <XAxis dataKey="period" tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis tickFormatter={(v) => formatCompactINR(Number(v))} tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} width={68} />
                    <Tooltip
                      formatter={(val: number, name: string) => [formatINR(Number(val)), name]}
                      contentStyle={{
                        backgroundColor: colors.tooltipBg,
                        borderColor: colors.tooltipBorder,
                        borderRadius: "12px",
                        fontSize: "12px",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Area type="monotone" dataKey="net_revenue" name="Net revenue" stroke={colors.violet} fill={colors.violet} fillOpacity={0.18} strokeWidth={2.2} />
                    <Area type="monotone" dataKey="gross_profit" name="Gross profit" stroke={colors.emerald} fill={colors.emerald} fillOpacity={0.16} strokeWidth={2.2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">
                Branch revenue & operational loss
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Store-level revenue vs. non-double-counted operational loss
              </p>
              <div className="mt-4 h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={branches} margin={{ top: 8, right: 12, left: 4, bottom: 18 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                    <XAxis
                      dataKey="branch_id"
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis tickFormatter={(v) => formatCompactINR(Number(v))} tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} width={68} />
                    <Tooltip
                      formatter={(val: number, name: string) => [formatINR(Number(val)), name]}
                      contentStyle={{
                        backgroundColor: colors.tooltipBg,
                        borderColor: colors.tooltipBorder,
                        borderRadius: "12px",
                        fontSize: "12px",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="net_revenue" name="Net revenue" fill={colors.sky} radius={[5, 5, 0, 0]} />
                    <Bar dataKey="operational_loss" name="Operational loss" fill={colors.rose} radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Row 3: Top/Bottom Products + Inventory vs Reorder Level */}
          <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">
                Top & bottom products by revenue
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Highest-earning vs. lowest-earning active SKUs
              </p>
              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
                <div>
                  <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-[#27B78A]">
                    Top performers
                  </div>
                  <div className="space-y-2">
                    {topProducts.slice(0, 5).map((p) => (
                      <div key={p.product_id} className="rounded-xl border border-borderc bg-elevated/40 px-3 py-2">
                        <div className="truncate font-semibold text-ink-primary">{p.product_name}</div>
                        <div className="mt-0.5 flex justify-between text-[11px] text-ink-secondary tabular-nums">
                          <span>{formatNumber(p.units_sold)} units</span>
                          <span className="font-bold text-ink-primary">{formatINR(p.net_revenue)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-[#F4AD4E]">
                    Lowest revenue SKUs
                  </div>
                  <div className="space-y-2">
                    {bottomProducts.slice(0, 5).map((p) => (
                      <div key={p.product_id} className="rounded-xl border border-borderc bg-elevated/40 px-3 py-2">
                        <div className="truncate font-semibold text-ink-primary">{p.product_name}</div>
                        <div className="mt-0.5 flex justify-between text-[11px] text-ink-secondary tabular-nums">
                          <span>{formatNumber(p.units_sold)} units</span>
                          <span className="font-bold text-ink-primary">{formatINR(p.net_revenue)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">
                Inventory vs. reorder level
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Latest stock snapshots for priority SKUs against reorder thresholds
              </p>
              <div className="mt-4 h-72 w-full">
                {inventoryComparisonData.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-ink-secondary">
                    No inventory snapshot records available.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={inventoryComparisonData} margin={{ top: 8, right: 12, left: 0, bottom: 18 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: colors.axis, fontSize: 10 }} axisLine={false} tickLine={false} interval={0} angle={-18} textAnchor="end" height={52} />
                      <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.tooltipBg,
                          borderColor: colors.tooltipBorder,
                          borderRadius: "12px",
                          fontSize: "12px",
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="closing_stock" name="Closing stock" fill={colors.sky} radius={[5, 5, 0, 0]} />
                      <Bar dataKey="reorder_level" name="Reorder level" fill={colors.amber} radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </section>

          {/* Row 4: Wastage Reasons + Complaints Breakdown + Sales Distribution */}
          <section className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            {/* Wastage Reasons Donut */}
            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">Wastage by reason</h2>
              <p className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                Total {formatINR(wastage?.summary.total_wastage_value || 0)}
              </p>
              <div className="mt-3 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={wastage?.by_reason || []}
                      dataKey="wastage_value"
                      nameKey="reason"
                      innerRadius={48}
                      outerRadius={78}
                      paddingAngle={3}
                    >
                      {(wastage?.by_reason || []).map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(val: number) => formatINR(Number(val))}
                      contentStyle={{
                        backgroundColor: colors.tooltipBg,
                        borderColor: colors.tooltipBorder,
                        borderRadius: "12px",
                        fontSize: "12px",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Complaints by Issue Type */}
            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">Complaints by type</h2>
              <p className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                {formatNumber(complaints?.summary.total_complaints || 0)} tickets ·{" "}
                {formatPercent(complaints?.summary.complaint_rate_pct || 0, 2)} rate
              </p>
              <div className="mt-3 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={complaints?.by_type || []}
                    layout="vertical"
                    margin={{ top: 4, right: 12, left: 10, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} horizontal={false} />
                    <XAxis type="number" tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="label" width={115} tick={{ fill: colors.axis, fontSize: 10 }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: colors.tooltipBg,
                        borderColor: colors.tooltipBorder,
                        borderRadius: "12px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="count" name="Complaints" fill={colors.rose} radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Ticket Value Distribution + Payment Mix */}
            <div className="insightx-card rounded-2xl p-5">
              <h2 className="text-base font-bold text-ink-primary">
                Ticket value distribution
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                {formatNumber(salesDist?.total_transactions || 0)} transactions (INR buckets)
              </p>
              <div className="mt-3 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={salesDist?.transaction_buckets || []} margin={{ top: 6, right: 8, left: 0, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                    <XAxis dataKey="bucket" tick={{ fill: colors.axis, fontSize: 10 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: colors.tooltipBg,
                        borderColor: colors.tooltipBorder,
                        borderRadius: "12px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="transaction_count" name="Orders" fill={colors.violet} radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Row 5: Custom SVG Hourly Velocity Strip + Day of Week */}
          {salesDist && salesDist.hourly_breakdown.length > 0 && (
            <section className="insightx-card rounded-2xl p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-ink-primary">
                    Hourly checkout intensity
                  </h2>
                  <p className="mt-0.5 text-xs text-ink-secondary">
                    Transaction volume across store operating hours (from POS timestamps)
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 text-[11px] text-ink-secondary">
                  {salesDist.payment_methods.map((pm) => (
                    <span
                      key={pm.payment_method}
                      className="rounded-full border border-borderc bg-elevated px-2.5 py-0.5 tabular-nums"
                    >
                      {pm.payment_method}: {formatPercent(pm.share_pct, 1)}
                    </span>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-6 gap-2 sm:grid-cols-12">
                {salesDist.hourly_breakdown.map((h) => {
                  const intensity = h.transaction_count / maxHourlyTx;
                  return (
                    <div
                      key={h.hour}
                      title={`${h.hour_label}: ${h.transaction_count} orders (${formatINR(h.total_revenue)})`}
                      className="rounded-xl border border-borderc p-2 text-center tabular-nums"
                      style={{
                        backgroundColor: `rgba(117, 101, 246, ${0.08 + intensity * 0.45})`,
                      }}
                    >
                      <div className="text-[10px] font-semibold text-ink-secondary">
                        {h.hour_label}
                      </div>
                      <div className="mt-1 text-xs font-bold text-ink-primary">
                        {formatNumber(h.transaction_count)}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
};
