import React, { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FlaskConical,
  HelpCircle,
  Info,
  Loader2,
  Play,
  SlidersHorizontal,
  Sparkles,
  Store,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Label,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchRevenueTrend } from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { fetchHypothesisPresets, runHypothesisTest } from "../api/intelligenceApi";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { useTheme } from "../hooks/useTheme";
import {
  HypothesisGroupSummary,
  HypothesisPresetItem,
  HypothesisTestResponse,
} from "../types/intelligence";
import { formatNumber } from "../utils/format";
import {
  formatAxisTick,
  formatMetricValue,
  resolveMetricUnit,
} from "../utils/metricUnits";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

interface TestOptionMeta {
  value: string;
  label: string;
  ownerLabel: string;
  whenToUse: string;
}

const TEST_OPTIONS: TestOptionMeta[] = [
  {
    value: "auto",
    label: "Auto-select from question",
    ownerLabel: "Auto-pick the best check for my question",
    whenToUse:
      "Automatically matches your store question to the right statistical check (comparing cities/categories, comparing two formats, before/after stock, category mix, or metric links).",
  },
  {
    value: "anova",
    label: "One-way ANOVA (multiple groups)",
    ownerLabel: "Compare 3+ branches, cities, or categories",
    whenToUse:
      "Use when comparing average sales or revenue across 3 or more groups at once (e.g., Mumbai vs. Pune vs. Delhi vs. Bengaluru, or across product categories).",
  },
  {
    value: "independent_t",
    label: "Independent t-test (two groups)",
    ownerLabel: "Compare 2 separate store groups",
    whenToUse:
      "Use when comparing two separate groups head-to-head (e.g., Hypermarket vs. Supermarket ticket size, or Perishable vs. Non-Perishable wastage value).",
  },
  {
    value: "paired_t",
    label: "Paired t-test (matched snapshots)",
    ownerLabel: "Compare before & after on the same items",
    whenToUse:
      "Use when comparing two measurements taken on the exact same inventory items (e.g., Opening Stock vs. Closing Stock units).",
  },
  {
    value: "chi_square",
    label: "Chi-square test of independence",
    ownerLabel: "Check if category mixes differ",
    whenToUse:
      "Use when testing whether two category columns move independently or depend on each other (e.g., City vs. Payment Method, or Product Category vs. Wastage Reason).",
  },
  {
    value: "pearson",
    label: "Pearson linear correlation test",
    ownerLabel: "Check straight-line link between 2 numbers",
    whenToUse:
      "Use when checking if two continuous store metrics rise or fall together in a straight line (e.g., Discount Amount vs. Net Bill Amount).",
  },
  {
    value: "spearman",
    label: "Spearman rank correlation test",
    ownerLabel: "Check overall trend link (handles outliers)",
    whenToUse:
      "Use when checking if two store metrics generally move up or down together, even if extreme high-spend bills or outlier branches skew the data.",
  },
];

const ALPHA_OPTIONS = [
  {
    value: 0.01,
    ownerLabel: "99% confidence (Very strict — α = 0.01)",
    analystLabel: "α = 0.01 (99% confidence)",
    plainMeaning: "Only flags a difference when evidence is 99% certain (1% false-alarm limit).",
  },
  {
    value: 0.05,
    ownerLabel: "95% confidence (Standard retail rule — α = 0.05)",
    analystLabel: "α = 0.05 (95% confidence)",
    plainMeaning: "Standard retail threshold: requires 95% confidence before calling a pattern real.",
  },
  {
    value: 0.1,
    ownerLabel: "90% confidence (Early signal — α = 0.10)",
    analystLabel: "α = 0.10 (90% confidence)",
    plainMeaning: "More sensitive setting for spotting early store trends (90% confidence).",
  },
];

const PRESET_PLAIN_TAGS: Record<string, string> = {
  city_revenue: "City ticket comparison",
  store_format: "Hypermarket vs. Supermarket",
  perishable_wastage: "Perishable wastage check",
  payment_city: "Payment mix by city",
  discount_revenue: "Discounts vs. bill value",
  wastage_complaints: "Wastage vs. complaints",
  stock_shift: "Opening vs. closing stock",
};

function formatPValue(p: number): string {
  if (!Number.isFinite(p)) return "—";
  if (p < 0.0001) return `< 0.0001 (${p.toExponential(2)})`;
  if (p < 0.001) return `< 0.001 (${p.toFixed(4)})`;
  return p.toFixed(4);
}

function getPlainVerdict(res: HypothesisTestResponse): {
  badge: string;
  headline: string;
  subtext: string;
  isPositive: boolean;
} {
  const rejected = res.decision === "reject_h0";
  if (res.test_type === "pearson" || res.test_type === "spearman") {
    const dir = res.test_statistic >= 0 ? "move up together" : "move in opposite directions";
    return rejected
      ? {
          badge: "Strong link detected",
          headline: `These two store metrics reliably ${dir}`,
          subtext:
            "The link observed in your records is unlikely to be random noise, though store testing is still recommended before changing policy.",
          isPositive: true,
        }
      : {
          badge: "No clear link found yet",
          headline: "No consistent connection detected in this date range",
          subtext:
            "Any slight upward or downward tilt in the chart could simply come from normal day-to-day store variation.",
          isPositive: false,
        };
  }

  if (res.test_type === "chi_square") {
    return rejected
      ? {
          badge: "Category mix clearly differs",
          headline: "Customer or store choices vary meaningfully across groups",
          subtext:
            "The proportions across categories are noticeably uneven—worth tailoring local merchandising or payment readiness.",
          isPositive: true,
        }
      : {
          badge: "No clear mix difference found yet",
          headline: "Category shares look fairly consistent across groups",
          subtext:
            "Observed splits across categories stay close to what you would expect from normal store traffic.",
          isPositive: false,
        };
  }

  if (res.test_type === "paired_t") {
    return rejected
      ? {
          badge: "Clear stock shift detected",
          headline: "Closing stock shifted meaningfully from opening stock",
          subtext:
            "Items consistently gained or depleted across snapshots, signaling an opportunity to tune replenishment cycles.",
          isPositive: true,
        }
      : {
          badge: "No clear shift found yet",
          headline: "Opening and closing stock stay balanced on average",
          subtext:
            "No consistent net buildup or depletion shows up across matched inventory cycles in this window.",
          isPositive: false,
        };
  }

  return rejected
    ? {
        badge: "Clear difference found",
        headline: "Real performance gap across store groups",
        subtext:
          "The gap between top and lagging groups is large enough that it is unlikely to be caused by random daily ups and downs.",
        isPositive: true,
      }
    : {
        badge: "No clear difference found yet",
        headline: "Groups perform similarly in this date range",
        subtext:
          "Small gaps between group averages fall within normal store-to-store fluctuation—this does not prove groups are identical, just that no clear gap stands out yet.",
        isPositive: false,
      };
}

function getConfidencePercent(alpha: number): number {
  return Math.round((1 - alpha) * 100);
}

function getUnitDisplayLabel(unit: string): string {
  if (!unit) return "value";
  if (unit === "₹") return "INR (₹)";
  if (unit === "records") return "records (count)";
  if (unit === "units") return "stock units";
  return unit;
}

export const HypothesisPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { resolvedTheme } = useTheme();

  const [viewMode, setViewMode] = useState<"owner" | "analyst">("owner");
  const [showStatisticalDetails, setShowStatisticalDetails] =
    useState<boolean>(false);

  const [presets, setPresets] = useState<HypothesisPresetItem[]>([]);
  const [question, setQuestion] = useState<string>(
    "Does average sales transaction net revenue differ significantly across cities (Mumbai, Pune, Delhi, Bengaluru)?"
  );
  const [testType, setTestType] = useState<string>("auto");
  const [alpha, setAlpha] = useState<number>(0.05);

  const [anchorEnd, setAnchorEnd] = useState<string | null>(null);
  const [result, setResult] = useState<HypothesisTestResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [trendRes, presetRes] = await Promise.all([
          fetchRevenueTrend({}, "day"),
          fetchHypothesisPresets(),
        ]);
        if (!active) return;
        setAnchorEnd(resolveAnchorEndDate(trendRes.series));
        setPresets(presetRes);
      } catch {
        // Non-blocking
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

  const selectedTestMeta = useMemo(
    () => TEST_OPTIONS.find((opt) => opt.value === testType) ?? TEST_OPTIONS[0],
    [testType]
  );

  const selectedAlphaMeta = useMemo(
    () => ALPHA_OPTIONS.find((opt) => opt.value === alpha) ?? ALPHA_OPTIONS[1],
    [alpha]
  );

  const handleRunTest = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    setShowStatisticalDetails(false);
    try {
      const res = await runHypothesisTest({
        research_question: question.trim(),
        test_type: testType,
        alpha,
        filters: {
          start_date: dateWindow.start_date,
          end_date: dateWindow.end_date,
        },
      });
      setResult(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const colors = useMemo(
    () => ({
      brand: resolvedTheme === "dark" ? "#9185FF" : "#7565F6",
      emerald: "#27B78A",
      sky: "#55A6F6",
      amber: "#F4AD4E",
      grid: resolvedTheme === "dark" ? "#222E46" : "#E8ECF4",
      axis: resolvedTheme === "dark" ? "#9AA8BD" : "#8490A5",
      tooltipBg: resolvedTheme === "dark" ? "#1B263B" : "#FFFFFF",
      tooltipBorder: resolvedTheme === "dark" ? "#263249" : "#E4E8F2",
    }),
    [resolvedTheme]
  );

  const groupedBarKeys = useMemo(() => {
    if (
      !result ||
      result.chart_type !== "grouped_bar" ||
      result.chart_data.length === 0
    ) {
      return [];
    }
    return Object.keys(result.chart_data[0]).filter((k) => k !== "group");
  }, [result]);

  const resolvedUnits = useMemo(() => {
    if (!result) {
      return { primary: "", x: "", y: "", xLabel: "", yLabel: "" };
    }
    const primary = resolveMetricUnit(
      result.y_label || result.research_question,
      result.metric_unit || undefined
    );
    const y = resolveMetricUnit(
      result.y_label || result.research_question,
      result.y_unit || result.metric_unit || undefined
    );
    const x =
      result.chart_type === "scatter"
        ? resolveMetricUnit(
            result.x_label || "x",
            result.x_unit || undefined
          )
        : result.x_unit || "";

    return {
      primary,
      x,
      y,
      xLabel:
        result.x_label ||
        (result.chart_type === "scatter" ? "X Metric" : "Group"),
      yLabel:
        result.y_label ||
        (result.chart_type === "grouped_bar"
          ? `Count (${y || "records"})`
          : result.chart_type === "scatter"
            ? "Y Metric"
            : `Group Average (${y || "value"})`),
    };
  }, [result]);

  const getGroupUnit = (group: HypothesisGroupSummary): string => {
    const explicit =
      typeof group.extra?.unit === "string" ? group.extra.unit : undefined;
    if (explicit) {
      return resolveMetricUnit(group.group, explicit);
    }
    return resolvedUnits.primary;
  };

  const verdict = useMemo(
    () => (result ? getPlainVerdict(result) : null),
    [result]
  );

  const sampleHealth = useMemo(() => {
    if (!result) return null;
    const minGroupN =
      result.group_summaries.length > 0
        ? Math.min(...result.group_summaries.map((g) => g.n))
        : result.sample_size;
    const isSmall = result.sample_size < 30 || minGroupN < 15;
    return {
      isSmall,
      minGroupN,
      confidencePct: getConfidencePercent(result.alpha),
    };
  }, [result]);

  const spreadSummary = useMemo(() => {
    if (!result || result.chart_type !== "bar") return null;
    const numericGroups = result.group_summaries.filter(
      (g) => typeof g.mean === "number"
    );
    if (numericGroups.length < 2) return null;
    const sorted = [...numericGroups].sort(
      (a, b) => Number(b.mean ?? 0) - Number(a.mean ?? 0)
    );
    const highest = sorted[0];
    const lowest = sorted[sorted.length - 1];
    const unit = resolvedUnits.primary;
    const diff = Number(highest.mean ?? 0) - Number(lowest.mean ?? 0);
    return {
      highest,
      lowest,
      diffFormatted: formatMetricValue(diff, highest.group, unit),
      highestFormatted: formatMetricValue(highest.mean, highest.group, unit),
      lowestFormatted: formatMetricValue(lowest.mean, lowest.group, unit),
    };
  }, [result, resolvedUnits.primary]);

  const chartCaption = useMemo(() => {
    if (!result) return "";
    if (result.chart_type === "scatter") {
      return `Each dot represents paired store records sampled in ${dateWindow.label}: ${resolvedUnits.xLabel} (measured in ${getUnitDisplayLabel(resolvedUnits.x)}) vs. ${resolvedUnits.yLabel} (measured in ${getUnitDisplayLabel(resolvedUnits.y)}).`;
    }
    if (result.chart_type === "grouped_bar") {
      return `Bars compare total transaction or event counts (${resolvedUnits.y || "records"}) across each ${resolvedUnits.xLabel.toLowerCase()} segment during ${dateWindow.label}.`;
    }
    return `Bars show each group's average value measured in ${getUnitDisplayLabel(resolvedUnits.y)} across records in ${dateWindow.label}. Hover any bar to inspect exact value and sample count.`;
  }, [result, dateWindow.label, resolvedUnits]);

  const renderConfidenceIntervalText = (res: HypothesisTestResponse): string => {
    if (!res.confidence_interval || res.confidence_interval.length < 2) {
      return "Not computed for this test";
    }
    const low = formatMetricValue(
      res.confidence_interval[0],
      res.y_label || res.research_question,
      resolvedUnits.primary
    );
    const high = formatMetricValue(
      res.confidence_interval[1],
      res.y_label || res.research_question,
      resolvedUnits.primary
    );
    return `[${low}, ${high}]`;
  };

  return (
    <div className="space-y-6">
      {/* Top Question Builder & Mode Card */}
      <section className="insightx-card rounded-2xl p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <FlaskConical className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-ink-primary">
                  Store Comparison & Hypothesis Testing
                </h2>
                <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                  {dateWindow.label}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-ink-muted">
                {viewMode === "owner"
                  ? "Ask a plain-English store question to check whether differences or trends in your MySQL data are real or just normal daily ups and downs."
                  : "Live SciPy significance workbench over filtered MySQL data — full test statistics, p-values, degrees of freedom, and confidence intervals."}
              </p>
            </div>
          </div>

          {/* Segmented View Toggle */}
          <div
            role="group"
            aria-label="Hypothesis view mode"
            className="inline-flex shrink-0 rounded-xl border border-line bg-surface-muted p-1"
          >
            <button
              type="button"
              onClick={() => setViewMode("owner")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === "owner"
                  ? "bg-surface text-brand shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <Store className="h-3.5 w-3.5" />
              Manager / Owner View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("analyst")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === "analyst"
                  ? "bg-surface text-brand shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Analyst View
            </button>
          </div>
        </div>

        <form onSubmit={handleRunTest} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="research-question"
              className="mb-1.5 block text-xs font-semibold text-ink-secondary"
            >
              {viewMode === "owner"
                ? "What store question do you want to verify?"
                : "Business research question"}
            </label>
            <textarea
              id="research-question"
              rows={2}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g., Does average transaction net revenue differ significantly across cities (Mumbai, Pune, Delhi, Bengaluru)?"
              className="w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm text-ink-primary placeholder:text-ink-muted focus:border-brand focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
            <div className="md:col-span-5">
              <label
                htmlFor="test-type-select"
                className="mb-1.5 block text-xs font-semibold text-ink-secondary"
              >
                {viewMode === "owner"
                  ? "How should we compare?"
                  : "Statistical test"}
              </label>
              <select
                id="test-type-select"
                value={testType}
                onChange={(e) => setTestType(e.target.value)}
                className="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs text-ink-primary focus:border-brand focus:outline-none"
              >
                {TEST_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {viewMode === "owner" ? opt.ownerLabel : opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-4">
              <label
                htmlFor="alpha-select"
                className="mb-1.5 block text-xs font-semibold text-ink-secondary"
              >
                {viewMode === "owner"
                  ? "Confidence bar needed"
                  : "Significance level (α)"}
              </label>
              <select
                id="alpha-select"
                value={alpha}
                onChange={(e) => setAlpha(Number(e.target.value))}
                className="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs text-ink-primary focus:border-brand focus:outline-none"
              >
                {ALPHA_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {viewMode === "owner" ? opt.ownerLabel : opt.analystLabel}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-end md:col-span-3">
              <button
                type="submit"
                disabled={loading || !question.trim()}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:opacity-95 disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Running check...
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" />
                    Run hypothesis test
                  </>
                )}
              </button>
            </div>
          </div>

          {/* One-line plain-language hint for chosen test & confidence */}
          <div className="flex flex-col gap-1.5 rounded-xl border border-line bg-surface-muted/70 px-3.5 py-2.5 text-[11px] text-ink-secondary sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
              <span>
                <strong className="text-ink-primary">
                  {viewMode === "owner"
                    ? selectedTestMeta.ownerLabel
                    : selectedTestMeta.label}
                  :
                </strong>{" "}
                {selectedTestMeta.whenToUse}
              </span>
            </div>
            <span className="shrink-0 text-ink-muted sm:pl-3">
              {selectedAlphaMeta.plainMeaning}
            </span>
          </div>

          {/* Everyday Store Presets */}
          {presets.length > 0 && (
            <div className="border-t border-line pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                <Sparkles className="h-3.5 w-3.5 text-brand" />
                One-click store checks
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {presets.map((p) => {
                  const isActive = question.trim() === p.research_question.trim();
                  const shortTag =
                    PRESET_PLAIN_TAGS[p.id] ?? p.recommended_test.toUpperCase();
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        setQuestion(p.research_question);
                        setTestType(p.recommended_test);
                      }}
                      title={p.description}
                      className={`group flex flex-col items-start rounded-xl border px-3 py-2 text-left transition ${
                        isActive
                          ? "border-brand bg-brand-soft/60 text-ink-primary"
                          : "border-line bg-surface-muted/60 text-ink-secondary hover:border-brand hover:text-ink-primary"
                      }`}
                    >
                      <div className="flex w-full items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold text-brand">
                          {shortTag}
                        </span>
                        <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] font-medium text-ink-muted">
                          {p.recommended_test}
                        </span>
                      </div>
                      <span className="mt-1 line-clamp-2 text-[11px] leading-snug text-ink-secondary group-hover:text-ink-primary">
                        {p.description}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </form>
      </section>

      {error && (
        <div className="flex items-center gap-2 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs font-medium text-rose-500">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {!result && !loading && !error && (
        <div className="insightx-card rounded-2xl p-8 text-center">
          <p className="text-sm font-semibold text-ink-primary">
            Pick a quick store check above or type your own question
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            InsightX queries your live MySQL store records for{" "}
            <span className="font-semibold text-ink-secondary">
              {dateWindow.label}
            </span>{" "}
            and translates the statistical check into clear store actions.
          </p>
        </div>
      )}

      {/* Results View */}
      {result && verdict && sampleHealth && (
        <div className="space-y-6">
          {/* MANAGER / OWNER VIEW */}
          {viewMode === "owner" ? (
            <>
              {/* Plain-English Verdict & Store Action Row */}
              <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                {/* Verdict Card */}
                <div className="insightx-card rounded-2xl p-6 lg:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                        verdict.isPositive
                          ? "bg-emerald-500/15 text-emerald-500"
                          : "bg-amber-500/15 text-amber-500"
                      }`}
                    >
                      {verdict.isPositive ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <HelpCircle className="h-3.5 w-3.5" />
                      )}
                      {verdict.badge}
                    </span>

                    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                      {resolvedUnits.primary && (
                        <span className="rounded-full bg-surface-muted px-2.5 py-0.5 font-medium text-ink-secondary">
                          Unit: {getUnitDisplayLabel(resolvedUnits.primary)}
                        </span>
                      )}
                      {result.chart_type === "scatter" && resolvedUnits.x && (
                        <span className="rounded-full bg-surface-muted px-2.5 py-0.5 font-medium text-ink-secondary">
                          X: {getUnitDisplayLabel(resolvedUnits.x)} • Y:{" "}
                          {getUnitDisplayLabel(resolvedUnits.y)}
                        </span>
                      )}
                    </div>
                  </div>

                  <h3 className="mt-3 text-lg font-bold text-ink-primary">
                    {verdict.headline}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {verdict.subtext}
                  </p>

                  {spreadSummary && (
                    <div className="mt-4 grid grid-cols-1 gap-3 rounded-xl border border-line bg-surface-muted/60 p-3.5 sm:grid-cols-3">
                      <div>
                        <div className="text-[11px] font-medium text-ink-muted">
                          Highest Group Average
                        </div>
                        <div className="mt-0.5 text-sm font-bold text-ink-primary">
                          {spreadSummary.highest.group}
                        </div>
                        <div className="text-xs font-semibold text-emerald-500">
                          {spreadSummary.highestFormatted}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] font-medium text-ink-muted">
                          Lowest Group Average
                        </div>
                        <div className="mt-0.5 text-sm font-bold text-ink-primary">
                          {spreadSummary.lowest.group}
                        </div>
                        <div className="text-xs font-semibold text-ink-secondary">
                          {spreadSummary.lowestFormatted}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] font-medium text-ink-muted">
                          Spread (Top vs. Bottom)
                        </div>
                        <div className="mt-0.5 text-sm font-bold text-brand">
                          {spreadSummary.diffFormatted}
                        </div>
                        <div className="text-[11px] text-ink-muted">
                          across {result.group_summaries.length} groups
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* What This Means for Your Stores / Branches */}
                <div className="insightx-card flex flex-col justify-between rounded-2xl p-6 lg:col-span-5">
                  <div>
                    <div className="flex items-center gap-2">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-soft text-brand">
                        <Store className="h-4 w-4" />
                      </div>
                      <h3 className="text-sm font-bold text-ink-primary">
                        What This Means for Your Stores / Branches
                      </h3>
                    </div>
                    <p className="mt-3 text-xs leading-relaxed text-ink-secondary">
                      {result.business_implications}
                    </p>
                  </div>

                  {/* Confidence & Sample Check in Plain Words */}
                  <div
                    className={`mt-4 rounded-xl border p-3 text-xs ${
                      sampleHealth.isSmall
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-300"
                        : "border-line bg-surface-muted/70 text-ink-secondary"
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      {sampleHealth.isSmall ? (
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                      ) : (
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                      )}
                      <div>
                        <div className="font-semibold text-ink-primary">
                          Confidence & Sample Check:{" "}
                          {sampleHealth.confidencePct}% confidence across{" "}
                          {formatNumber(result.sample_size)} records
                        </div>
                        <p className="mt-0.5 text-[11px] leading-relaxed text-ink-secondary">
                          {sampleHealth.isSmall
                            ? `Heads up: at least one group only has ${formatNumber(sampleHealth.minGroupN)} records in ${dateWindow.label}. Treat early differences cautiously until more data comes in.`
                            : `Checked at ${sampleHealth.confidencePct}% confidence (standard ${100 - sampleHealth.confidencePct}% false-alarm guard) with enough store records (${formatNumber(result.sample_size)} total) for a dependable comparison.`}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </section>

              {/* Group / Metric Breakdown Cards with Explicit Units */}
              {result.group_summaries.length > 0 && (
                <section className="insightx-card rounded-2xl p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-ink-primary">
                        Group & Metric Snapshots
                      </h3>
                      <p className="text-xs text-ink-muted">
                        Actual store averages, typical middle values (median),
                        and record counts for {dateWindow.label}.
                      </p>
                    </div>
                    <span className="rounded-full bg-surface-muted px-2.5 py-1 text-[11px] font-medium text-ink-secondary">
                      {result.group_summaries.length} groups / metrics
                    </span>
                  </div>

                  <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {result.group_summaries.map((g) => {
                      const unit = getGroupUnit(g);
                      const hasNumericStats = typeof g.mean === "number";
                      const extraEntries = Object.entries(g.extra ?? {}).filter(
                        ([k]) => k !== "unit"
                      );
                      return (
                        <div
                          key={g.group}
                          className="rounded-xl border border-line bg-surface-muted/50 p-3.5"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-xs font-bold text-ink-primary">
                              {g.group}
                            </div>
                            <span className="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[10px] font-semibold text-ink-muted">
                              {formatNumber(g.n)} records
                            </span>
                          </div>

                          {hasNumericStats ? (
                            <div className="mt-2.5 space-y-1.5 text-xs">
                              <div className="flex items-center justify-between">
                                <span className="text-ink-muted">Average</span>
                                <span className="font-bold text-ink-primary">
                                  {formatMetricValue(g.mean, g.group, unit)}
                                </span>
                              </div>
                              {typeof g.median === "number" && (
                                <div className="flex items-center justify-between">
                                  <span className="text-ink-muted">
                                    Typical (Median)
                                  </span>
                                  <span className="font-semibold text-ink-secondary">
                                    {formatMetricValue(g.median, g.group, unit)}
                                  </span>
                                </div>
                              )}
                              {typeof g.std_dev === "number" && (
                                <div className="flex items-center justify-between">
                                  <span className="text-ink-muted">
                                    Spread (SD)
                                  </span>
                                  <span className="font-medium text-ink-muted">
                                    ±{formatMetricValue(g.std_dev, g.group, unit)}
                                  </span>
                                </div>
                              )}
                            </div>
                          ) : (
                            <div className="mt-2.5 space-y-1 text-[11px]">
                              {extraEntries.slice(0, 4).map(([cat, cnt]) => (
                                <div
                                  key={cat}
                                  className="flex items-center justify-between"
                                >
                                  <span className="truncate text-ink-muted">
                                    {cat}
                                  </span>
                                  <span className="font-semibold text-ink-primary">
                                    {formatNumber(Number(cnt))} records
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Collapsible Statistical Details */}
              <section className="insightx-card rounded-2xl p-5">
                <button
                  type="button"
                  onClick={() => setShowStatisticalDetails((prev) => !prev)}
                  className="flex w-full items-center justify-between text-left"
                >
                  <div>
                    <span className="text-xs font-bold text-ink-primary">
                      {showStatisticalDetails
                        ? "Hide statistical details"
                        : "Show statistical details"}
                    </span>
                    <p className="mt-0.5 text-[11px] text-ink-muted">
                      View underlying SciPy test ({result.test_name}),{" "}
                      H₀ / H₁ hypotheses, p-value, degrees of freedom, and
                      model assumptions.
                    </p>
                  </div>
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-surface-muted text-ink-secondary">
                    {showStatisticalDetails ? (
                      <ChevronUp className="h-4 w-4" />
                    ) : (
                      <ChevronDown className="h-4 w-4" />
                    )}
                  </span>
                </button>

                {showStatisticalDetails && (
                  <div className="mt-4 space-y-4 border-t border-line pt-4">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                      <div className="rounded-xl bg-surface-muted p-3">
                        <div className="text-[11px] text-ink-muted">
                          {result.statistic_name}
                        </div>
                        <div className="mt-1 text-sm font-bold text-ink-primary">
                          {Number.isFinite(result.test_statistic)
                            ? result.test_statistic.toFixed(4)
                            : "—"}
                        </div>
                      </div>
                      <div className="rounded-xl bg-surface-muted p-3">
                        <div className="text-[11px] text-ink-muted">p-value</div>
                        <div className="mt-1 text-sm font-bold text-ink-primary">
                          {formatPValue(result.p_value)}
                        </div>
                      </div>
                      <div className="rounded-xl bg-surface-muted p-3">
                        <div className="text-[11px] text-ink-muted">
                          Threshold (α)
                        </div>
                        <div className="mt-1 text-sm font-bold text-ink-primary">
                          {result.alpha}
                        </div>
                      </div>
                      <div className="rounded-xl bg-surface-muted p-3">
                        <div className="text-[11px] text-ink-muted">
                          Sample size (n)
                        </div>
                        <div className="mt-1 text-sm font-bold text-ink-primary">
                          {formatNumber(result.sample_size)} records
                        </div>
                      </div>
                      <div className="rounded-xl bg-surface-muted p-3">
                        <div className="text-[11px] text-ink-muted">
                          Degrees of freedom
                        </div>
                        <div className="mt-1 text-sm font-bold text-ink-primary">
                          {result.degrees_of_freedom || "—"}
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div className="rounded-xl border border-line bg-surface-muted/40 p-3 text-xs">
                        <span className="font-semibold text-ink-primary">
                          Null Hypothesis (H₀):{" "}
                        </span>
                        <span className="text-ink-secondary">
                          {result.null_hypothesis}
                        </span>
                      </div>
                      <div className="rounded-xl border border-line bg-surface-muted/40 p-3 text-xs">
                        <span className="font-semibold text-ink-primary">
                          Alternative Hypothesis (H₁):{" "}
                        </span>
                        <span className="text-ink-secondary">
                          {result.alternative_hypothesis}
                        </span>
                      </div>
                    </div>

                    {result.confidence_interval &&
                      result.confidence_interval.length >= 2 && (
                        <div className="rounded-xl border border-line bg-surface-muted/40 p-3 text-xs">
                          <span className="font-semibold text-ink-primary">
                            {sampleHealth.confidencePct}% Confidence Interval for
                            difference{" "}
                            {resolvedUnits.primary
                              ? `(${getUnitDisplayLabel(resolvedUnits.primary)})`
                              : ""}
                            :{" "}
                          </span>
                          <span className="font-semibold text-brand">
                            {renderConfidenceIntervalText(result)}
                          </span>
                        </div>
                      )}

                    <div className="text-xs leading-relaxed text-ink-secondary">
                      <span className="font-semibold text-ink-primary">
                        Statistical readout:{" "}
                      </span>
                      {result.statistical_interpretation}
                    </div>

                    <div>
                      <h4 className="text-xs font-bold text-ink-primary">
                        Assumptions & checks
                      </h4>
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                        {result.assumptions.map((a, idx) => (
                          <li key={idx}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
              </section>
            </>
          ) : (
            /* ANALYST VIEW (Full statistical breakdown upfront) */
            <>
              <section className="insightx-card rounded-2xl p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                        result.decision === "reject_h0"
                          ? "bg-emerald-500/15 text-emerald-500"
                          : "bg-amber-500/15 text-amber-500"
                      }`}
                    >
                      {result.decision === "reject_h0" ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <HelpCircle className="h-3.5 w-3.5" />
                      )}
                      {result.decision_label}
                    </span>
                    <span className="rounded-full bg-surface-muted px-3 py-1 text-xs font-medium text-ink-secondary">
                      {result.test_name}
                    </span>
                    {resolvedUnits.primary && (
                      <span className="rounded-full bg-surface-muted px-3 py-1 text-xs font-medium text-ink-secondary">
                        Unit: {getUnitDisplayLabel(resolvedUnits.primary)}
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-ink-muted">
                    {result.selection_reason}
                  </span>
                </div>

                {/* H0 / H1 */}
                <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-xl border border-line bg-surface-muted p-3 text-xs">
                    <span className="font-semibold text-ink-primary">
                      Null Hypothesis:{" "}
                    </span>
                    <span className="text-ink-secondary">
                      {result.null_hypothesis}
                    </span>
                  </div>
                  <div className="rounded-xl border border-line bg-surface-muted p-3 text-xs">
                    <span className="font-semibold text-ink-primary">
                      Alternative Hypothesis:{" "}
                    </span>
                    <span className="text-ink-secondary">
                      {result.alternative_hypothesis}
                    </span>
                  </div>
                </div>

                {/* Statistical Metrics Grid */}
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">
                      {result.statistic_name}
                    </div>
                    <div className="mt-1 text-base font-bold text-ink-primary">
                      {Number.isFinite(result.test_statistic)
                        ? result.test_statistic.toFixed(4)
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">p-value</div>
                    <div className="mt-1 text-base font-bold text-ink-primary">
                      {formatPValue(result.p_value)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">
                      Significance (α)
                    </div>
                    <div className="mt-1 text-base font-bold text-ink-primary">
                      {result.alpha} ({sampleHealth.confidencePct}% CI)
                    </div>
                  </div>
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">
                      Sample Size (n)
                    </div>
                    <div className="mt-1 text-base font-bold text-ink-primary">
                      {formatNumber(result.sample_size)} records
                    </div>
                  </div>
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">
                      Degrees of Freedom
                    </div>
                    <div className="mt-1 text-base font-bold text-ink-primary">
                      {result.degrees_of_freedom || "—"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-surface-muted p-3">
                    <div className="text-[11px] text-ink-muted">
                      Confidence Interval{" "}
                      {resolvedUnits.primary
                        ? `(${resolvedUnits.primary})`
                        : ""}
                    </div>
                    <div className="mt-1 text-xs font-bold text-ink-primary">
                      {renderConfidenceIntervalText(result)}
                    </div>
                  </div>
                </div>
              </section>

              {/* Analyst Interpretations + Group Summary Table */}
              <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="insightx-card space-y-4 rounded-2xl p-6 lg:col-span-5">
                  <div>
                    <h3 className="text-sm font-bold text-ink-primary">
                      Statistical interpretation
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                      {result.statistical_interpretation}
                    </p>
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-ink-primary">
                      Practical business implications
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                      {result.business_implications}
                    </p>
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-ink-primary">
                      Assumptions & checks
                    </h3>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                      {result.assumptions.map((a, idx) => (
                        <li key={idx}>{a}</li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Group Summary Precision Table */}
                <div className="insightx-card rounded-2xl p-6 lg:col-span-7">
                  <h3 className="text-sm font-bold text-ink-primary">
                    Group Summary Breakdown (with Units)
                  </h3>
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-line text-[11px] text-ink-muted">
                          <th className="py-2 pr-3 font-semibold">
                            Group / Metric
                          </th>
                          <th className="py-2 pr-3 font-semibold">n (records)</th>
                          <th className="py-2 pr-3 font-semibold">Unit</th>
                          <th className="py-2 pr-3 font-semibold">Mean</th>
                          <th className="py-2 pr-3 font-semibold">Median</th>
                          <th className="py-2 font-semibold">Std Dev</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-line">
                        {result.group_summaries.map((g) => {
                          const unit = getGroupUnit(g);
                          const hasNumeric = typeof g.mean === "number";
                          const extraEntries = Object.entries(
                            g.extra ?? {}
                          ).filter(([k]) => k !== "unit");
                          return (
                            <tr key={g.group}>
                              <td className="py-2 pr-3 font-semibold text-ink-primary">
                                {g.group}
                              </td>
                              <td className="py-2 pr-3 text-ink-secondary">
                                {formatNumber(g.n)}
                              </td>
                              <td className="py-2 pr-3 text-ink-muted">
                                {unit || "—"}
                              </td>
                              <td className="py-2 pr-3 font-medium text-ink-primary">
                                {hasNumeric
                                  ? formatMetricValue(g.mean, g.group, unit)
                                  : extraEntries
                                      .slice(0, 2)
                                      .map(
                                        ([k, v]) =>
                                          `${k}: ${formatNumber(Number(v))}`
                                      )
                                      .join(" · ") || "—"}
                              </td>
                              <td className="py-2 pr-3 text-ink-secondary">
                                {typeof g.median === "number"
                                  ? formatMetricValue(g.median, g.group, unit)
                                  : "—"}
                              </td>
                              <td className="py-2 text-ink-secondary">
                                {typeof g.std_dev === "number"
                                  ? formatMetricValue(g.std_dev, g.group, unit)
                                  : "—"}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>
            </>
          )}

          {/* Shared Unit-Labeled Visual Comparison Chart */}
          <section className="insightx-card rounded-2xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-brand" />
                <h3 className="text-sm font-bold text-ink-primary">
                  Group / distribution comparison
                </h3>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                {result.chart_type === "scatter" ? (
                  <span>
                    X unit: {getUnitDisplayLabel(resolvedUnits.x)} • Y unit:{" "}
                    {getUnitDisplayLabel(resolvedUnits.y)}
                  </span>
                ) : (
                  <span>
                    Measured in: {getUnitDisplayLabel(resolvedUnits.y)}
                  </span>
                )}
              </div>
            </div>

            <div className="mt-4 h-72 w-full">
              {result.chart_data.length === 0 ? (
                <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-line text-xs text-ink-muted">
                  No chart data rows returned for this window.
                </div>
              ) : result.chart_type === "scatter" ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 20, bottom: 24, left: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
                    <XAxis
                      type="number"
                      dataKey="x"
                      name={resolvedUnits.xLabel}
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      tickFormatter={(v) =>
                        formatAxisTick(
                          Number(v),
                          resolvedUnits.xLabel,
                          resolvedUnits.x
                        )
                      }
                    >
                      <Label
                        value={`${resolvedUnits.xLabel}${resolvedUnits.x && !resolvedUnits.xLabel.includes(resolvedUnits.x) ? ` (${resolvedUnits.x})` : ""}`}
                        position="insideBottom"
                        offset={-14}
                        style={{ fill: colors.axis, fontSize: 11 }}
                      />
                    </XAxis>
                    <YAxis
                      type="number"
                      dataKey="y"
                      name={resolvedUnits.yLabel}
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      width={72}
                      tickFormatter={(v) =>
                        formatAxisTick(
                          Number(v),
                          resolvedUnits.yLabel,
                          resolvedUnits.y
                        )
                      }
                    >
                      <Label
                        value={`${resolvedUnits.yLabel}${resolvedUnits.y && !resolvedUnits.yLabel.includes(resolvedUnits.y) ? ` (${resolvedUnits.y})` : ""}`}
                        angle={-90}
                        position="insideLeft"
                        style={{
                          fill: colors.axis,
                          fontSize: 11,
                          textAnchor: "middle",
                        }}
                      />
                    </YAxis>
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload || payload.length === 0) {
                          return null;
                        }
                        const pt = payload[0].payload as {
                          x?: number;
                          y?: number;
                        };
                        return (
                          <div
                            className="rounded-xl border px-3 py-2 text-xs shadow-md"
                            style={{
                              backgroundColor: colors.tooltipBg,
                              borderColor: colors.tooltipBorder,
                            }}
                          >
                            <div className="font-semibold text-ink-primary">
                              Paired Store Observation
                            </div>
                            <div className="mt-1 text-ink-secondary">
                              {resolvedUnits.xLabel}:{" "}
                              <span className="font-bold text-ink-primary">
                                {formatMetricValue(
                                  pt.x,
                                  resolvedUnits.xLabel,
                                  resolvedUnits.x
                                )}
                              </span>
                            </div>
                            <div className="text-ink-secondary">
                              {resolvedUnits.yLabel}:{" "}
                              <span className="font-bold text-ink-primary">
                                {formatMetricValue(
                                  pt.y,
                                  resolvedUnits.yLabel,
                                  resolvedUnits.y
                                )}
                              </span>
                            </div>
                          </div>
                        );
                      }}
                    />
                    <Scatter
                      name="Store Observations"
                      data={result.chart_data}
                      fill={colors.brand}
                    />
                  </ScatterChart>
                </ResponsiveContainer>
              ) : result.chart_type === "grouped_bar" ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={result.chart_data}
                    margin={{ top: 10, right: 20, bottom: 20, left: 16 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke={colors.grid}
                      vertical={false}
                    />
                    <XAxis
                      dataKey="group"
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    >
                      <Label
                        value={resolvedUnits.xLabel}
                        position="insideBottom"
                        offset={-12}
                        style={{ fill: colors.axis, fontSize: 11 }}
                      />
                    </XAxis>
                    <YAxis
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={70}
                      tickFormatter={(v) =>
                        formatAxisTick(
                          Number(v),
                          resolvedUnits.yLabel,
                          resolvedUnits.y
                        )
                      }
                    >
                      <Label
                        value={resolvedUnits.yLabel}
                        angle={-90}
                        position="insideLeft"
                        style={{
                          fill: colors.axis,
                          fontSize: 11,
                          textAnchor: "middle",
                        }}
                      />
                    </YAxis>
                    <Tooltip
                      content={({ active, label, payload }) => {
                        if (!active || !payload || payload.length === 0) {
                          return null;
                        }
                        return (
                          <div
                            className="rounded-xl border px-3 py-2 text-xs shadow-md"
                            style={{
                              backgroundColor: colors.tooltipBg,
                              borderColor: colors.tooltipBorder,
                            }}
                          >
                            <div className="font-semibold text-ink-primary">
                              {String(label)}
                            </div>
                            <div className="mt-1 space-y-0.5">
                              {payload.map((entry) => (
                                <div
                                  key={String(entry.dataKey)}
                                  className="flex items-center justify-between gap-3 text-ink-secondary"
                                >
                                  <span>{String(entry.name)}:</span>
                                  <span className="font-bold text-ink-primary">
                                    {formatMetricValue(
                                      Number(entry.value),
                                      "records",
                                      resolvedUnits.y
                                    )}
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>
                        );
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                    {groupedBarKeys.map((key, idx) => (
                      <Bar
                        key={key}
                        dataKey={key}
                        name={key}
                        fill={
                          [
                            colors.brand,
                            colors.emerald,
                            colors.sky,
                            colors.amber,
                          ][idx % 4]
                        }
                        radius={[4, 4, 0, 0]}
                      />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={result.chart_data}
                    margin={{ top: 10, right: 20, bottom: 20, left: 16 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke={colors.grid}
                      vertical={false}
                    />
                    <XAxis
                      dataKey="group"
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    >
                      <Label
                        value={resolvedUnits.xLabel}
                        position="insideBottom"
                        offset={-12}
                        style={{ fill: colors.axis, fontSize: 11 }}
                      />
                    </XAxis>
                    <YAxis
                      tick={{ fill: colors.axis, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={72}
                      tickFormatter={(v) =>
                        formatAxisTick(
                          Number(v),
                          resolvedUnits.yLabel,
                          resolvedUnits.y
                        )
                      }
                    >
                      <Label
                        value={resolvedUnits.yLabel}
                        angle={-90}
                        position="insideLeft"
                        style={{
                          fill: colors.axis,
                          fontSize: 11,
                          textAnchor: "middle",
                        }}
                      />
                    </YAxis>
                    <Tooltip
                      content={({ active, label, payload }) => {
                        if (!active || !payload || payload.length === 0) {
                          return null;
                        }
                        const row = payload[0].payload as {
                          mean?: number;
                          n?: number;
                        };
                        return (
                          <div
                            className="rounded-xl border px-3 py-2 text-xs shadow-md"
                            style={{
                              backgroundColor: colors.tooltipBg,
                              borderColor: colors.tooltipBorder,
                            }}
                          >
                            <div className="font-semibold text-ink-primary">
                              {String(label)}
                            </div>
                            <div className="mt-1 text-ink-secondary">
                              Average:{" "}
                              <span className="font-bold text-ink-primary">
                                {formatMetricValue(
                                  row.mean,
                                  resolvedUnits.yLabel,
                                  resolvedUnits.y
                                )}
                              </span>
                            </div>
                            {typeof row.n === "number" && (
                              <div className="text-[11px] text-ink-muted">
                                Based on {formatNumber(row.n)} records
                              </div>
                            )}
                          </div>
                        );
                      }}
                    />
                    <Bar
                      dataKey="mean"
                      name={`Group Average (${resolvedUnits.y || "value"})`}
                      fill={colors.brand}
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>

            <p className="mt-3 text-[11px] text-ink-muted">{chartCaption}</p>
          </section>
        </div>
      )}
    </div>
  );
};
