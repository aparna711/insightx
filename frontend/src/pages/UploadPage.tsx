import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Archive,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  Download,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { extractApiError } from "../api/client";
import {
  fetchSamplesList,
  getSampleDownloadUrl,
  getSamplesZipDownloadUrl,
  importUploadCsv,
  previewUploadCsv,
  validateUploadCsv,
} from "../api/pipelineApi";
import {
  CleaningRules,
  ImportResponse,
  PreviewResponse,
  SampleDatasetInfo,
  ValidationResponse,
} from "../types/pipeline";
import { useAuth } from "../contexts/AuthContext";
import { formatNumber } from "../utils/format";

const DEFAULT_RULES: CleaningRules = {
  trim_whitespace: true,
  normalize_casing: true,
  parse_flexible_dates: true,
  strip_currency_symbols: true,
  recalculate_derived_totals: false,
  skip_duplicates: true,
  reject_invalid_rows: true,
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const UploadPage: React.FC = () => {
  const { user, isBranchLocked, lockedBranchId } = useAuth();
  const isReadOnly = user?.branch_scope.read_only ?? false;
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [samples, setSamples] = useState<SampleDatasetInfo[]>([]);
  const [samplesLoading, setSamplesLoading] = useState<boolean>(true);
  const [samplesExpanded, setSamplesExpanded] = useState<boolean>(true);

  const [datasetType, setDatasetType] = useState<string>("branches");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState<boolean>(false);

  const [previewData, setPreviewData] = useState<PreviewResponse | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [validationData, setValidationData] = useState<ValidationResponse | null>(null);
  const [cleaningRules, setCleaningRules] = useState<CleaningRules>(DEFAULT_RULES);
  const [importResult, setImportResult] = useState<ImportResponse | null>(null);

  const [busyStep, setBusyStep] = useState<"preview" | "validate" | "import" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await fetchSamplesList();
        if (!active) return;
        setSamples(res.datasets);
      } catch {
        // Non-blocking: sample panel still works once backend is up
      } finally {
        if (active) setSamplesLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const activeSampleMeta = useMemo(
    () => samples.find((s) => s.dataset_name === datasetType),
    [samples, datasetType]
  );

  const handleFileSelected = useCallback((file: File | null) => {
    if (!file) return;
    setSelectedFile(file);
    setPreviewData(null);
    setValidationData(null);
    setImportResult(null);
    setColumnMapping({});
    setError(null);
  }, []);

  const handlePreviewAndValidate = async () => {
    if (!selectedFile) {
      setError("Please choose a .csv file first.");
      return;
    }
    setError(null);
    setImportResult(null);
    setBusyStep("preview");
    try {
      const preview = await previewUploadCsv(selectedFile, datasetType, 8);
      setPreviewData(preview);
      setColumnMapping(preview.suggested_mapping);

      setBusyStep("validate");
      const validation = await validateUploadCsv({
        datasetType,
        uploadId: preview.upload_id,
        columnMapping: preview.suggested_mapping,
      });
      setValidationData(validation);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setBusyStep(null);
    }
  };

  const handleRevalidateMapping = async () => {
    if (!previewData) return;
    setError(null);
    setBusyStep("validate");
    try {
      const validation = await validateUploadCsv({
        datasetType,
        uploadId: previewData.upload_id,
        columnMapping,
      });
      setValidationData(validation);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setBusyStep(null);
    }
  };

  const handleApproveAndImport = async () => {
    if (!previewData && !selectedFile) return;
    setError(null);
    setBusyStep("import");
    try {
      const result = await importUploadCsv({
        datasetType,
        uploadId: validationData?.upload_id || previewData?.upload_id,
        file: previewData ? undefined : selectedFile || undefined,
        columnMapping,
        cleaningRules,
        uploadedBy: "workspace_analyst",
      });
      setImportResult(result);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setBusyStep(null);
    }
  };

  const toggleRule = (key: keyof CleaningRules) => {
    setCleaningRules((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="space-y-6">
      {/* Sample Dataset & Template Bar */}
      <section className="insightx-card rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-brand" />
              <h2 className="text-sm font-bold text-ink-primary">
                Sample datasets & CSV templates
              </h2>
              <span className="rounded-full bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                Upload order 1 → 8
              </span>
            </div>
            <p className="mt-0.5 text-xs text-ink-secondary">
              Download generated Indian supermarket CSVs or clean header-only templates with exact schema columns.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <a
              href={getSamplesZipDownloadUrl("all")}
              download
              className="inline-flex items-center gap-1.5 rounded-lg border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card"
            >
              <Archive className="h-3.5 w-3.5 text-brand" />
              Download all ZIP
            </a>
            <button
              type="button"
              onClick={() => setSamplesExpanded((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-borderc bg-card px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:text-ink-primary"
            >
              {samplesExpanded ? (
                <>
                  Hide <ChevronUp className="h-3.5 w-3.5" />
                </>
              ) : (
                <>
                  Show <ChevronDown className="h-3.5 w-3.5" />
                </>
              )}
            </button>
          </div>
        </div>

        {samplesExpanded && (
          <div className="mt-4">
            {samplesLoading ? (
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-24 animate-pulse rounded-xl bg-elevated" />
                ))}
              </div>
            ) : samples.length === 0 ? (
              <div className="rounded-xl border border-borderc bg-elevated/40 p-4 text-xs text-ink-secondary">
                Could not load sample catalog from <code className="text-brand">/api/samples/list</code>. Ensure the FastAPI backend is running.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {samples.map((ds) => {
                  const isSelected = datasetType === ds.dataset_name;
                  return (
                    <div
                      key={ds.dataset_name}
                      onClick={() => setDatasetType(ds.dataset_name)}
                      className={`cursor-pointer rounded-xl border p-3 transition-colors ${
                        isSelected
                          ? "border-brand bg-brand-soft/60"
                          : "border-borderc bg-elevated/40 hover:border-brand/50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-ink-primary">
                          {ds.upload_order}. {ds.dataset_name}
                        </span>
                        <span className="text-[11px] font-medium text-ink-secondary tabular-nums">
                          {ds.sample_exists
                            ? `${formatNumber(ds.sample_row_count)} rows`
                            : "Template only"}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-ink-secondary">
                        {ds.expected_columns.join(", ")}
                      </p>
                      <div
                        className="mt-2.5 flex items-center gap-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {ds.sample_exists && (
                          <a
                            href={getSampleDownloadUrl(ds.dataset_name, "sample")}
                            download
                            className="inline-flex items-center gap-1 rounded-md bg-card px-2 py-1 text-[11px] font-semibold text-brand ring-1 ring-inset ring-borderc hover:bg-elevated"
                          >
                            <Download className="h-3 w-3" />
                            Sample
                          </a>
                        )}
                        {ds.template_exists && (
                          <a
                            href={getSampleDownloadUrl(ds.dataset_name, "template")}
                            download
                            className="inline-flex items-center gap-1 rounded-md bg-card px-2 py-1 text-[11px] font-medium text-ink-secondary ring-1 ring-inset ring-borderc hover:text-ink-primary"
                          >
                            <Download className="h-3 w-3" />
                            Template
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Two-Column Upload & Validation Promise */}
      {isReadOnly && (
        <div className="flex items-start gap-2.5 rounded-xl border border-[#F4AD4E]/35 bg-[#F4AD4E]/10 px-4 py-3 text-xs text-[#F4AD4E]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Read-only <strong>Analyst</strong> account: you can download sample CSVs and
            inspect Data Quality, while CSV ingestion and batch rollback require{" "}
            <strong>Admin</strong>, <strong>Regional Manager</strong>, or{" "}
            <strong>Branch Manager</strong> permissions.
          </span>
        </div>
      )}
      {isBranchLocked && (
        <div className="flex items-start gap-2.5 rounded-xl border border-[#7565F6]/30 bg-[#7565F6]/10 px-4 py-3 text-xs text-ink-primary">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#7565F6]" />
          <span>
            Branch-scoped upload active: CSV rows uploaded here must belong exclusively
            to your assigned branch <strong>{lockedBranchId}</strong>.
          </span>
        </div>
      )}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left Card: 1. Select and upload */}
        <div className="insightx-card rounded-2xl p-6 lg:col-span-7">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-ink-primary">
              1. Select and upload
            </h2>
            {activeSampleMeta && activeSampleMeta.dependencies.length > 0 && (
              <span className="rounded-full bg-[#F4AD4E]/15 px-2.5 py-0.5 text-[11px] font-medium text-[#F4AD4E]">
                Requires: {activeSampleMeta.dependencies.join(", ")}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-ink-secondary">
            Choose the target MySQL table and upload a CSV file (chunked streaming supports 10,000+ rows).
          </p>

          <div className="mt-4 space-y-4">
            <div>
              <label
                htmlFor="dataset-type-select"
                className="block text-xs font-semibold text-ink-primary"
              >
                Target dataset
              </label>
              <select
                id="dataset-type-select"
                value={datasetType}
                onChange={(e) => {
                  setDatasetType(e.target.value);
                  setPreviewData(null);
                  setValidationData(null);
                  setImportResult(null);
                }}
                className="mt-1.5 w-full rounded-xl border border-borderc bg-elevated px-3.5 py-2.5 text-sm font-medium text-ink-primary focus:border-brand focus:outline-none"
              >
                {(samples.length > 0
                  ? samples.map((s) => s.dataset_name)
                  : [
                      "branches",
                      "products",
                      "sales",
                      "sale_items",
                      "inventory",
                      "wastage",
                      "complaints",
                      "replacements",
                    ]
                ).map((name) => (
                  <option key={name} value={name} className="bg-card text-ink-primary">
                    {name}
                  </option>
                ))}
              </select>
              {activeSampleMeta && (
                <div className="mt-1.5 text-[11px] text-ink-secondary">
                  Expected columns:{" "}
                  <span className="font-mono text-ink-primary">
                    {activeSampleMeta.expected_columns.join(", ")}
                  </span>
                </div>
              )}
            </div>

            {/* Drag and Drop Area */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setIsDragging(false);
                const dropped = e.dataTransfer.files?.[0] || null;
                handleFileSelected(dropped);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`cursor-pointer rounded-2xl border-2 border-dashed p-6 text-center transition-colors ${
                isDragging
                  ? "border-brand bg-brand-soft"
                  : "border-borderc bg-elevated/40 hover:border-brand/60"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={(e) => handleFileSelected(e.target.files?.[0] || null)}
              />
              <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-brand-soft text-brand">
                <UploadCloud className="h-5 w-5" />
              </div>
              {selectedFile ? (
                <div className="mt-3">
                  <div className="text-sm font-semibold text-ink-primary">
                    {selectedFile.name}
                  </div>
                  <div className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                    {formatBytes(selectedFile.size)} · Click or drop another CSV to replace
                  </div>
                </div>
              ) : (
                <div className="mt-3">
                  <div className="text-sm font-semibold text-ink-primary">
                    Drag & drop your CSV file here, or click to browse
                  </div>
                  <div className="mt-0.5 text-xs text-ink-secondary">
                    Supports UTF-8 CSVs up to 100 MB (~10,000+ rows processed in 2,000-row chunks)
                  </div>
                </div>
              )}
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-500">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <button
                type="button"
                disabled={!selectedFile || busyStep !== null}
                onClick={handlePreviewAndValidate}
                className="inline-flex items-center gap-2 rounded-xl bg-[#7565F6] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busyStep === "preview" || busyStep === "validate" ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Sparkles className="h-4 w-4" />
                )}
                {busyStep === "preview"
                  ? "Parsing CSV..."
                  : busyStep === "validate"
                    ? "Running validation..."
                    : "Preview and validate"}
              </button>

              <Link
                to="/quality"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand hover:underline"
              >
                View batch history & quality log
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>

        {/* Right Card: Validation promise */}
        <div className="insightx-card flex flex-col justify-between rounded-2xl p-6 lg:col-span-5">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#27B78A]/15 text-[#27B78A]">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Validation promise
                </h2>
                <p className="text-xs text-ink-secondary">
                  Zero silent mutations · Full batch lineage
                </p>
              </div>
            </div>

            <ul className="mt-5 space-y-3.5 text-xs">
              {[
                {
                  title: "Records are never silently dropped",
                  desc: "Every missing field, invalid date, type mismatch, duplicate, and foreign-key error is surfaced before import.",
                },
                {
                  title: "Original rows stay attached to the batch",
                  desc: "Both raw CSV payloads and cleaned records are stored in upload_batch_records for complete auditability.",
                },
                {
                  title: "Only confirmed records enter analytics",
                  desc: "You review proposed normalizations and toggle exact cleaning rules before any row reaches MySQL.",
                },
                {
                  title: "Atomic transactions & safe rollback",
                  desc: "Imports commit in a single transaction and can be rolled back cleanly by batch ID without touching other data.",
                },
              ].map((item) => (
                <li key={item.title} className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#27B78A]" />
                  <div>
                    <div className="font-semibold text-ink-primary">{item.title}</div>
                    <div className="mt-0.5 text-ink-secondary">{item.desc}</div>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 rounded-xl border border-borderc bg-elevated/60 p-3.5 text-[11px] text-ink-secondary">
            <span className="font-semibold text-ink-primary">Tip:</span> Upload parent
            tables (<code className="text-brand">branches</code>,{" "}
            <code className="text-brand">products</code>) before transactional tables (
            <code className="text-brand">sales</code>,{" "}
            <code className="text-brand">sale_items</code>) so foreign-key checks pass cleanly.
          </div>
        </div>
      </section>

      {/* Step 2: Interactive Preview & Column Mapping */}
      {previewData && (
        <section className="insightx-card rounded-2xl p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-ink-primary">
                2. CSV preview & column mapping
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                {previewData.filename} · {formatNumber(previewData.total_rows)} data rows ·{" "}
                {previewData.headers.length} columns detected
              </p>
            </div>
            <button
              type="button"
              disabled={busyStep !== null}
              onClick={handleRevalidateMapping}
              className="inline-flex items-center gap-1.5 rounded-lg border border-borderc bg-elevated px-3 py-1.5 text-xs font-semibold text-ink-primary hover:bg-card disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 text-brand ${
                  busyStep === "validate" ? "animate-spin" : ""
                }`}
              />
              Re-validate mapping
            </button>
          </div>

          {/* Column Mapping Grid */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {previewData.headers.map((header) => (
              <div
                key={header}
                className="flex items-center justify-between gap-2 rounded-xl border border-borderc bg-elevated/40 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold text-ink-primary">{header}</div>
                  <div className="text-[10px] uppercase tracking-wider text-ink-secondary">
                    {previewData.inferred_types[header] || "string"}
                  </div>
                </div>
                <select
                  value={columnMapping[header] || ""}
                  onChange={(e) => {
                    const val = e.target.value;
                    setColumnMapping((prev) => {
                      const next = { ...prev };
                      if (!val) {
                        delete next[header];
                      } else {
                        next[header] = val;
                      }
                      return next;
                    });
                  }}
                  className="max-w-[155px] rounded-lg border border-borderc bg-card px-2 py-1 text-xs font-medium text-ink-primary focus:border-brand focus:outline-none"
                >
                  <option value="">-- ignore --</option>
                  {previewData.expected_columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>

          {/* Sample Rows Table */}
          {previewData.sample_rows.length > 0 && (
            <div className="overflow-x-auto rounded-xl border border-borderc">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  <tr>
                    {previewData.headers.map((h) => (
                      <th key={h} className="whitespace-nowrap px-3 py-2.5">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderc/70">
                  {previewData.sample_rows.slice(0, 5).map((row, idx) => (
                    <tr key={idx} className="hover:bg-elevated/40">
                      {previewData.headers.map((h) => (
                        <td
                          key={h}
                          className="max-w-[180px] truncate whitespace-nowrap px-3 py-2 text-ink-primary tabular-nums"
                        >
                          {String(row[h] ?? "") || (
                            <span className="italic text-ink-secondary">empty</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Step 3: Data Quality Report & Cleaning Approval */}
      {validationData && (
        <section className="insightx-card rounded-2xl p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-ink-primary">
                3. Data quality report & cleaning approval
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Review detected issues, outliers, and toggle proposed cleaning actions before importing into MySQL.
              </p>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                validationData.is_schema_valid
                  ? "bg-[#27B78A]/15 text-[#27B78A]"
                  : "bg-rose-500/15 text-rose-500"
              }`}
            >
              {validationData.is_schema_valid
                ? "Schema valid"
                : `Missing required: ${validationData.missing_required_columns.join(", ")}`}
            </span>
          </div>

          {/* 6 Quality Summary Tiles */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { label: "Total rows", val: validationData.total_rows, color: "text-ink-primary" },
              { label: "Clean rows", val: validationData.valid_rows, color: "text-[#27B78A]" },
              { label: "Cleanable", val: validationData.cleanable_rows, color: "text-[#55A6F6]" },
              { label: "Duplicates", val: validationData.duplicate_rows, color: "text-[#F4AD4E]" },
              { label: "Invalid / FK", val: validationData.invalid_rows, color: "text-rose-500" },
              { label: "Flagged outliers", val: validationData.outlier_count, color: "text-brand" },
            ].map((stat) => (
              <div
                key={stat.label}
                className="rounded-xl border border-borderc bg-elevated/50 p-3"
              >
                <div className="text-[11px] font-medium text-ink-secondary">
                  {stat.label}
                </div>
                <div className={`mt-1 text-xl font-bold tabular-nums ${stat.color}`}>
                  {formatNumber(stat.val)}
                </div>
              </div>
            ))}
          </div>

          {/* Issue Breakdown + Proposed Cleaning Actions */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Cleaning Rules Checkboxes */}
            <div className="rounded-xl border border-borderc bg-elevated/30 p-4 space-y-3">
              <div className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                Approved cleaning actions
              </div>
              {(
                [
                  ["trim_whitespace", "Trim leading & trailing whitespace"],
                  ["normalize_casing", "Normalize inconsistent category & enum casing"],
                  ["parse_flexible_dates", "Convert non-ISO dates (DD-MM-YYYY) to ISO-8601"],
                  ["strip_currency_symbols", "Strip currency symbols (₹, commas) from numbers"],
                  ["recalculate_derived_totals", "Recalculate derived totals (net_revenue, cogs)"],
                  ["skip_duplicates", "Skip duplicate primary/unique keys (log in audit)"],
                  ["reject_invalid_rows", "Quarantine unrecoverable rows & import valid rows"],
                ] as Array<[keyof CleaningRules, string]>
              ).map(([ruleKey, label]) => {
                const proposed = validationData.proposed_cleaning_actions.find(
                  (a) => a.rule_key === ruleKey
                );
                return (
                  <label
                    key={ruleKey}
                    className="flex cursor-pointer items-start justify-between gap-3 rounded-lg border border-borderc/80 bg-card px-3 py-2.5 text-xs"
                  >
                    <div className="flex items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={cleaningRules[ruleKey]}
                        onChange={() => toggleRule(ruleKey)}
                        className="mt-0.5 h-4 w-4 rounded border-borderc text-brand focus:ring-brand"
                      />
                      <div>
                        <div className="font-semibold text-ink-primary">{label}</div>
                        {proposed && proposed.sample_examples.length > 0 && (
                          <div className="mt-0.5 text-[11px] text-ink-secondary">
                            e.g. {proposed.sample_examples[0]}
                          </div>
                        )}
                      </div>
                    </div>
                    {proposed && (
                      <span className="shrink-0 rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-semibold text-brand tabular-nums">
                        {formatNumber(proposed.affected_rows)} rows
                      </span>
                    )}
                  </label>
                );
              })}
            </div>

            {/* Sample Issues & Outliers */}
            <div className="space-y-4">
              <div className="rounded-xl border border-borderc bg-elevated/30 p-4">
                <div className="mb-2.5 flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-ink-secondary">
                    Sample validation issues
                  </span>
                  <span className="text-[11px] text-ink-secondary tabular-nums">
                    Showing up to {validationData.sample_issues.length}
                  </span>
                </div>
                {validationData.sample_issues.length === 0 ? (
                  <div className="flex items-center gap-2 py-4 text-xs text-[#27B78A]">
                    <CheckCircle2 className="h-4 w-4" />
                    No blocking validation errors detected.
                  </div>
                ) : (
                  <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                    {validationData.sample_issues.slice(0, 25).map((iss, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-borderc bg-card px-3 py-2 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-rose-500">
                            Row {iss.row_number} · {iss.issue_type}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-ink-secondary">
                          {iss.message}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {validationData.sample_outliers.length > 0 && (
                <div className="rounded-xl border border-[#F4AD4E]/40 bg-[#F4AD4E]/10 p-4">
                  <div className="flex items-center gap-2 text-xs font-bold text-[#F4AD4E]">
                    <AlertTriangle className="h-4 w-4" />
                    Non-destructive statistical outliers flagged ({validationData.outlier_count})
                  </div>
                  <div className="mt-2 space-y-1 text-[11px] text-ink-secondary tabular-nums">
                    {validationData.sample_outliers.slice(0, 5).map((o, idx) => (
                      <div key={idx}>
                        Row {o.row_number} ({o.record_id || "—"}) ·{" "}
                        <span className="font-semibold text-ink-primary">{o.column}</span> ={" "}
                        {o.value} (normal range {o.lower_bound}–{o.upper_bound} via {o.method})
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-borderc pt-4">
            <div className="text-xs text-ink-secondary tabular-nums">
              Estimated rows to insert:{" "}
              <span className="font-bold text-ink-primary">
                {formatNumber(validationData.valid_rows + validationData.cleanable_rows)}
              </span>
            </div>
            <button
              type="button"
              disabled={!validationData.can_import_with_cleaning || busyStep !== null}
              onClick={handleApproveAndImport}
              className="inline-flex items-center gap-2 rounded-xl bg-[#27B78A] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busyStep === "import" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Database className="h-4 w-4" />
              )}
              {busyStep === "import"
                ? "Importing atomically..."
                : "Approve cleaning & import to MySQL"}
            </button>
          </div>
        </section>
      )}

      {/* Step 4: Atomic Import Summary */}
      {importResult && (
        <section className="insightx-card rounded-2xl border-[#27B78A]/40 p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#27B78A]/15 text-[#27B78A]">
                <CheckCircle2 className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Batch imported atomically
                </h2>
                <p className="mt-0.5 text-xs text-ink-secondary">
                  Batch ID:{" "}
                  <code className="rounded bg-elevated px-1.5 py-0.5 text-brand">
                    {importResult.batch_id}
                  </code>{" "}
                  · Status:{" "}
                  <span className="font-semibold text-ink-primary">
                    {importResult.status}
                  </span>
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Link
                to="/quality"
                className="rounded-lg border border-borderc bg-elevated px-3.5 py-2 text-xs font-semibold text-ink-primary hover:bg-card"
              >
                Inspect in Data quality
              </Link>
              <Link
                to="/overview"
                className="rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-white hover:opacity-90"
              >
                View Overview dashboard
              </Link>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 tabular-nums">
            <div className="rounded-xl bg-elevated/60 p-3">
              <div className="text-[11px] text-ink-secondary">Total rows</div>
              <div className="mt-1 text-lg font-bold text-ink-primary">
                {formatNumber(importResult.total_rows)}
              </div>
            </div>
            <div className="rounded-xl bg-elevated/60 p-3">
              <div className="text-[11px] text-ink-secondary">Inserted</div>
              <div className="mt-1 text-lg font-bold text-[#27B78A]">
                {formatNumber(importResult.inserted_rows)}
              </div>
            </div>
            <div className="rounded-xl bg-elevated/60 p-3">
              <div className="text-[11px] text-ink-secondary">Rejected</div>
              <div className="mt-1 text-lg font-bold text-rose-500">
                {formatNumber(importResult.rejected_rows)}
              </div>
            </div>
            <div className="rounded-xl bg-elevated/60 p-3">
              <div className="text-[11px] text-ink-secondary">Duplicates skipped</div>
              <div className="mt-1 text-lg font-bold text-[#F4AD4E]">
                {formatNumber(importResult.duplicate_rows)}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
