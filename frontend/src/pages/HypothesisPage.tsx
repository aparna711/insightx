import React, { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  FlaskConical,
  HelpCircle,
  Loader2,
  Play,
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
} from "recharts";
import { fetchRevenueTrend } from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { fetchHypothesisPresets, runHypothesisTest } from "../api/intelligenceApi";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { useTheme } from "../hooks/useTheme";
import { HypothesisPresetItem, HypothesisTestResponse } from "../types/intelligence";
import { formatNumber } from "../utils/format";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

const TEST_OPTIONS = [
  { value: "auto", label: "Auto-select from question" },
  { value: "anova", label: "One-way ANOVA (multiple groups)" },
  { value: "independent_t", label: "Independent t-test (two groups)" },
  { value: "paired_t", label: "Paired t-test (matched snapshots)" },
  { value: "chi_square", label: "Chi-square test of independence" },
  { value: "pearson", label: "Pearson linear correlation test" },
  { value: "spearman", label: "Spearman rank correlation test" },
];

export const HypothesisPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { resolvedTheme } = useTheme();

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

  const handleRunTest = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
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
    if (!result || result.chart_type !== "grouped_bar" || result.chart_data.length === 0) {
      return [];
    }
    return Object.keys(result.chart_data[0]).filter((k) => k !== "group");
  }, [result]);

  return (
    <div className="space-y-6">
      {/* Top Form Card (matches statistical analysis.png) */}
      <section className="insightx-card rounded-2xl p-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
            <FlaskConical className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-ink-primary">
              Hypothesis testing workbench
            </h2>
            <p className="text-xs text-ink-secondary">
              Formulate a retail question, select α, and run live SciPy tests against MySQL records
            </p>
          </div>
        </div>

        <form onSubmit={handleRunTest} className="mt-5 space-y-4">
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <label
                htmlFor="research-question"
                className="block text-xs font-semibold text-ink-primary"
              >
                Business research question
              </label>
              <input
                id="research-question"
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="e.g., Does average transaction revenue differ across cities?"
                className="mt-1.5 w-full rounded-xl border border-borderc bg-elevated px-3.5 py-2.5 text-sm text-ink-primary placeholder:text-ink-secondary focus:border-brand focus:outline-none"
              />
            </div>

            <div className="lg:col-span-3">
              <label
                htmlFor="test-type-select"
                className="block text-xs font-semibold text-ink-primary"
              >
                Statistical test
              </label>
              <select
                id="test-type-select"
                value={testType}
                onChange={(e) => setTestType(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-borderc bg-elevated px-3 py-2.5 text-xs font-medium text-ink-primary focus:border-brand focus:outline-none"
              >
                {TEST_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value} className="bg-card">
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-1">
              <label
                htmlFor="alpha-select"
                className="block text-xs font-semibold text-ink-primary"
              >
                Alpha (α)
              </label>
              <select
                id="alpha-select"
                value={alpha}
                onChange={(e) => setAlpha(Number(e.target.value))}
                className="mt-1.5 w-full rounded-xl border border-borderc bg-elevated px-2.5 py-2.5 text-xs font-semibold text-ink-primary tabular-nums focus:border-brand focus:outline-none"
              >
                <option value={0.01} className="bg-card">0.01</option>
                <option value={0.05} className="bg-card">0.05</option>
                <option value={0.1} className="bg-card">0.10</option>
              </select>
            </div>

            <div className="flex items-end lg:col-span-2">
              <button
                type="submit"
                disabled={loading || !question.trim()}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#7565F6] px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:opacity-95 disabled:opacity-50"
              >
                {loading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Play className="h-4 w-4" />
                )}
                Run hypothesis test
              </button>
            </div>
          </div>

          {presets.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-[11px] font-semibold text-ink-secondary">
                Presets:
              </span>
              {presets.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setQuestion(p.research_question);
                    setTestType(p.recommended_test);
                  }}
                  className="rounded-full border border-borderc bg-elevated px-3 py-1 text-[11px] font-medium text-ink-primary hover:border-brand hover:text-brand"
                >
                  {p.description}
                </button>
              ))}
            </div>
          )}
        </form>
      </section>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-500">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Results Section */}
      {result && (
        <div className="space-y-5">
          {/* Decision & Core Metrics Row */}
          <section className="insightx-card rounded-2xl p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  {result.test_name}
                </div>
                <h3 className="mt-0.5 text-lg font-bold text-ink-primary">
                  {result.research_question}
                </h3>
                <p className="mt-1 text-xs text-ink-secondary">{result.selection_reason}</p>
              </div>

              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-bold ${
                  result.decision === "reject_h0"
                    ? "bg-[#27B78A]/15 text-[#27B78A]"
                    : "bg-[#F4AD4E]/15 text-[#F4AD4E]"
                }`}
              >
                {result.decision === "reject_h0" ? (
                  <CheckCircle2 className="h-4 w-4" />
                ) : (
                  <HelpCircle className="h-4 w-4" />
                )}
                {result.decision_label}
              </span>
            </div>

            {/* H0 & H1 */}
            <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-xl border border-borderc bg-elevated/40 p-3.5 text-xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                  Null hypothesis (H₀)
                </div>
                <div className="mt-1 font-semibold text-ink-primary">
                  {result.null_hypothesis}
                </div>
              </div>
              <div className="rounded-xl border border-borderc bg-elevated/40 p-3.5 text-xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                  Alternative hypothesis (H₁)
                </div>
                <div className="mt-1 font-semibold text-ink-primary">
                  {result.alternative_hypothesis}
                </div>
              </div>
            </div>

            {/* Test Numbers */}
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5 tabular-nums">
              <div className="rounded-xl border border-borderc bg-card p-3">
                <div className="text-[10px] uppercase text-ink-secondary">
                  {result.statistic_name}
                </div>
                <div className="mt-1 text-lg font-bold text-brand">
                  {result.test_statistic}
                </div>
              </div>
              <div className="rounded-xl border border-borderc bg-card p-3">
                <div className="text-[10px] uppercase text-ink-secondary">p-value</div>
                <div className="mt-1 text-lg font-bold text-ink-primary">
                  {result.p_value.toExponential(3)}
                </div>
              </div>
              <div className="rounded-xl border border-borderc bg-card p-3">
                <div className="text-[10px] uppercase text-ink-secondary">Sample size (n)</div>
                <div className="mt-1 text-lg font-bold text-ink-primary">
                  {formatNumber(result.sample_size)}
                </div>
              </div>
              <div className="rounded-xl border border-borderc bg-card p-3">
                <div className="text-[10px] uppercase text-ink-secondary">Degrees of freedom</div>
                <div className="mt-1 text-lg font-bold text-ink-primary">
                  {result.degrees_of_freedom || "—"}
                </div>
              </div>
              <div className="rounded-xl border border-borderc bg-card p-3">
                <div className="text-[10px] uppercase text-ink-secondary">
                  Confidence interval
                </div>
                <div className="mt-1 text-sm font-bold text-ink-primary">
                  {result.confidence_interval
                    ? `[${result.confidence_interval[0]}, ${result.confidence_interval[1]}]`
                    : `α = ${result.alpha}`}
                </div>
              </div>
            </div>
          </section>

          {/* Interpretation + Chart Row */}
          <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="insightx-card space-y-4 rounded-2xl p-6 lg:col-span-6">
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

            <div className="insightx-card rounded-2xl p-6 lg:col-span-6">
              <h3 className="text-sm font-bold text-ink-primary">
                Group / distribution comparison
              </h3>
              <div className="mt-4 h-64 w-full">
                {result.chart_type === "scatter" ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart>
                      <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
                      <XAxis type="number" dataKey="x" tick={{ fill: colors.axis, fontSize: 11 }} />
                      <YAxis type="number" dataKey="y" tick={{ fill: colors.axis, fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.tooltipBg,
                          borderColor: colors.tooltipBorder,
                          borderRadius: "12px",
                          fontSize: "12px",
                        }}
                      />
                      <Scatter data={result.chart_data} fill={colors.brand} />
                    </ScatterChart>
                  </ResponsiveContainer>
                ) : result.chart_type === "grouped_bar" ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={result.chart_data}>
                      <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                      <XAxis dataKey="group" tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.tooltipBg,
                          borderColor: colors.tooltipBorder,
                          borderRadius: "12px",
                          fontSize: "12px",
                        }}
                      />
                      {groupedBarKeys.map((key, idx) => (
                        <Bar
                          key={key}
                          dataKey={key}
                          fill={[colors.brand, colors.emerald, colors.sky, colors.amber][idx % 4]}
                          radius={[4, 4, 0, 0]}
                        />
                      ))}
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={result.chart_data}>
                      <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                      <XAxis dataKey="group" tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: colors.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.tooltipBg,
                          borderColor: colors.tooltipBorder,
                          borderRadius: "12px",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="mean" name="Group Mean" fill={colors.brand} radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
