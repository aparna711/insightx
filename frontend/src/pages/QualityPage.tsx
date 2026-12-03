import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  Loader2,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  UploadCloud,
  X,
} from "lucide-react";
import { extractApiError } from "../api/client";
import {
  fetchBatchQualityReport,
  fetchUploadHistory,
  rollbackBatch,
} from "../api/pipelineApi";
import { QualityReportResponse, UploadBatchSummary } from "../types/pipeline";
import { useAuth } from "../contexts/AuthContext";
import { formatNumber, formatPercent } from "../utils/format";

function sumErrorKeys(batches: UploadBatchSummary[], keys: string[]): number {
  let sum = 0;
  for (const b of batches) {
    if (b.status === "rolled_back" || !b.error_summary) continue;
    for (const k of keys) {
      const val = b.error_summary[k];
      if (typeof val === "number") sum += val;
    }
  }
  return sum;
}

function statusBadge(status: string): string {
  switch (status) {
    case "completed":
      return "bg-[#27B78A]/15 text-[#27B78A]";
    case "completed_with_errors":
      return "bg-[#F4AD4E]/15 text-[#F4AD4E]";
    case "rolled_back":
      return "bg-elevated text-ink-secondary";
    case "failed":
      return "bg-rose-500/15 text-rose-500";
    default:
      return "bg-brand-soft text-brand";
  }
}

export const QualityPage: React.FC = () => {
  const { user } = useAuth();
  const canRollback = user?.branch_scope.can_rollback ?? true;
  const canUpload = user?.branch_scope.can_upload ?? true;
  const [batches, setBatches] = useState<UploadBatchSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);
  const [rollingBackId, setRollingBackId] = useState<string | null>(null);

  const [inspectBatchId, setInspectBatchId] = useState<string | null>(null);
  const [inspectStatusFilter, setInspectStatusFilter] = useState<
    "all" | "cleaned" | "rejected" | "duplicate"
  >("all");
  const [qualityReport, setQualityReport] = useState<QualityReportResponse | null>(null);
  const [reportLoading, setReportLoading] = useState<boolean>(false);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchUploadHistory({ limit: 100, offset: 0 });
      setBatches(res.items);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const loadReport = useCallback(
    async (batchId: string, recordStatus: "all" | "cleaned" | "rejected" | "duplicate") => {
      setReportLoading(true);
      try {
        const res = await fetchBatchQualityReport(batchId, {
          recordStatus: recordStatus === "all" ? undefined : recordStatus,
          limit: 100,
          offset: 0,
        });
        setQualityReport(res);
      } catch (err) {
        setError(extractApiError(err));
      } finally {
        setReportLoading(false);
      }
    },
    []
  );

  const openInspector = (batchId: string) => {
    setInspectBatchId(batchId);
    setInspectStatusFilter("all");
    void loadReport(batchId, "all");
  };

  const handleRollback = async (batch: UploadBatchSummary) => {
    const confirmed = window.confirm(
      `Roll back batch '${batch.filename}' (${batch.inserted_rows} inserted ${batch.entity_type} rows)? Unrelated records will not be touched.`
    );
    if (!confirmed) return;
    setRollingBackId(batch.batch_id);
    setError(null);
    setActionBanner(null);
    try {
      const res = await rollbackBatch(batch.batch_id);
      setActionBanner(res.message);
      await loadHistory();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setRollingBackId(null);
    }
  };

  const activeBatches = useMemo(
    () => batches.filter((b) => b.status !== "rolled_back"),
    [batches]
  );

  const totals = useMemo(() => {
    const uploaded = activeBatches.reduce((acc, b) => acc + b.total_rows, 0);
    const accepted = activeBatches.reduce((acc, b) => acc + b.inserted_rows, 0);
    const pendingReview = activeBatches.reduce(
      (acc, b) => acc + b.rejected_rows + b.duplicate_rows,
      0
    );
    const healthScore = uploaded > 0 ? (accepted / uploaded) * 100 : 0;
    return { uploaded, accepted, pendingReview, healthScore };
  }, [activeBatches]);

  const pillars = useMemo(() => {
    const total = Math.max(1, totals.uploaded);
    const missingIssues = sumErrorKeys(activeBatches, ["missing_required"]);
    const dateIssues = sumErrorKeys(activeBatches, ["invalid_date", "non_iso_date"]);
    const schemaIssues = sumErrorKeys(activeBatches, [
      "type_mismatch",
      "invalid_foreign_key",
      "inconsistent_casing",
    ]);
    const duplicateIssues = activeBatches.reduce(
      (acc, b) => acc + b.duplicate_rows,
      0
    );

    const scoreFor = (issues: number) =>
      totals.uploaded === 0
        ? 0
        : Math.max(0, Math.min(100, ((total - issues) / total) * 100));

    return [
      {
        name: "Completeness",
        desc: "Required fields populated without blank keys",
        score: scoreFor(missingIssues),
        issues: missingIssues,
        barColor: "bg-[#7565F6]",
      },
      {
        name: "Timeliness",
        desc: "Valid ISO-8601 calendar dates and timestamps",
        score: scoreFor(dateIssues),
        issues: dateIssues,
        barColor: "bg-[#55A6F6]",
      },
      {
        name: "Schema validity",
        desc: "Numeric types, canonical enums, and parent foreign keys",
        score: scoreFor(schemaIssues),
        issues: schemaIssues,
        barColor: "bg-[#27B78A]",
      },
      {
        name: "Uniqueness",
        desc: "Deduplicated primary and SKU keys across batches",
        score: scoreFor(duplicateIssues),
        issues: duplicateIssues,
        barColor: "bg-[#F4AD4E]",
      },
    ];
  }, [activeBatches, totals.uploaded]);

  return (
    <div className="space-y-6">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-ink-secondary">
          Live ingestion lineage, data quality pillars, and per-batch rollback from{" "}
          <code className="text-brand">upload_batches</code>.
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadHistory()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-borderc bg-card px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-elevated"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-brand ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {canUpload && (
            <Link
              to="/upload"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#7565F6] px-3.5 py-1.5 text-xs font-semibold text-white hover:opacity-95"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              Upload CSV
            </Link>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-500">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {actionBanner && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-[#27B78A]/30 bg-[#27B78A]/10 p-3.5 text-xs text-[#27B78A]">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{actionBanner}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionBanner(null)}
            className="text-xs font-semibold underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Top 4 Summary Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="insightx-card rounded-2xl p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-secondary">Health score</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#27B78A]/15 text-[#27B78A]">
              <ShieldCheck className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold text-ink-primary tabular-nums">
            {formatPercent(totals.healthScore)}
          </div>
          <div className="mt-1.5 text-[11px] text-ink-secondary">
            Accepted vs uploaded records
          </div>
        </div>

        <div className="insightx-card rounded-2xl p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-secondary">Uploaded records</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <UploadCloud className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold text-ink-primary tabular-nums">
            {formatNumber(totals.uploaded)}
          </div>
          <div className="mt-1.5 text-[11px] text-ink-secondary">
            Across {activeBatches.length} active batches
          </div>
        </div>

        <div className="insightx-card rounded-2xl p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-secondary">Accepted records</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#27B78A]/15 text-[#27B78A]">
              <CheckCircle2 className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold text-ink-primary tabular-nums">
            {formatNumber(totals.accepted)}
          </div>
          <div className="mt-1.5 text-[11px] text-ink-secondary">
            Available to analytics
          </div>
        </div>

        <div className="insightx-card rounded-2xl p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-secondary">Pending review</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#F4AD4E]/15 text-[#F4AD4E]">
              <ShieldAlert className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold text-ink-primary tabular-nums">
            {formatNumber(totals.pendingReview)}
          </div>
          <div className="mt-1.5 text-[11px] text-ink-secondary">
            Quarantined / duplicate rows requiring review
          </div>
        </div>
      </section>

      {/* Two-Column Lower Section */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left Card: Quality Pillars */}
        <div className="insightx-card rounded-2xl p-5 lg:col-span-5">
          <h2 className="text-base font-bold text-ink-primary">Quality pillars</h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Computed across active upload batches in MySQL
          </p>

          <div className="mt-5 space-y-4">
            {pillars.map((pillar) => (
              <div
                key={pillar.name}
                className="rounded-xl border border-borderc bg-elevated/40 p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-ink-primary">
                      {pillar.name}
                    </div>
                    <div className="text-[11px] text-ink-secondary">{pillar.desc}</div>
                  </div>
                  <div className="text-right tabular-nums">
                    <div className="text-sm font-bold text-ink-primary">
                      {formatPercent(pillar.score)}
                    </div>
                    <div className="text-[11px] text-ink-secondary">
                      {formatNumber(pillar.issues)} issues
                    </div>
                  </div>
                </div>
                <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-borderc">
                  <div
                    style={{ width: `${Math.round(pillar.score)}%` }}
                    className={`h-full rounded-full ${pillar.barColor}`}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right Card: Ingestion Log Table */}
        <div className="insightx-card rounded-2xl p-5 lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-ink-primary">Ingestion log</h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Inspect row-level original vs. cleaned payloads or roll back individual batches
              </p>
            </div>
            <span className="text-xs font-medium text-ink-secondary tabular-nums">
              {batches.length} batches
            </span>
          </div>

          {loading && batches.length === 0 ? (
            <div className="space-y-2.5 animate-pulse">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-12 rounded-xl bg-elevated" />
              ))}
            </div>
          ) : batches.length === 0 ? (
            <div className="rounded-xl border border-borderc bg-elevated/40 p-8 text-center text-xs text-ink-secondary">
              No upload batches recorded yet. Upload a CSV on the{" "}
              <Link to="/upload" className="font-semibold text-brand underline">
                Data upload
              </Link>{" "}
              page to inspect quality metrics.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-borderc">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  <tr>
                    <th className="px-3 py-2.5">DATASET</th>
                    <th className="px-3 py-2.5 text-right">RECORDS</th>
                    <th className="px-3 py-2.5 text-right">ACCEPTED</th>
                    <th className="px-3 py-2.5">STATUS</th>
                    <th className="px-3 py-2.5 text-right">ACTIONS</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderc/70">
                  {batches.map((b) => (
                    <tr key={b.batch_id} className="hover:bg-elevated/40">
                      <td className="px-3 py-2.5">
                        <div className="font-semibold text-ink-primary">
                          {b.entity_type}
                        </div>
                        <div className="max-w-[170px] truncate text-[11px] text-ink-secondary">
                          {b.filename}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-medium text-ink-primary tabular-nums">
                        {formatNumber(b.total_rows)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-semibold text-[#27B78A] tabular-nums">
                        {formatNumber(b.inserted_rows)}
                        {(b.rejected_rows > 0 || b.duplicate_rows > 0) && (
                          <div className="text-[10px] font-normal text-[#F4AD4E]">
                            {b.rejected_rows} rej · {b.duplicate_rows} dup
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${statusBadge(
                            b.status
                          )}`}
                        >
                          {b.status}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openInspector(b.batch_id)}
                            className="inline-flex items-center gap-1 rounded-md border border-borderc bg-card px-2 py-1 text-[11px] font-semibold text-ink-primary hover:bg-elevated"
                          >
                            <Eye className="h-3 w-3 text-brand" />
                            Inspect
                          </button>
                          {b.status !== "rolled_back" && b.inserted_rows > 0 && canRollback && (
                            <button
                              type="button"
                              disabled={rollingBackId === b.batch_id}
                              onClick={() => void handleRollback(b)}
                              className="inline-flex items-center gap-1 rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[11px] font-semibold text-rose-500 hover:bg-rose-500/20 disabled:opacity-50"
                            >
                              {rollingBackId === b.batch_id ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <RotateCcw className="h-3 w-3" />
                              )}
                              Rollback
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {/* Batch Inspection Modal */}
      {inspectBatchId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
          <div className="insightx-card flex max-h-[85vh] w-full max-w-4xl flex-col rounded-2xl">
            <div className="flex items-center justify-between border-b border-borderc px-5 py-4">
              <div>
                <h3 className="text-base font-bold text-ink-primary">
                  Batch quality audit · {qualityReport?.batch.entity_type || "..."}
                </h3>
                <p className="text-xs text-ink-secondary">
                  Batch ID: <code>{inspectBatchId}</code>
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setInspectBatchId(null);
                  setQualityReport(null);
                }}
                className="rounded-lg p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderc bg-elevated/40 px-5 py-2.5">
              <div className="flex items-center gap-1.5">
                {(["all", "cleaned", "rejected", "duplicate"] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => {
                      setInspectStatusFilter(tab);
                      void loadReport(inspectBatchId, tab);
                    }}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize ${
                      inspectStatusFilter === tab
                        ? "bg-brand text-white"
                        : "bg-card text-ink-secondary hover:text-ink-primary"
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
              {qualityReport && (
                <span className="text-xs text-ink-secondary tabular-nums">
                  Showing {qualityReport.records.length} of{" "}
                  {formatNumber(qualityReport.total_matching_records)} matching rows
                </span>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-5">
              {reportLoading ? (
                <div className="flex items-center justify-center py-12 text-xs text-ink-secondary">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-brand" />
                  Loading batch audit records...
                </div>
              ) : !qualityReport || qualityReport.records.length === 0 ? (
                <div className="py-12 text-center text-xs text-ink-secondary">
                  No records match this status filter.
                </div>
              ) : (
                <div className="space-y-3">
                  {qualityReport.records.map((rec) => (
                    <div
                      key={rec.record_id}
                      className="rounded-xl border border-borderc bg-elevated/30 p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-ink-primary tabular-nums">
                          Row #{rec.row_number}{" "}
                          {rec.target_record_id && (
                            <span className="font-mono text-brand">
                              ({rec.target_record_id})
                            </span>
                          )}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            rec.record_status === "cleaned"
                              ? "bg-[#27B78A]/15 text-[#27B78A]"
                              : rec.record_status === "duplicate"
                                ? "bg-[#F4AD4E]/15 text-[#F4AD4E]"
                                : "bg-rose-500/15 text-rose-500"
                          }`}
                        >
                          {rec.record_status}
                        </span>
                      </div>

                      {rec.rejection_reasons && rec.rejection_reasons.length > 0 && (
                        <div className="mt-2 rounded-lg bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-500">
                          {rec.rejection_reasons.join(" · ")}
                        </div>
                      )}

                      {rec.transformations_applied &&
                        rec.transformations_applied.length > 0 && (
                          <div className="mt-2 rounded-lg bg-[#55A6F6]/10 px-2.5 py-1.5 text-[11px] text-[#55A6F6]">
                            Cleaned: {rec.transformations_applied.join(" · ")}
                          </div>
                        )}

                      <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
                        <div className="rounded-lg border border-borderc bg-card p-2">
                          <div className="mb-1 text-[10px] font-semibold uppercase text-ink-secondary">
                            Original payload
                          </div>
                          <pre className="max-h-28 overflow-auto text-[11px] text-ink-primary">
                            {JSON.stringify(rec.original_payload, null, 2)}
                          </pre>
                        </div>
                        {rec.cleaned_payload && (
                          <div className="rounded-lg border border-borderc bg-card p-2">
                            <div className="mb-1 text-[10px] font-semibold uppercase text-[#27B78A]">
                              Cleaned payload
                            </div>
                            <pre className="max-h-28 overflow-auto text-[11px] text-ink-primary">
                              {JSON.stringify(rec.cleaned_payload, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
