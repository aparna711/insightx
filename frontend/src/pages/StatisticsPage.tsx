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
  VariableDescriptiveStats,
} from "../types/intelligence";
import { formatINR, formatNumber } from "../utils/format";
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

const CURRENCY_VARIABLES = new Set([
  "net_amount",
  "gross_amount",
  "discount_amount",
  "net_revenue",
  "cogs",
  "unit_price",
  "unit_cost",
  "selling_price",
  "cost_price",
  "wastage_value",
  "replacement_value",
  "stock_value",
]);

const METRIC_GUIDES: Array<{ term: string; short: string; retailMeaning: string }> = [
  {
    term: "n (Count)",
    short: "Total non-empty observations",
    retailMeaning: "Number of records included after date and branch filters.",
  },
  {
    term: "Mean",
    short: "Arithmetic average",
    retailMeaning: "Sum divided by count; sensitive to rare bulk orders or spikes.",
  },
  {
    term: "Median",
    short: "Middle (50th percentile) value",
    retailMeaning: "Best reflection of a typical bill, SKU, or write-off without outlier distortion.",
  },
  {
    term: "Mode",
    short: "Most frequent value",
    retailMeaning: "Commonest price point, pack size, or transaction total.",
  },
  {
    term: "Std Dev & CV %",
    short: "Spread around the mean (CV = Std Dev / |Mean| × 100)",
    retailMeaning: "CV < 20% = steady; 20–50% = moderate swings; > 50% = wide variation.",
  },
  {
    term: "IQR (Q3 − Q1)",
    short: "Middle-50% spread (75th − 25th percentile)",
    retailMeaning: "Shows the core operating range ignoring top/bottom 25% extremes.",
  },
  {
    term: "Skewness & Kurtosis",
    short: "Tail asymmetry & peak/outlier heaviness",
    retailMeaning: "Skew > 0.75 flags rare high spikes pulling the upper tail right.",
  },
  {
    term: "Frequency",
    short: "Category & bin counts / % shares",
    retailMeaning: "Shows which payment methods, reasons, or price ranges happen most often.",
  },
  {
    term: "Pearson / Spearman / Cov",
    short: "Linear (r), rank (ρ), and raw co-movement",
    retailMeaning: "Measures whether two metrics rise or fall together (not causation).",
  },
];

const TABLE_HEADER_TIPS: Record<string, string> = {
  n: "Number of valid records analyzed.",
  Mean: "Arithmetic average (can be pulled by rare large spikes).",
  Median: "Middle value (50% above, 50% below) — best measure of a typical entry.",
  Mode: "Most frequently occurring number.",
  Min: "Lowest recorded value in the filtered range.",
  Max: "Highest recorded value in the filtered range.",
  "Std Dev": "Typical distance from the mean.",
  IQR: "Interquartile Range (Q3 - Q1): spread of the middle 50% of records.",
  "CV %": "Coefficient of Variation (Std Dev / |Mean| × 100): <20% steady, 20-50% moderate, >50% wide swings.",
  Skew: "Tail asymmetry: >0.75 means occasional high spikes pull the upper tail.",
  Kurtosis: "Tail heaviness: high positive values indicate more extreme outliers.",
};

function isCurrencyVariable(variableName: string): boolean {
  return CURRENCY_VARIABLES.has(variableName);
}

function formatStatValue(variableName: string, val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) {
    return "—";
  }
  if (isCurrencyVariable(variableName)) {
    return formatINR(val, true);
  }
  return formatNumber(val);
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
      summary: `Low variability (${cvPct.toFixed(1)}% CV) — day-to-day figures stay tightly clustered.`,
    };
  }
  if (cvPct <= 50) {
    return {
      label: "Moderate swings",
      badgeClass: "bg-[#55A6F6]/15 text-[#55A6F6]",
      summary: `Moderate variability (${cvPct.toFixed(1)}% CV) — normal retail ups and downs across items/days.`,
    };
  }
  return {
    label: "Wide swings",
    badgeClass: "bg-[#F4AD4E]/15 text-[#F4AD4E]",
    summary: `High variability (${cvPct.toFixed(1)}% CV) — values vary widely from small entries to large peaks.`,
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
  const labelMap = new Map(corrData.variables.map((v) => [v.key, v.label]));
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
      const absCorr = Math.abs(method === "covariance" ? cell.pearson_r : val);
      best = {
        var_x: cell.var_x,
        var_y: cell.var_y,
        label_x: labelMap.get(cell.var_x) || cell.var_x,
        label_y: labelMap.get(cell.var_y) || cell.var_y,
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
  const span = stat.max - stat.min;
  const toX = (val: number) =>
    span <= 0 ? 180 : 24 + ((val - stat.min) / span) * 312;

  const xMin = toX(stat.min);
  const xQ1 = toX(stat.q1);
  const xMed = toX(stat.median);
  const xQ3 = toX(stat.q3);
  const xMax = toX(stat.max);

  return (
    <svg viewBox="0 0 360 92" className="h-24 w-full" role="img" aria-label={`Boxplot for ${stat.label}`}>
      <line x1={xMin} y1={42} x2={xQ1} y2={42} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xQ3} y1={42} x2={xMax} y2={42} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xMin} y1={30} x2={xMin} y2={54} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <line x1={xMax} y1={30} x2={xMax} y2={54} stroke="currentColor" strokeWidth={2} className="text-ink-secondary" />
      <rect
        x={Math.min(xQ1, xQ3)}
        y={22}
        width={Math.max(4, Math.abs(xQ3 - xQ1))}
        height={40}
        rx={6}
        fill={brandColor}
        fillOpacity={0.22}
        stroke={brandColor}
        strokeWidth={2}
      />
      <line x1={xMed} y1={22} x2={xMed} y2={62} stroke="#27B78A" strokeWidth={2.5} />
      <text x={24} y={82} fontSize="10" fill="currentColor" className="text-ink-secondary">
        Min: {formatStatValue(stat.variable, stat.min)}
      </text>
      <text x={180} y={82} fontSize="10" textAnchor="middle" fill="#27B78A" fontWeight="600">
        Med: {formatStatValue(stat.variable, stat.median)}
      </text>
      <text x={336} y={82} fontSize="10" textAnchor="end" fill="currentColor" className="text-ink-secondary">
        Max: {formatStatValue(stat.variable, stat.max)}
      </text>
    </svg>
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
              ? "What customers and stores record most often in this dataset"
              : "Top observed counts and share percentages across categorical fields"}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {groups.map((grp) => (
          <div
            key={grp.field}
            className="rounded-xl border border-borderc bg-elevated/35 p-4"
          >
            <div className="mb-3 flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-ink-primary">{grp.label}</span>
              <span className="text-[11px] text-ink-secondary tabular-nums">
                n = {formatNumber(grp.total_count)}
              </span>
            </div>
            <div className="space-y-2.5">
              {grp.items.slice(0, 5).map((item) => (
                <div key={item.value} className="space-y-1 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium text-ink-primary">
                      {item.value}
                    </span>
                    <span className="shrink-0 text-[11px] text-ink-secondary tabular-nums">
                      {formatNumber(item.count)} ({item.share_pct.toFixed(1)}%)
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-borderc">
                    <div
                      style={{ width: `${Math.min(100, Math.max(2, item.share_pct))}%` }}
                      className="h-full rounded-full bg-brand"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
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

  const topPair = useMemo(
    () => getTopPairFallback(corrData, corrMethod),
    [corrData, corrMethod]
  );

  const ownerInsights = useMemo(() => {
    if (!activeVarStats) return null;
    const consistency = getConsistencyClassification(activeVarStats.cv_pct);
    const hasHighSpikes =
      activeVarStats.skewness > 0.75 ||
      (activeVarStats.q3 > 0 && activeVarStats.max > activeVarStats.q3 * 2.5) ||
      activeVarStats.outliers_count > 0;

    const varTitle = activeVarStats.label.replace(/\s*\([^)]*\)\s*/g, "").trim();
    const medianStr = formatStatValue(activeVarStats.variable, activeVarStats.median);
    const meanStr = formatStatValue(activeVarStats.variable, activeVarStats.mean);
    const q1Str = formatStatValue(activeVarStats.variable, activeVarStats.q1);
    const q3Str = formatStatValue(activeVarStats.variable, activeVarStats.q3);
    const iqrStr = formatStatValue(activeVarStats.variable, activeVarStats.iqr);
    const maxStr = formatStatValue(activeVarStats.variable, activeVarStats.max);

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
      const scopeNoun =
        corrScope === "branch_metrics" ? "Across branches" : `Within ${corrScope.replace("_", " ")}`;
      const moveVerb =
        topPair.direction === "negative"
          ? `higher ${cleanX} tends to move with lower ${cleanY}`
          : `higher ${cleanX} tends to move together with higher ${cleanY}`;
      const strengthText =
        topPair.strength === "strong"
          ? "Strong link"
          : topPair.strength === "moderate"
            ? "Moderate link"
            : "Mild link";
      const metricTag =
        corrMethod === "covariance"
          ? `cov = ${topPair.value.toFixed(1)}`
          : `${corrMethod === "spearman" ? "ρ" : "r"} = ${topPair.value.toFixed(2)}`;

      relationshipCard = {
        headline: `${cleanX} ↔ ${cleanY}`,
        badge: `${strengthText} (${metricTag})`,
        badgeClass:
          topPair.direction === "negative"
            ? "bg-rose-500/15 text-rose-500"
            : "bg-[#27B78A]/15 text-[#27B78A]",
        detail: `${scopeNoun}, ${moveVerb}. Association only — this shows co-movement, not guaranteed cause and effect.`,
      };
    }

    return {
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
  const isEmptyDataset = !loading && (!descData || descData.row_count === 0 || descData.variables.length === 0);

  return (
    <div className="space-y-6">
      {/* Control Bar: Mode Toggle + Dataset + Correlation Scope + Recompute */}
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
              {/* Metric Focus Bar */}
              <div className="insightx-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3.5">
                <div>
                  <h2 className="text-sm font-bold text-ink-primary">
                    Plain-language retail summary · {DATASETS.find((d) => d.value === dataset)?.label}
                  </h2>
                  <p className="text-xs text-ink-secondary tabular-nums">
                    Based on {formatNumber(descData?.row_count || 0)} database records · Select a metric to inspect
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Metric to summarize"
                    value={activeVarStats.variable}
                    onChange={(e) => setSelectedVar(e.target.value)}
                    className="rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary focus:border-brand focus:outline-none"
                  >
                    {descData?.variables.map((v) => (
                      <option key={v.variable} value={v.variable} className="bg-card">
                        {v.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* 4 Plain-Language Retail Summary Cards */}
              <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {/* 1. Typical Value */}
                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      1. Typical Value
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

                {/* 2. Consistency */}
                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      2. Consistency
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
                      (spread {ownerInsights.iqrStr})
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {ownerInsights.consistency.summary} Half of all records sit between{" "}
                    <span className="font-semibold text-ink-primary">{ownerInsights.q1Str}</span> and{" "}
                    <span className="font-semibold text-ink-primary">{ownerInsights.q3Str}</span>.
                  </p>
                </div>

                {/* 3. Unusual Spikes */}
                <div className="insightx-card rounded-2xl p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                      3. Unusual Spikes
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
                        {formatNumber(activeVarStats.outliers_count)} outlier{activeVarStats.outliers_count === 1 ? "" : "s"}
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {ownerInsights.hasHighSpikes
                      ? `A few unusually high entries—up to ${ownerInsights.maxStr}—pull the upper tail out compared to the typical ${ownerInsights.medianStr} (skew ${activeVarStats.skewness.toFixed(2)}).`
                      : `Values are fairly balanced without extreme upper spikes compared to the typical ${ownerInsights.medianStr}.`}
                  </p>
                </div>

                {/* 4. What Moves Together */}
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

              {/* Simple Distribution Chart in Owner Mode */}
              <section className="insightx-card rounded-2xl p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-ink-primary">
                      How {ownerInsights.varTitle} values are distributed
                    </h2>
                    <p className="text-xs text-ink-secondary">
                      Taller bars show the ranges that happen most frequently across your store data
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
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeVarStats.histogram}>
                      <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                      <XAxis dataKey="bin_label" tick={{ fill: colors.axis, fontSize: 10 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.tooltipBg,
                          borderColor: colors.tooltipBorder,
                          borderRadius: "12px",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="count" name="Entries" fill={colors.brand} radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>

              {/* Frequency Breakdown in Owner Mode */}
              <FrequencyBreakdownSection groups={frequencyGroups} ownerFriendly />
            </>
          )}

          {/* ANALYST MODE */}
          {viewMode === "analyst" && (
            <>
              {/* Compact Executive Takeaways Banner in Analyst Mode */}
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
                        Consistency
                      </div>
                      <div className="mt-1 font-bold text-ink-primary tabular-nums">
                        {ownerInsights.consistency.label} · IQR {ownerInsights.iqrStr}
                      </div>
                    </div>
                    <div className="rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Upper Tail & Spikes
                      </div>
                      <div className="mt-1 font-bold text-ink-primary tabular-nums">
                        Max {ownerInsights.maxStr} · Skew {activeVarStats.skewness}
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

              {/* Collapsible Metric Reference Guide */}
              {showGuide && (
                <section className="insightx-card rounded-2xl p-5">
                  <div className="mb-3 flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold text-ink-primary">
                        Statistical Metric & Interpretation Guide
                      </h2>
                      <p className="text-xs text-ink-secondary">
                        What each precision metric measures and how to interpret it in retail operations
                      </p>
                    </div>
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

              {/* Descriptive Statistics 12-Column Precision Table */}
              <section className="insightx-card rounded-2xl overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderc px-5 py-3.5">
                  <div>
                    <h2 className="text-base font-bold text-ink-primary">
                      Descriptive statistics · {dataset}
                    </h2>
                    <p className="text-xs text-ink-secondary tabular-nums">
                      {formatNumber(descData?.row_count || 0)} database observations analyzed via NumPy & SciPy · Hover column headers for meaning
                    </p>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                      <tr>
                        <th className="px-3 py-2.5">Variable</th>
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
                      {descData?.variables.map((v) => (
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
                          <td className="px-3 py-2.5 text-right">{formatNumber(v.count)}</td>
                          <td className="px-3 py-2.5 text-right font-semibold text-brand">
                            {formatStatValue(v.variable, v.mean)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {formatStatValue(v.variable, v.median)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {v.mode !== null && v.mode !== undefined
                              ? formatStatValue(v.variable, v.mode)
                              : "—"}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {formatStatValue(v.variable, v.min)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {formatStatValue(v.variable, v.max)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {formatStatValue(v.variable, v.std_dev)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {formatStatValue(v.variable, v.iqr)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            {v.cv_pct !== null && v.cv_pct !== undefined && Number.isFinite(v.cv_pct)
                              ? `${v.cv_pct}%`
                              : "—"}
                          </td>
                          <td className="px-3 py-2.5 text-right">{v.skewness}</td>
                          <td className="px-3 py-2.5 text-right">{v.kurtosis}</td>
                        </tr>
                      ))}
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
                          Frequency histogram · {activeVarStats.label}
                        </h2>
                        <p className="text-xs text-ink-secondary tabular-nums">
                          Range {formatStatValue(activeVarStats.variable, activeVarStats.range)} · Variance{" "}
                          {formatNumber(activeVarStats.variance)} ·{" "}
                          {formatNumber(activeVarStats.outliers_count)} IQR outliers flagged
                        </p>
                      </div>
                      <select
                        aria-label="Histogram variable"
                        value={activeVarStats.variable}
                        onChange={(e) => setSelectedVar(e.target.value)}
                        className="rounded-lg border border-borderc bg-elevated px-2.5 py-1 text-xs font-semibold text-ink-primary"
                      >
                        {descData?.variables.map((v) => (
                          <option key={v.variable} value={v.variable} className="bg-card">
                            {v.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={activeVarStats.histogram}>
                          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                          <XAxis dataKey="bin_label" tick={{ fill: colors.axis, fontSize: 10 }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: colors.tooltipBg,
                              borderColor: colors.tooltipBorder,
                              borderRadius: "12px",
                              fontSize: "12px",
                            }}
                          />
                          <Bar dataKey="count" name="Observations" fill={colors.brand} radius={[5, 5, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="insightx-card flex flex-col justify-between rounded-2xl p-5 lg:col-span-5">
                    <div>
                      <h2 className="text-base font-bold text-ink-primary">
                        Quartile & boxplot profile
                      </h2>
                      <p className="mt-0.5 text-xs text-ink-secondary">
                        Five-number summary & percentile spread for {activeVarStats.label}
                      </p>
                      <div className="mt-4 rounded-xl border border-borderc bg-elevated/40 p-3">
                        <BoxplotSvg stat={activeVarStats} brandColor={colors.brand} />
                      </div>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2.5 text-xs tabular-nums">
                      {[
                        ["P10", formatStatValue(activeVarStats.variable, activeVarStats.p10)],
                        ["Q1 (25%)", formatStatValue(activeVarStats.variable, activeVarStats.q1)],
                        ["Median", formatStatValue(activeVarStats.variable, activeVarStats.median)],
                        ["Q3 (75%)", formatStatValue(activeVarStats.variable, activeVarStats.q3)],
                        ["P90", formatStatValue(activeVarStats.variable, activeVarStats.p90)],
                        ["IQR", formatStatValue(activeVarStats.variable, activeVarStats.iqr)],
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
                          Click any matrix cell or notable pair to plot its scatter relationship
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
                            className="rounded-full border border-borderc bg-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-primary hover:border-brand hover:text-brand tabular-nums"
                          >
                            {np.var_x} ↔ {np.var_y}:{" "}
                            {corrMethod === "covariance"
                              ? np.value.toFixed(1)
                              : np.value.toFixed(2)}
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse text-[11px] tabular-nums">
                        <thead>
                          <tr>
                            <th className="p-2 text-left text-ink-secondary">Variable</th>
                            {corrData.variables.map((v) => (
                              <th key={v.key} className="p-2 text-center font-semibold text-ink-secondary">
                                {v.key}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {corrData.variables.map((vx) => (
                            <tr key={vx.key}>
                              <td className="p-2 font-semibold text-ink-primary">{vx.key}</td>
                              {corrData.variables.map((vy) => {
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
                                        ? `${vx.label} vs ${vy.label}: p = ${pVal} (n = ${cell?.sample_size ?? 0})`
                                        : `${vx.label} vs ${vy.label} (n = ${cell?.sample_size ?? 0})`
                                    }
                                    style={{ backgroundColor: bg }}
                                    className="cursor-pointer border border-borderc/60 p-2 text-center font-semibold text-ink-primary"
                                  >
                                    {corrMethod === "covariance" ? val.toFixed(1) : val.toFixed(2)}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className="insightx-card rounded-2xl p-5 lg:col-span-5">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <h2 className="text-base font-bold text-ink-primary">Scatter plot</h2>
                      <div className="flex items-center gap-1.5 text-xs">
                        <select
                          aria-label="Scatter X variable"
                          value={corrData.scatter_x}
                          onChange={(e) => setScatterX(e.target.value)}
                          className="rounded-lg border border-borderc bg-elevated px-2 py-1 font-medium text-ink-primary"
                        >
                          {corrData.variables.map((v) => (
                            <option key={v.key} value={v.key} className="bg-card">
                              X: {v.key}
                            </option>
                          ))}
                        </select>
                        <select
                          aria-label="Scatter Y variable"
                          value={corrData.scatter_y}
                          onChange={(e) => setScatterY(e.target.value)}
                          className="rounded-lg border border-borderc bg-elevated px-2 py-1 font-medium text-ink-primary"
                        >
                          {corrData.variables.map((v) => (
                            <option key={v.key} value={v.key} className="bg-card">
                              Y: {v.key}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart margin={{ top: 10, right: 12, bottom: 10, left: 4 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
                          <XAxis type="number" dataKey="x" name={corrData.scatter_x} tick={{ fill: colors.axis, fontSize: 10 }} />
                          <YAxis type="number" dataKey="y" name={corrData.scatter_y} tick={{ fill: colors.axis, fontSize: 10 }} />
                          <ZAxis range={[40, 40]} />
                          <Tooltip
                            cursor={{ strokeDasharray: "3 3" }}
                            contentStyle={{
                              backgroundColor: colors.tooltipBg,
                              borderColor: colors.tooltipBorder,
                              borderRadius: "12px",
                              fontSize: "12px",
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
