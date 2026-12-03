import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { AlertCircle, Loader2, RefreshCw, Sigma } from "lucide-react";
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
  CorrelationsResponse,
  DescriptiveStatsResponse,
  VariableDescriptiveStats,
} from "../types/intelligence";
import { formatNumber } from "../utils/format";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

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
        Min: {stat.min}
      </text>
      <text x={150} y={82} fontSize="10" fill="#27B78A" fontWeight="600">
        Med: {stat.median}
      </text>
      <text x={336} y={82} fontSize="10" textAnchor="end" fill="currentColor" className="text-ink-secondary">
        Max: {stat.max}
      </text>
    </svg>
  );
};

export const StatisticsPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { resolvedTheme } = useTheme();

  const [dataset, setDataset] = useState<string>("sale_items");
  const [corrScope, setCorrScope] = useState<string>("branch_metrics");
  const [corrMethod, setCorrMethod] = useState<"pearson" | "spearman" | "covariance">("pearson");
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
        fetchCorrelations(corrScope, filters, scatterX || undefined, scatterY || undefined),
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
  }, [anchorReady, dataset, corrScope, filters, scatterX, scatterY, selectedVar]);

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
    const map = new Map<string, (typeof corrData extends null ? never : NonNullable<typeof corrData>["matrix"][number])>();
    for (const cell of corrData?.matrix || []) {
      map.set(`${cell.var_x}__${cell.var_y}`, cell);
    }
    return map;
  }, [corrData]);

  return (
    <div className="space-y-6">
      {/* Controls */}
      <div className="insightx-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs">
            <Sigma className="h-3.5 w-3.5 text-brand" />
            <span className="font-medium text-ink-secondary">Descriptive dataset:</span>
            <select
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

        <button
          type="button"
          onClick={() => void loadStats()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card"
        >
          <RefreshCw className={`h-3.5 w-3.5 text-brand ${loading ? "animate-spin" : ""}`} />
          Recompute SciPy stats
        </button>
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
      ) : (
        <>
          {/* Descriptive Statistics Table */}
          <section className="insightx-card rounded-2xl overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderc px-5 py-3.5">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Descriptive statistics · {dataset}
                </h2>
                <p className="text-xs text-ink-secondary tabular-nums">
                  {formatNumber(descData?.row_count || 0)} database observations analyzed via NumPy & SciPy
                </p>
              </div>
            </div>

            {!descData || descData.variables.length === 0 ? (
              <div className="p-8 text-center text-xs text-ink-secondary">
                No numerical records available for this dataset and timeframe.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                    <tr>
                      <th className="px-3 py-2.5">Variable</th>
                      <th className="px-3 py-2.5 text-right">n</th>
                      <th className="px-3 py-2.5 text-right">Mean</th>
                      <th className="px-3 py-2.5 text-right">Median</th>
                      <th className="px-3 py-2.5 text-right">Mode</th>
                      <th className="px-3 py-2.5 text-right">Min</th>
                      <th className="px-3 py-2.5 text-right">Max</th>
                      <th className="px-3 py-2.5 text-right">Std Dev</th>
                      <th className="px-3 py-2.5 text-right">IQR</th>
                      <th className="px-3 py-2.5 text-right">CV %</th>
                      <th className="px-3 py-2.5 text-right">Skew</th>
                      <th className="px-3 py-2.5 text-right">Kurtosis</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderc/70">
                    {descData.variables.map((v) => (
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
                        <td className="px-3 py-2.5 text-right font-semibold text-brand">{v.mean}</td>
                        <td className="px-3 py-2.5 text-right">{v.median}</td>
                        <td className="px-3 py-2.5 text-right">{v.mode ?? "—"}</td>
                        <td className="px-3 py-2.5 text-right">{v.min}</td>
                        <td className="px-3 py-2.5 text-right">{v.max}</td>
                        <td className="px-3 py-2.5 text-right">{v.std_dev}</td>
                        <td className="px-3 py-2.5 text-right">{v.iqr}</td>
                        <td className="px-3 py-2.5 text-right">{v.cv_pct ?? "—"}%</td>
                        <td className="px-3 py-2.5 text-right">{v.skewness}</td>
                        <td className="px-3 py-2.5 text-right">{v.kurtosis}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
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
                      Range {activeVarStats.range} · Variance {activeVarStats.variance} ·{" "}
                      {activeVarStats.outliers_count} IQR outliers flagged
                    </p>
                  </div>
                  <select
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
                    ["P10", activeVarStats.p10],
                    ["Q1 (25%)", activeVarStats.q1],
                    ["Median", activeVarStats.median],
                    ["Q3 (75%)", activeVarStats.q3],
                    ["P90", activeVarStats.p90],
                    ["IQR", activeVarStats.iqr],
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
                      Click any cell to plot its scatter relationship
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
                                : cell?.spearman_p_value;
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
                                  pVal !== undefined
                                    ? `${vx.label} vs ${vy.label}: p = ${pVal}`
                                    : `${vx.label} vs ${vy.label}`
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
    </div>
  );
};
