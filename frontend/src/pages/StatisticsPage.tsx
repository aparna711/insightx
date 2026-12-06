import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  BookOpen,
  Briefcase,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Link2,
  Loader2,
  RefreshCw,
  Sigma,
  TrendingUp,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { fetchRevenueTrend } from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { fetchCorrelations, fetchDescriptiveStats } from "../api/intelligenceApi";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { useTheme } from "../hooks/useTheme";
import {
  CategoryFrequencyGroup,
  CorrelationsResponse,
  DescriptiveStatsResponse,
  NotableCorrelationPair,
  ScatterPoint,
  VariableDescriptiveStats,
} from "../types/intelligence";
import { formatNumber, formatPercent } from "../utils/format";
import {
  formatAxisTick,
  formatMetricValue,
  resolveMetricUnit,
} from "../utils/metricUnits";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

type ViewMode = "owner" | "analyst";
type CorrMethod = "pearson" | "spearman" | "covariance";

const DATASETS = [
  { value: "sale_items", label: "Sale Items" },
  { value: "sales", label: "Sales" },
  { value: "wastage", label: "Wastage" },
  { value: "products", label: "Products" },
  { value: "inventory", label: "Inventory" },
  { value: "replacements", label: "Replacements" },
  { value: "complaints", label: "Complaints" },
];

const CORRELATION_SCOPES = [
  { value: "branch_metrics", label: "Branch Metrics (Cross-Table)" },
  { value: "sale_items", label: "Sale Items" },
  { value: "sales", label: "Sales" },
  { value: "products", label: "Products" },
  { value: "wastage", label: "Wastage" },
  { value: "inventory", label: "Inventory" },
];

const METRIC_GUIDES: Array<{ term: string; short: string; retailMeaning: string }> = [
  {
    term: "n (records)",
    short: "Total non-empty observations",
    retailMeaning: "Number of records included after date and branch filters.",
  },
  {
    term: "Mean (data unit)",
    short: "Arithmetic average",
    retailMeaning: "Sum divided by count; sensitive to rare bulk orders or spikes.",
  },
  {
    term: "Median (data unit)",
    short: "Middle (50th percentile) value",
    retailMeaning: "Best reflection of a typical bill, SKU, or write-off without outlier distortion.",
  },
  {
    term: "Mode (data unit)",
    short: "Most frequent value",
    retailMeaning: "Commonest price point, pack size, or transaction total.",
  },
  {
    term: "Std Dev & CV %",
    short: "Spread around the mean (CV = Std Dev / |Mean| × 100%)",
    retailMeaning: "CV < 20% = steady; 20–50% = moderate swings; > 50% = wide variation.",
  },
  {
    term: "IQR (data unit)",
    short: "Middle-50% spread (Q3 − Q1)",
    retailMeaning: "Shows the core operating range ignoring top/bottom 25% extremes.",
  },
  {
    term: "Skew & Kurtosis (index)",
    short: "Dimensionless tail asymmetry & peak heaviness",
    retailMeaning: "Not Rupees or counts—Skew > 0.75 flags rare high spikes pulling the upper tail.",
  },
  {
    term: "Frequency (records, %)",
    short: "Category & bin counts / % shares",
    retailMeaning: "Shows how many records fall into each payment method, reason, or bin.",
  },
  {
    term: "Pearson / Spearman / Cov",
    short: "Dimensionless r/ρ (-1 to +1) or unit×unit covariance",
    retailMeaning: "Measures whether two metrics rise or fall together (association, not causation).",
  },
];

const TABLE_HEADER_TIPS: Record<string, string> = {
  Unit: "Measurement unit for this metric (₹, units, %, hours, days).",
  n: "Sample size in records.",
  Mean: "Arithmetic average in the variable's unit.",
  Median: "Middle value (50th percentile) in the variable's unit.",
  Mode: "Most frequently occurring value in the variable's unit.",
  Min: "Lowest recorded value in the variable's unit.",
  Max: "Highest recorded value in the variable's unit.",
  "Std Dev": "Typical spread around the mean in the variable's unit.",
  IQR: "Interquartile Range (Q3 - Q1) in the variable's unit.",
  "CV %": "Coefficient of Variation (%) = Std Dev / |Mean| × 100. <20% steady, 20-50% moderate, >50% wide swings.",
  Skew: "Dimensionless index of tail asymmetry (>0.75 = right tail spikes).",
  Kurtosis: "Dimensionless index of tail heaviness / outlier extremity.",
};

function labelWithUnit(label: string, unit: string): string {
  if (!unit) return label;
  if (label.includes(`(${unit})`)) return label;
  return `${label} (${unit})`;
}

function getConsistencyClassification(cvPct: number | null | undefined): {
  label: "Steady" | "Moderate swings" | "Wide swings" | "Insufficient baseline";
  badgeClass: string;
  summary: string;
} {
  if (cvPct === null || cvPct === undefined || !Number.isFinite(cvPct)) {
    return {
      label: "Insufficient baseline",
      badgeClass: "bg-elevated text-ink-secondary",
      summary: "The average is near zero, so relative swing % is omitted.",
    };
  }
  if (cvPct < 20) {
    return {
      label: "Steady",
      badgeClass: "bg-[#27B78A]/15 text-[#27B78A]",
      summary: `Low variability (${formatPercent(cvPct, 1)} CV) — day-to-day figures stay tightly clustered.`,
    };
  }
  if (cvPct <= 50) {
    return {
      label: "Moderate swings",
      badgeClass: "bg-[#55A6F6]/15 text-[#55A6F6]",
      summary: `Moderate variability (${formatPercent(cvPct, 1)} CV) — normal retail ups and downs across items/days.`,
    };
  }
  return {
    label: "Wide swings",
    badgeClass: "bg-[#F4AD4E]/15 text-[#F4AD4E]",
    summary: `High variability (${formatPercent(cvPct, 1)} CV) — values vary widely from small entries to large peaks.`,
  };
}

function getTopPairFallback(
  corrData: CorrelationsResponse | null,
  method: CorrMethod
): NotableCorrelationPair | null {
  if (!corrData) return null;
  if (corrData.notable_pairs && corrData.notable_pairs.length > 0) {
    return corrData.notable_pairs[0];
  }
  const metaMap = new Map(corrData.variables.map((v) => [v.key, v]));
  let best: NotableCorrelationPair | null = null;
  for (const cell of corrData.matrix) {
    if (cell.var_x >= cell.var_y || cell.sample_size < 3) continue;
    const val =
      method === "spearman"
        ? cell.spearman_rho
        : method === "covariance"
          ? cell.covariance
          : cell.pearson_r;
    const pVal =
      method === "spearman"
        ? cell.spearman_p_value
        : method === "covariance"
          ? null
          : cell.pearson_p_value;
    if (!Number.isFinite(val)) continue;
    if (!best || Math.abs(val) > Math.abs(best.value)) {
      const mx = metaMap.get(cell.var_x);
      const my = metaMap.get(cell.var_y);
      const ux = resolveMetricUnit(cell.var_x, mx?.unit);
      const uy = resolveMetricUnit(cell.var_y, my?.unit);
      const absCorr = Math.abs(method === "covariance" ? cell.pearson_r : val);
      best = {
        var_x: cell.var_x,
        var_y: cell.var_y,
        label_x: mx?.label || cell.var_x,
        label_y: my?.label || cell.var_y,
        unit_x: ux,
        unit_y: uy,
        metric_unit:
          method === "covariance"
            ? `${ux || "unit"} × ${uy || "unit"}`
            : "dimensionless",
        value: val,
        p_value: pVal,
        sample_size: cell.sample_size,
        direction: val > 0 ? "positive" : val < 0 ? "negative" : "neutral",
        strength: absCorr >= 0.65 ? "strong" : absCorr >= 0.35 ? "moderate" : "weak",
      };
    }
  }
  return best;
}

const BoxplotSvg: React.FC<{ stat: VariableDescriptiveStats; brandColor: string }> = ({
  stat,
  brandColor,
}) => {
  const unit = resolveMetricUnit(stat.variable, stat.unit);
  const span = stat.max - stat.min;
  const toX = (val: number) =>
    span <= 0 ? 180 : 24 + ((val - stat.min) / span) * 312;

  const xMin = toX(stat.min);
  const xQ1 = toX(stat.q1);
  const xMed = toX(stat.median);
  const xQ3 = toX(stat.q3);
  const xMax = toX(stat.max);

  return (
    <svg
      viewBox="0 0 360 96"
      className="h-24 w-full"
      role="img"
      aria-label={`Boxplot for ${stat.label} (${unit || "value"})`}
    >
      <line x1={xMin} y1={40} x2={xQ1} y2={40} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xQ3} y1={40} x2={xMax} y2={40} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xMin} y1={28} x2={xMin} y2={52} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xMax} y1={28} x2={xMax} y2={52} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <rect
        x={Math.min(xQ1, xQ3)}
        y={20}
        width={Math.max(4, Math.abs(xQ3 - xQ1))}
        height={40}
        rx={6}
        fill={brandColor}
        fillOpacity={0.22}
        stroke={brandColor}
        strokeWidth={2}
      />
      <line x1={xMed} y1={20} x2={xMed} y2={60} stroke="#27B78A" strokeWidth={2.5} />
      <text x={20} y={82} fontSize="10" fill="currentColor" className="text-ink-secondary">
        Min: {formatMetricValue(stat.min, stat.variable, unit, { compact: unit === "₹" })}
      </text>
      <text x={180} y={82} fontSize="10" textAnchor="middle" fill="#27B78A" fontWeight="600">
        Med: {formatMetricValue(stat.median, stat.variable, unit, { compact: unit === "₹" })}
      </text>
      <text x={340} y={82} fontSize="10" textAnchor="end" fill="currentColor" className="text-ink-secondary">
        Max: {formatMetricValue(stat.max, stat.variable, unit, { compact: unit === "₹" })}
      </text>
    </svg>
  );
};

interface HistogramChartProps {
  stat: VariableDescriptiveStats;
  colors: {
    brand: string;
    grid: string;
    axis: string;
    tooltipBg: string;
    tooltipBorder: string;
  };
  heightClass?: string;
}

const DistributionHistogramChart: React.FC<HistogramChartProps> = ({
  stat,
  colors,
  heightClass = "h-64",
}) => {
  const unit = resolveMetricUnit(stat.variable, stat.unit);
  const totalCount = Math.max(1, stat.count);
  const chartRows = useMemo(
    () =>
      stat.histogram.map((bin) => ({
        ...bin,
        share_pct: Number(((bin.count / totalCount) * 100).toFixed(1)),
      })),
    [stat.histogram, totalCount]
  );

  return (
    <div className={`${heightClass} w-full`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartRows} margin={{ top: 8, right: 12, left: 12, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
          <XAxis
            dataKey="bin_label"
            tick={{ fill: colors.axis, fontSize: 10 }}
            axisLine={false}
            tickLine={false}
            label={{
              value: labelWithUnit(stat.label, unit),
              position: "insideBottom",
              offset: -14,
              fill: colors.axis,
              fontSize: 11,
            }}
          />
          <YAxis
            tickFormatter={(v) => formatNumber(Number(v))}
            tick={{ fill: colors.axis, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            width={58}
            label={{
              value: "Frequency (records)",
              angle: -90,
              position: "insideLeft",
              style: { textAnchor: "middle", fill: colors.axis, fontSize: 11 },
            }}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const item = payload[0].payload as (typeof chartRows)[number];
              return (
                <div
                  style={{
                    backgroundColor: colors.tooltipBg,
                    borderColor: colors.tooltipBorder,
                  }}
                  className="rounded-xl border px-3 py-2 text-xs shadow-md"
                >
                  <div className="font-semibold text-ink-primary">
                    Range: {formatMetricValue(item.bin_start, stat.variable, unit, { precise: false })} –{" "}
                    {formatMetricValue(item.bin_end, stat.variable, unit, { precise: false })}
                  </div>
                  <div className="mt-1 text-brand font-bold tabular-nums">
                    Frequency: {formatNumber(item.count)} records ({formatPercent(item.share_pct, 1)})
                  </div>
                </div>
              );
            }}
          />
          <Bar dataKey="count" name="Frequency (records)" fill={colors.brand} radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

const FrequencyBreakdownSection: React.FC<{
  groups: CategoryFrequencyGroup[];
  ownerFriendly?: boolean;
}> = ({ groups, ownerFriendly = false }) => {
  if (!groups.length) return null;
  return (
    <section className="insightx-card rounded-2xl p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-ink-primary">
            {ownerFriendly
              ? "Most common categories & options (Frequency)"
              : "Categorical frequency distributions"}
          </h2>
          <p className="text-xs text-ink-secondary">
            {ownerFriendly
              ? "Record counts (records) and share (%) of what customers and stores record most often"
              : "Observed frequency in records and percentage share (%) across categorical fields"}
          </p>
        </div>
        <span className="rounded-full bg-elevated px-2.5 py-1 text-[11px] font-semibold text-ink-secondary">
          Unit: records (% share)
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {groups.map((grp) => {
          const unitLabel = grp.unit || "records";
          return (
            <div
              key={grp.field}
              className="rounded-xl border border-borderc bg-elevated/35 p-4"
            >
              <div className="mb-3 flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-ink-primary">{grp.label}</span>
                <span className="text-[11px] text-ink-secondary tabular-nums">
                  {formatNumber(grp.total_count)} {unitLabel}
                </span>
              </div>
              <div className="space-y-2.5">
                {grp.items.slice(0, 5).map((item) => {
                  const itemUnit = item.unit || unitLabel;
                  return (
                    <div key={item.value} className="space-y-1 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-medium text-ink-primary">
                          {item.value}
                        </span>
                        <span className="shrink-0 text-[11px] text-ink-secondary tabular-nums">
                          {formatNumber(item.count)} {itemUnit} ({formatPercent(item.share_pct, 1)})
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-borderc">
                        <div
                          style={{ width: `${Math.min(100, Math.max(2, item.share_pct))}%` }}
                          className="h-full rounded-full bg-brand"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};

export const StatisticsPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { resolvedTheme } = useTheme();

  const [viewMode, setViewMode] = useState<ViewMode>("owner");
  const [showGuide, setShowGuide] = useState<boolean>(false);

  const [dataset, setDataset] = useState<string>("sale_items");
  const [corrScope, setCorrScope] = useState<string>("branch_metrics");
  const [corrMethod, setCorrMethod] = useState<CorrMethod>("pearson");
  const [selectedVar, setSelectedVar] = useState<string>("");
  const [scatterX, setScatterX] = useState<string>("");
  const [scatterY, setScatterY] = useState<string>("");

  const [anchorEnd, setAnchorEnd] = useState<string | null>(null);
  const [anchorReady, setAnchorReady] = useState<boolean>(false);

  const [descData, setDescData] = useState<DescriptiveStatsResponse | null>(null);
  const [corrData, setCorrData] = useState<CorrelationsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await fetchRevenueTrend({}, "day");
        if (active) setAnchorEnd(resolveAnchorEndDate(res.series));
      } catch {
        // Ignore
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

  const filters = useMemo(
    () => ({
      start_date: dateWindow.start_date,
      end_date: dateWindow.end_date,
    }),
    [dateWindow.start_date, dateWindow.end_date]
  );

  const loadStats = useCallback(async () => {
    if (!anchorReady) return;
    setLoading(true);
    setError(null);
    try {
      const [dRes, cRes] = await Promise.all([
        fetchDescriptiveStats(dataset, filters),
        fetchCorrelations(
          corrScope,
          filters,
          scatterX || undefined,
          scatterY || undefined,
          corrMethod
        ),
      ]);
      setDescData(dRes);
      setCorrData(cRes);
      if (dRes.variables.length > 0 && !dRes.variables.some((v) => v.variable === selectedVar)) {
        setSelectedVar(dRes.variables[0].variable);
      }
      if (cRes.scatter_x && !scatterX) setScatterX(cRes.scatter_x);
      if (cRes.scatter_y && !scatterY) setScatterY(cRes.scatter_y);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [anchorReady, dataset, corrScope, corrMethod, filters, scatterX, scatterY, selectedVar]);

  useEffect(() => {
    void loadStats();
  }, [loadStats]);

  const activeVarStats = useMemo(() => {
    if (!descData?.variables.length) return null;
    return (
      descData.variables.find((v) => v.variable === selectedVar) ||
      descData.variables[0]
    );
  }, [descData, selectedVar]);

  const activeUnit = activeVarStats
    ? resolveMetricUnit(activeVarStats.variable, activeVarStats.unit)
    : "";

  const colors = useMemo(
    () => ({
      brand: resolvedTheme === "dark" ? "#9185FF" : "#7565F6",
      grid: resolvedTheme === "dark" ? "#222E46" : "#E8ECF4",
      axis: resolvedTheme === "dark" ? "#9AA8BD" : "#8490A5",
      tooltipBg: resolvedTheme === "dark" ? "#1B263B" : "#FFFFFF",
      tooltipBorder: resolvedTheme === "dark" ? "#263249" : "#E4E8F2",
    }),
    [resolvedTheme]
  );

  const corrLookup = useMemo(() => {
    const map = new Map<string, NonNullable<typeof corrData>["matrix"][number]>();
    for (const cell of corrData?.matrix || []) {
      map.set(`${cell.var_x}__${cell.var_y}`, cell);
    }
    return map;
  }, [corrData]);

  const corrVarMetaMap = useMemo(() => {
    const map = new Map<string, { key: string; label: string; unit?: string }>();
    for (const v of corrData?.variables || []) {
      map.set(v.key, v);
    }
    return map;
  }, [corrData]);

  const topPair = useMemo(
    () => getTopPairFallback(corrData, corrMethod),
    [corrData, corrMethod]
  );

  const scatterMeta = useMemo(() => {
    const xKey = corrData?.scatter_x || "";
    const yKey = corrData?.scatter_y || "";
    const xMeta = corrVarMetaMap.get(xKey);
    const yMeta = corrVarMetaMap.get(yKey);
    const xUnit = resolveMetricUnit(xKey, xMeta?.unit);
    const yUnit = resolveMetricUnit(yKey, yMeta?.unit);
    const xLabel = labelWithUnit(xMeta?.label || xKey, xUnit);
    const yLabel = labelWithUnit(yMeta?.label || yKey, yUnit);
    const pairCell = corrLookup.get(`${xKey}__${yKey}`);
    const pairScore =
      corrMethod === "spearman"
        ? pairCell?.spearman_rho
        : corrMethod === "covariance"
          ? pairCell?.covariance
          : pairCell?.pearson_r;
    const scoreScale =
      corrMethod === "covariance"
        ? `${xUnit || "unit"} × ${yUnit || "unit"}`
        : "dimensionless (-1 to +1)";
    return {
      xKey,
      yKey,
      xUnit,
      yUnit,
      xLabel,
      yLabel,
      pairScore,
      scoreScale,
    };
  }, [corrData, corrVarMetaMap, corrLookup, corrMethod]);

  const ownerInsights = useMemo(() => {
    if (!activeVarStats) return null;
    const unit = resolveMetricUnit(activeVarStats.variable, activeVarStats.unit);
    const consistency = getConsistencyClassification(activeVarStats.cv_pct);
    const hasHighSpikes =
      activeVarStats.skewness > 0.75 ||
      (activeVarStats.q3 > 0 && activeVarStats.max > activeVarStats.q3 * 2.5) ||
      activeVarStats.outliers_count > 0;

    const varTitle = activeVarStats.label.replace(/\s*\([^)]*\)\s*/g, "").trim();
    const medianStr = formatMetricValue(activeVarStats.median, activeVarStats.variable, unit);
    const meanStr = formatMetricValue(activeVarStats.mean, activeVarStats.variable, unit);
    const q1Str = formatMetricValue(activeVarStats.q1, activeVarStats.variable, unit);
    const q3Str = formatMetricValue(activeVarStats.q3, activeVarStats.variable, unit);
    const iqrStr = formatMetricValue(activeVarStats.iqr, activeVarStats.variable, unit);
    const maxStr = formatMetricValue(activeVarStats.max, activeVarStats.variable, unit);

    let relationshipCard: {
      headline: string;
      badge: string;
      badgeClass: string;
      detail: string;
    };

    if (!topPair) {
      relationshipCard = {
        headline: "Need 3+ paired records",
        badge: "Not enough data",
        badgeClass: "bg-elevated text-ink-secondary",
        detail:
          "Upload or widen the timeframe to compare how store or transaction metrics move together.",
      };
    } else {
      const cleanX = topPair.label_x.replace(/\s*\([^)]*\)\s*/g, "").trim();
      const cleanY = topPair.label_y.replace(/\s*\([^)]*\)\s*/g, "").trim();
      const ux = resolveMetricUnit(topPair.var_x, topPair.unit_x);
      const uy = resolveMetricUnit(topPair.var_y, topPair.unit_y);
      const scopeNoun =
        corrScope === "branch_metrics"
          ? "Across branches"
          : `Within ${corrScope.replace("_", " ")}`;
      const moveVerb =
        topPair.direction === "negative"
          ? `higher ${cleanX} (${ux || "value"}) tends to move with lower ${cleanY} (${uy || "value"})`
          : `higher ${cleanX} (${ux || "value"}) tends to move together with higher ${cleanY} (${uy || "value"})`;
      const strengthText =
        topPair.strength === "strong"
          ? "Strong link"
          : topPair.strength === "moderate"
            ? "Moderate link"
            : "Mild link";
      const metricTag =
        corrMethod === "covariance"
          ? `cov = ${topPair.value.toFixed(1)} (${topPair.metric_unit || "cov"})`
          : `${corrMethod === "spearman" ? "ρ" : "r"} = ${topPair.value.toFixed(2)} (dimensionless)`;

      relationshipCard = {
        headline: `${cleanX} (${ux || "val"}) ↔ ${cleanY} (${uy || "val"})`,
        badge: `${strengthText} · ${metricTag}`,
        badgeClass:
          topPair.direction === "negative"
            ? "bg-rose-500/15 text-rose-500"
            : "bg-[#27B78A]/15 text-[#27B78A]",
        detail: `${scopeNoun}, ${moveVerb}. Association only — this shows co-movement, not guaranteed cause and effect.`,
      };
    }

    return {
      unit,
      varTitle,
      medianStr,
      meanStr,
      q1Str,
      q3Str,
      iqrStr,
      maxStr,
      consistency,
      hasHighSpikes,
      relationshipCard,
    };
  }, [activeVarStats, topPair, corrScope, corrMethod]);

  const frequencyGroups = descData?.frequency_distributions || [];
  const isEmptyDataset =
    !loading && (!descData || descData.row_count === 0 || descData.variables.length === 0);

  return (
    <div className="space-y-6">
      {/* Control Bar */}
      <div className="insightx-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-3">
          {/* Owner vs Analyst Mode Toggle */}
          <div
            role="group"
            aria-label="Statistics view mode"
            className="inline-flex rounded-xl border border-borderc bg-elevated p-0.5 text-xs"
          >
            <button
              type="button"
              onClick={() => setViewMode("owner")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition-colors ${
                viewMode === "owner"
                  ? "bg-brand text-white shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <Briefcase className="h-3.5 w-3.5" />
              Owner Mode
            </button>
            <button
              type="button"
              onClick={() => setViewMode("analyst")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition-colors ${
                viewMode === "analyst"
                  ? "bg-brand text-white shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <Sigma className="h-3.5 w-3.5" />
              Analyst Mode
            </button>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs">
            <span className="font-medium text-ink-secondary">Dataset:</span>
            <select
              aria-label="Descriptive dataset"
              value={dataset}
              onChange={(e) => {
                setDataset(e.target.value);
                setSelectedVar("");
              }}
              className="bg-transparent font-semibold text-ink-primary focus:outline-none"
            >
              {DATASETS.map((d) => (
                <option key={d.value} value={d.value} className="bg-card">
                  {d.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs">
            <span className="font-medium text-ink-secondary">Correlation scope:</span>
            <select
              aria-label="Correlation scope"
              value={corrScope}
              onChange={(e) => {
                setCorrScope(e.target.value);
                setScatterX("");
                setScatterY("");
              }}
              className="bg-transparent font-semibold text-ink-primary focus:outline-none"
            >
              {CORRELATION_SCOPES.map((s) => (
                <option key={s.value} value={s.value} className="bg-card">
                  {s.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {viewMode === "analyst" && (
            <button
              type="button"
              onClick={() => setShowGuide((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card"
            >
              <BookOpen className="h-3.5 w-3.5 text-brand" />
              Metric guide
              {showGuide ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          )}
          <button
            type="button"
            onClick={() => void loadStats()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-brand ${loading ? "animate-spin" : ""}`} />
            Recompute SciPy stats
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-500">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && !descData ? (
        <div className="flex items-center justify-center py-16 text-xs text-ink-secondary">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-brand" />
          Computing NumPy / SciPy distributions and correlations...
        </div>
      ) : isEmptyDataset ? (
        <div className="insightx-card rounded-2xl p-10 text-center">
          <h2 className="text-base font-bold text-ink-primary">
            No statistical records found for {dataset}
          </h2>
          <p className="mt-1.5 text-xs text-ink-secondary">
            Try switching the TopBar timeframe to <strong>All time</strong> or uploading CSV records first.
          </p>
        </div>
      ) : (
        <>
          {/* OWNER MODE */}
          {viewMode === "owner" && activeVarStats && ownerInsights && (
            <>
              <div className="insightx-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3.5">
                <div>
                  <h2 className="text-sm font-bold text-ink-primary">
                    Plain-language retail summary ·{" "}
                    {DATASETS.find((d) => d.value === dataset)?.label}
                  </h2>
                  <p className="text-xs text-ink-secondary tabular-nums">
                    Based on {formatNumber(descData?.row_count || 0)} records · Active unit:{" "}
                    <span className="font-semibold text-brand">
                      {ownerInsights.unit || "dimensionless"}
                    </span>
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Metric to summarize"
                    value={activeVarStats.variable}
                    onChange={(e) => setSelectedVar(e.target.value)}
                    className="rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary focus:border-brand focus:outline-none"
                  >
                    {descData?.variables.map((v) => {
                      const u = resolveMetricUnit(v.variable, v.unit);
                      return (
                        <option key={v.variable} value={v.variable} className="bg-card">
                          {labelWithUnit(v.label, u)}
                        </option>
                      );
                    })}
                  </select>
                </div>
              </div>

              {/* 4 Plain-Language Retail Summary Cards */}
              <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      1. Typical Value ({ownerInsights.unit || "value"})
                    </span>
                    <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
                      <TrendingUp className="h-4 w-4" />
                    </div>
                  </div>
                  <div className="mt-3 text-2xl font-bold text-ink-primary tabular-nums">
                    {ownerInsights.medianStr}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    A typical <strong className="text-ink-primary">{ownerInsights.varTitle}</strong> is{" "}
                    <strong className="text-ink-primary">{ownerInsights.medianStr}</strong> (overall average is{" "}
                    <span className="font-semibold text-ink-primary">{ownerInsights.meanStr}</span>). The median
                    reflects a normal entry without rare bulk orders or spikes skewing it.
                  </p>
                </div>

                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      2. Consistency (CV % & IQR in {ownerInsights.unit || "value"})
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold ${ownerInsights.consistency.badgeClass}`}
                    >
                      <Activity className="h-3 w-3" />
                      {ownerInsights.consistency.label}
                    </span>
                  </div>
                  <div className="mt-3 text-lg font-bold text-ink-primary tabular-nums">
                    Middle 50%: {ownerInsights.q1Str} – {ownerInsights.q3Str}
                    <span className="ml-2 text-xs font-medium text-ink-secondary">
                      (IQR: {ownerInsights.iqrStr})
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {ownerInsights.consistency.summary} Half of all records sit between{" "}
                    <span className="font-semibold text-ink-primary">{ownerInsights.q1Str}</span> and{" "}
                    <span className="font-semibold text-ink-primary">{ownerInsights.q3Str}</span>.
                  </p>
                </div>

                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      3. Unusual Spikes ({ownerInsights.unit || "value"})
                    </span>
                    <div
                      className={`flex h-8 w-8 items-center justify-center rounded-xl ${
                        ownerInsights.hasHighSpikes
                          ? "bg-[#F4AD4E]/15 text-[#F4AD4E]"
                          : "bg-[#27B78A]/15 text-[#27B78A]"
                      }`}
                    >
                      <Zap className="h-4 w-4" />
                    </div>
                  </div>
                  <div className="mt-3 flex items-baseline gap-2">
                    <span className="text-2xl font-bold text-ink-primary tabular-nums">
                      Peak: {ownerInsights.maxStr}
                    </span>
                    {activeVarStats.outliers_count > 0 && (
                      <span className="rounded-full bg-[#F4AD4E]/15 px-2 py-0.5 text-[11px] font-semibold text-[#F4AD4E] tabular-nums">
                        {formatNumber(activeVarStats.outliers_count)} outlier records
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {ownerInsights.hasHighSpikes
                      ? `A few unusually high entries—up to ${ownerInsights.maxStr}—pull the upper tail out compared to the typical ${ownerInsights.medianStr} (skewness index ${activeVarStats.skewness.toFixed(2)}, dimensionless).`
                      : `Values are fairly balanced without extreme upper spikes compared to the typical ${ownerInsights.medianStr}.`}
                  </p>
                </div>

                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      4. What Moves Together
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold ${ownerInsights.relationshipCard.badgeClass}`}
                    >
                      <Link2 className="h-3 w-3" />
                      {ownerInsights.relationshipCard.badge}
                    </span>
                  </div>
                  <div className="mt-3 text-lg font-bold text-ink-primary">
                    {ownerInsights.relationshipCard.headline}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {ownerInsights.relationshipCard.detail}
                  </p>
                </div>
              </section>

              {/* Frequency Distribution Chart in Owner Mode */}
              <section className="insightx-card rounded-2xl p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-ink-primary">
                      How {ownerInsights.varTitle} ({ownerInsights.unit || "value"}) is distributed
                    </h2>
                    <p className="text-xs text-ink-secondary">
                      X-axis: {labelWithUnit(activeVarStats.label, ownerInsights.unit)} · Y-axis:
                      Frequency in records (hover bars for counts and % share)
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setViewMode("analyst")}
                    className="rounded-lg border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-brand hover:bg-card"
                  >
                    Open full Analyst Mode →
                  </button>
                </div>
                <DistributionHistogramChart
                  stat={activeVarStats}
                  colors={colors}
                  heightClass="h-64"
                />
              </section>

              <FrequencyBreakdownSection groups={frequencyGroups} ownerFriendly />
            </>
          )}

          {/* ANALYST MODE */}
          {viewMode === "analyst" && (
            <>
              {/* Compact Executive Takeaways Banner */}
              {activeVarStats && ownerInsights && (
                <section className="insightx-card rounded-2xl p-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4 text-xs">
                    <div className="rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Typical ({ownerInsights.varTitle})
                      </div>
                      <div className="mt-1 font-bold text-ink-primary tabular-nums">
                        Med {ownerInsights.medianStr} · Mean {ownerInsights.meanStr}
                      </div>
                    </div>
                    <div className="rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Consistency ({ownerInsights.unit || "value"})
                      </div>
                      <div className="mt-1 font-bold text-ink-primary tabular-nums">
                        {ownerInsights.consistency.label} · IQR {ownerInsights.iqrStr}
                      </div>
                    </div>
                    <div className="rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Spikes & Shape
                      </div>
                      <div className="mt-1 font-bold text-ink-primary tabular-nums">
                        Max {ownerInsights.maxStr} · Skew {activeVarStats.skewness.toFixed(2)} (index)
                      </div>
                    </div>
                    <div className="rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Top Co-Movement
                      </div>
                      <div className="mt-1 truncate font-bold text-ink-primary">
                        {ownerInsights.relationshipCard.headline}
                      </div>
                    </div>
                  </div>
                </section>
              )}

              {/* Collapsible Metric Guide */}
              {showGuide && (
                <section className="insightx-card rounded-2xl p-5">
                  <div className="mb-3">
                    <h2 className="text-sm font-bold text-ink-primary">
                      Statistical Metric & Unit Reference Guide
                    </h2>
                    <p className="text-xs text-ink-secondary">
                      Measurement units and practical retail interpretation for every column
                    </p>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {METRIC_GUIDES.map((g) => (
                      <div
                        key={g.term}
                        className="rounded-xl border border-borderc bg-elevated/35 p-3 text-xs"
                      >
                        <div className="font-bold text-brand">{g.term}</div>
                        <div className="mt-0.5 font-semibold text-ink-primary">{g.short}</div>
                        <p className="mt-1 leading-relaxed text-ink-secondary">{g.retailMeaning}</p>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Descriptive Statistics Table */}
              <section className="insightx-card rounded-2xl overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderc px-5 py-3.5">
                  <div>
                    <h2 className="text-base font-bold text-ink-primary">
                      Descriptive statistics · {dataset}
                    </h2>
                    <p className="text-xs text-ink-secondary tabular-nums">
                      {formatNumber(descData?.row_count || 0)} records analyzed via NumPy & SciPy ·
                      Values formatted in each variable&apos;s unit
                    </p>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                      <tr>
                        <th className="px-3 py-2.5">Variable</th>
                        <th title={TABLE_HEADER_TIPS.Unit} className="px-3 py-2.5">
                          Unit
                        </th>
                        {(
                          [
                            "n",
                            "Mean",
                            "Median",
                            "Mode",
                            "Min",
                            "Max",
                            "Std Dev",
                            "IQR",
                            "CV %",
                            "Skew",
                            "Kurtosis",
                          ] as const
                        ).map((colHeader) => (
                          <th
                            key={colHeader}
                            title={TABLE_HEADER_TIPS[colHeader]}
                            className="px-3 py-2.5 text-right"
                          >
                            <span className="inline-flex items-center justify-end gap-1 cursor-help">
                              {colHeader}
                              <HelpCircle className="h-3 w-3 opacity-60" />
                            </span>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderc/70">
                      {descData?.variables.map((v) => {
                        const unit = resolveMetricUnit(v.variable, v.unit);
                        return (
                          <tr
                            key={v.variable}
                            onClick={() => setSelectedVar(v.variable)}
                            className={`cursor-pointer hover:bg-elevated/50 ${
                              activeVarStats?.variable === v.variable ? "bg-brand-soft/40" : ""
                            }`}
                          >
                            <td className="px-3 py-2.5 font-semibold text-ink-primary">
                              {v.label}
                            </td>
                            <td className="px-3 py-2.5">
                              <span className="inline-flex rounded-full bg-elevated px-2 py-0.5 text-[10px] font-semibold text-brand">
                                {unit || "dimless"}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatNumber(v.count)} records
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold text-brand">
                              {formatMetricValue(v.mean, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatMetricValue(v.median, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {v.mode !== null && v.mode !== undefined
                                ? formatMetricValue(v.mode, v.variable, unit)
                                : "—"}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatMetricValue(v.min, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatMetricValue(v.max, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatMetricValue(v.std_dev, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {formatMetricValue(v.iqr, v.variable, unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              {v.cv_pct !== null && v.cv_pct !== undefined && Number.isFinite(v.cv_pct)
                                ? formatPercent(v.cv_pct, 1)
                                : "—"}
                            </td>
                            <td className="px-3 py-2.5 text-right" title="Dimensionless index">
                              {v.skewness.toFixed(2)}
                            </td>
                            <td className="px-3 py-2.5 text-right" title="Dimensionless index">
                              {v.kurtosis.toFixed(2)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* Histogram + Custom SVG Boxplot */}
              {activeVarStats && (
                <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                  <div className="insightx-card rounded-2xl p-5 lg:col-span-7">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="text-base font-bold text-ink-primary">
                          Frequency histogram · {labelWithUnit(activeVarStats.label, activeUnit)}
                        </h2>
                        <p className="text-xs text-ink-secondary tabular-nums">
                          Range {formatMetricValue(activeVarStats.range, activeVarStats.variable, activeUnit)} ·
                          Variance {formatNumber(activeVarStats.variance)} ({activeUnit || "unit"}²) ·{" "}
                          {formatNumber(activeVarStats.outliers_count)} IQR outliers (records)
                        </p>
                      </div>
                      <select
                        aria-label="Histogram variable"
                        value={activeVarStats.variable}
                        onChange={(e) => setSelectedVar(e.target.value)}
                        className="rounded-lg border border-borderc bg-elevated px-2.5 py-1 text-xs font-semibold text-ink-primary"
                      >
                        {descData?.variables.map((v) => {
                          const u = resolveMetricUnit(v.variable, v.unit);
                          return (
                            <option key={v.variable} value={v.variable} className="bg-card">
                              {labelWithUnit(v.label, u)}
                            </option>
                          );
                        })}
                      </select>
                    </div>

                    <DistributionHistogramChart
                      stat={activeVarStats}
                      colors={colors}
                      heightClass="h-64"
                    />
                  </div>

                  <div className="insightx-card flex flex-col justify-between rounded-2xl p-5 lg:col-span-5">
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <h2 className="text-base font-bold text-ink-primary">
                          Quartile & boxplot profile
                        </h2>
                        <span className="rounded-full bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand">
                          Unit: {activeUnit || "dimensionless"}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-ink-secondary">
                        Five-number summary & IQR spread for{" "}
                        {labelWithUnit(activeVarStats.label, activeUnit)}
                      </p>
                      <div className="mt-4 rounded-xl border border-borderc bg-elevated/40 p-3">
                        <BoxplotSvg stat={activeVarStats} brandColor={colors.brand} />
                      </div>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2.5 text-xs tabular-nums">
                      {[
                        ["P10", formatMetricValue(activeVarStats.p10, activeVarStats.variable, activeUnit)],
                        ["Q1 (25%)", formatMetricValue(activeVarStats.q1, activeVarStats.variable, activeUnit)],
                        ["Median", formatMetricValue(activeVarStats.median, activeVarStats.variable, activeUnit)],
                        ["Q3 (75%)", formatMetricValue(activeVarStats.q3, activeVarStats.variable, activeUnit)],
                        ["P90", formatMetricValue(activeVarStats.p90, activeVarStats.variable, activeUnit)],
                        ["IQR", formatMetricValue(activeVarStats.iqr, activeVarStats.variable, activeUnit)],
                      ].map(([lbl, val]) => (
                        <div key={String(lbl)} className="rounded-xl border border-borderc bg-elevated/40 p-2.5">
                          <div className="text-[10px] font-semibold uppercase text-ink-secondary">
                            {lbl}
                          </div>
                          <div className="mt-0.5 font-bold text-ink-primary">{val}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </section>
              )}

              {/* Categorical Frequency Breakdown */}
              <FrequencyBreakdownSection groups={frequencyGroups} />

              {/* Correlation Matrix Heatmap & Scatter Plot */}
              {corrData && corrData.variables.length >= 2 && (
                <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                  <div className="insightx-card rounded-2xl p-5 lg:col-span-7">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="text-base font-bold text-ink-primary">
                          Correlation & covariance matrix
                        </h2>
                        <p className="text-xs text-ink-secondary">
                          {corrMethod === "covariance"
                            ? "Covariance (unit_x × unit_y) — unscaled co-movement"
                            : `${corrMethod === "pearson" ? "Pearson r" : "Spearman ρ"}: dimensionless index (-1.00 to +1.00)`}
                        </p>
                      </div>
                      <div className="inline-flex rounded-lg border border-borderc bg-elevated p-0.5 text-xs">
                        {(["pearson", "spearman", "covariance"] as const).map((m) => (
                          <button
                            key={m}
                            type="button"
                            onClick={() => setCorrMethod(m)}
                            className={`rounded-md px-2.5 py-1 font-semibold capitalize ${
                              corrMethod === m
                                ? "bg-card text-brand shadow-sm"
                                : "text-ink-secondary hover:text-ink-primary"
                            }`}
                          >
                            {m}
                          </button>
                        ))}
                      </div>
                    </div>

                    {corrData.notable_pairs && corrData.notable_pairs.length > 0 && (
                      <div className="mb-3 flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] font-semibold text-ink-secondary">
                          Notable pairs:
                        </span>
                        {corrData.notable_pairs.slice(0, 4).map((np) => (
                          <button
                            key={`${np.var_x}-${np.var_y}`}
                            type="button"
                            onClick={() => {
                              setScatterX(np.var_x);
                              setScatterY(np.var_y);
                            }}
                            title={`Scale: ${np.metric_unit || "dimensionless"} (n = ${np.sample_size} records)`}
                            className="rounded-full border border-borderc bg-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-primary hover:border-brand hover:text-brand tabular-nums"
                          >
                            {np.var_x} ↔ {np.var_y}:{" "}
                            {corrMethod === "covariance"
                              ? `${np.value.toFixed(1)} (${np.metric_unit || "cov"})`
                              : `${np.value.toFixed(2)} (idx)`}
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse text-[11px] tabular-nums">
                        <thead>
                          <tr>
                            <th className="p-2 text-left text-ink-secondary">Variable (unit)</th>
                            {corrData.variables.map((v) => {
                              const u = resolveMetricUnit(v.key, v.unit);
                              return (
                                <th key={v.key} className="p-2 text-center font-semibold text-ink-secondary">
                                  {v.key}
                                  {u ? <span className="block text-[9px] font-normal">({u})</span> : null}
                                </th>
                              );
                            })}
                          </tr>
                        </thead>
                        <tbody>
                          {corrData.variables.map((vx) => {
                            const ux = resolveMetricUnit(vx.key, vx.unit);
                            return (
                              <tr key={vx.key}>
                                <td className="p-2 font-semibold text-ink-primary">
                                  {vx.key} {ux ? <span className="text-[10px] text-ink-secondary">({ux})</span> : null}
                                </td>
                                {corrData.variables.map((vy) => {
                                  const uy = resolveMetricUnit(vy.key, vy.unit);
                                  const cell = corrLookup.get(`${vx.key}__${vy.key}`);
                                  const val =
                                    corrMethod === "pearson"
                                      ? cell?.pearson_r ?? 0
                                      : corrMethod === "spearman"
                                        ? cell?.spearman_rho ?? 0
                                        : cell?.covariance ?? 0;
                                  const pVal =
                                    corrMethod === "pearson"
                                      ? cell?.pearson_p_value
                                      : corrMethod === "spearman"
                                        ? cell?.spearman_p_value
                                        : undefined;
                                  const mag =
                                    corrMethod === "covariance"
                                      ? 0.12
                                      : Math.min(0.6, Math.abs(val) * 0.55);
                                  const bg =
                                    corrMethod === "covariance"
                                      ? "rgba(117,101,246,0.10)"
                                      : val >= 0
                                        ? `rgba(39, 183, 138, ${mag})`
                                        : `rgba(239, 68, 68, ${mag})`;
                                  const unitInfo =
                                    corrMethod === "covariance"
                                      ? `${ux || "unit"} × ${uy || "unit"}`
                                      : "dimensionless";
                                  return (
                                    <td
                                      key={vy.key}
                                      onClick={() => {
                                        if (vx.key !== vy.key) {
                                          setScatterX(vx.key);
                                          setScatterY(vy.key);
                                        }
                                      }}
                                      title={
                                        pVal !== undefined && pVal !== null
                                          ? `${vx.label} vs ${vy.label}: ${val.toFixed(3)} (${unitInfo}), p = ${pVal}, n = ${cell?.sample_size ?? 0} records`
                                          : `${vx.label} vs ${vy.label}: ${val.toFixed(2)} (${unitInfo}), n = ${cell?.sample_size ?? 0} records`
                                      }
                                      style={{ backgroundColor: bg }}
                                      className="cursor-pointer border border-borderc/60 p-2 text-center font-semibold text-ink-primary"
                                    >
                                      {corrMethod === "covariance" ? val.toFixed(1) : val.toFixed(2)}
                                    </td>
                                  );
                                })}
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className="insightx-card rounded-2xl p-5 lg:col-span-5">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="text-base font-bold text-ink-primary">Scatter plot</h2>
                        <p className="text-[11px] text-ink-secondary tabular-nums">
                          {scatterMeta.pairScore !== undefined
                            ? `${corrMethod === "pearson" ? "r" : corrMethod === "spearman" ? "ρ" : "cov"} = ${
                                corrMethod === "covariance"
                                  ? scatterMeta.pairScore.toFixed(1)
                                  : scatterMeta.pairScore.toFixed(2)
                              } (${scatterMeta.scoreScale})`
                            : "Select X and Y variables"}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 text-xs">
                        <select
                          aria-label="Scatter X variable"
                          value={corrData.scatter_x}
                          onChange={(e) => setScatterX(e.target.value)}
                          className="rounded-lg border border-borderc bg-elevated px-2 py-1 font-medium text-ink-primary"
                        >
                          {corrData.variables.map((v) => {
                            const u = resolveMetricUnit(v.key, v.unit);
                            return (
                              <option key={v.key} value={v.key} className="bg-card">
                                X: {v.key} {u ? `(${u})` : ""}
                              </option>
                            );
                          })}
                        </select>
                        <select
                          aria-label="Scatter Y variable"
                          value={corrData.scatter_y}
                          onChange={(e) => setScatterY(e.target.value)}
                          className="rounded-lg border border-borderc bg-elevated px-2 py-1 font-medium text-ink-primary"
                        >
                          {corrData.variables.map((v) => {
                            const u = resolveMetricUnit(v.key, v.unit);
                            return (
                              <option key={v.key} value={v.key} className="bg-card">
                                Y: {v.key} {u ? `(${u})` : ""}
                              </option>
                            );
                          })}
                        </select>
                      </div>
                    </div>

                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart margin={{ top: 10, right: 14, bottom: 24, left: 14 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
                          <XAxis
                            type="number"
                            dataKey="x"
                            name={scatterMeta.xLabel}
                            tickFormatter={(v) =>
                              formatAxisTick(Number(v), scatterMeta.xKey, scatterMeta.xUnit)
                            }
                            tick={{ fill: colors.axis, fontSize: 10 }}
                            label={{
                              value: scatterMeta.xLabel,
                              position: "insideBottom",
                              offset: -14,
                              fill: colors.axis,
                              fontSize: 10,
                            }}
                          />
                          <YAxis
                            type="number"
                            dataKey="y"
                            name={scatterMeta.yLabel}
                            tickFormatter={(v) =>
                              formatAxisTick(Number(v), scatterMeta.yKey, scatterMeta.yUnit)
                            }
                            tick={{ fill: colors.axis, fontSize: 10 }}
                            width={62}
                            label={{
                              value: scatterMeta.yLabel,
                              angle: -90,
                              position: "insideLeft",
                              style: { textAnchor: "middle", fill: colors.axis, fontSize: 10 },
                            }}
                          />
                          <ZAxis range={[40, 40]} />
                          <Tooltip
                            cursor={{ strokeDasharray: "3 3" }}
                            content={({ active, payload }) => {
                              if (!active || !payload?.length) return null;
                              const pt = payload[0].payload as ScatterPoint;
                              return (
                                <div
                                  style={{
                                    backgroundColor: colors.tooltipBg,
                                    borderColor: colors.tooltipBorder,
                                  }}
                                  className="rounded-xl border px-3 py-2 text-xs shadow-md"
                                >
                                  {pt.label && (
                                    <div className="mb-1 font-bold text-ink-primary">{pt.label}</div>
                                  )}
                                  <div className="text-ink-secondary tabular-nums">
                                    <span className="font-semibold text-ink-primary">
                                      {scatterMeta.xLabel}:
                                    </span>{" "}
                                    {formatMetricValue(pt.x, scatterMeta.xKey, scatterMeta.xUnit)}
                                  </div>
                                  <div className="text-ink-secondary tabular-nums">
                                    <span className="font-semibold text-ink-primary">
                                      {scatterMeta.yLabel}:
                                    </span>{" "}
                                    {formatMetricValue(pt.y, scatterMeta.yKey, scatterMeta.yUnit)}
                                  </div>
                                </div>
                              );
                            }}
                          />
                          <Scatter data={corrData.scatter_points} fill={colors.brand} />
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </section>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
};
