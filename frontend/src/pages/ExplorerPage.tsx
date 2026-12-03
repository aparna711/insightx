import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  Loader2,
  Search,
  Table2,
  X,
} from "lucide-react";
import {
  fetchBranchPerformance,
  fetchCategoryPerformance,
  fetchExplorerRecords,
  fetchRevenueTrend,
} from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { TimeframeKey } from "../components/layout/TopBar";
import { useAuth } from "../contexts/AuthContext";
import {
  BranchPerformanceItem,
  ExplorerColumnMeta,
  ExplorerDatasetName,
  ExplorerResponse,
  RevenueTrendPoint,
} from "../types/analytics";
import { downloadCsvFile, formatINR, formatNumber } from "../utils/format";

const DATASETS: Array<{ value: ExplorerDatasetName; label: string }> = [
  { value: "sale_items", label: "Sale Items" },
  { value: "sales", label: "Sales" },
  { value: "branches", label: "Branches" },
  { value: "products", label: "Products" },
  { value: "inventory", label: "Inventory" },
  { value: "wastage", label: "Wastage" },
  { value: "complaints", label: "Complaints" },
  { value: "replacements", label: "Replacements" },
];

function computeWindow(timeframe: TimeframeKey, anchorEnd: string | null) {
  if (timeframe === "all") return {};
  const endObj = anchorEnd ? new Date(`${anchorEnd}T00:00:00`) : new Date();
  const days = timeframe === "12m" ? 364 : timeframe === "90d" ? 89 : 29;
  const startObj = new Date(endObj);
  startObj.setDate(endObj.getDate() - days);
  return {
    start_date: startObj.toISOString().slice(0, 10),
    end_date: endObj.toISOString().slice(0, 10),
  };
}

function getLatestDate(series: RevenueTrendPoint[]): string | null {
  if (!series.length) return null;
  const last = series[series.length - 1].period;
  return /^\d{4}-\d{2}-\d{2}$/.test(last) ? last : null;
}

export const ExplorerPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { isBranchLocked, lockedBranchId } = useAuth();

  const [dataset, setDataset] = useState<ExplorerDatasetName>("sale_items");
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [branchId, setBranchId] = useState<string>(() => lockedBranchId || "");

  useEffect(() => {
    if (isBranchLocked && lockedBranchId && branchId !== lockedBranchId) {
      setBranchId(lockedBranchId);
    }
  }, [isBranchLocked, lockedBranchId, branchId]);
  const [category, setCategory] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(25);

  const [anchorEnd, setAnchorEnd] = useState<string | null>(null);
  const [anchorReady, setAnchorReady] = useState<boolean>(false);
  const [branches, setBranches] = useState<BranchPerformanceItem[]>([]);
  const [categories, setCategories] = useState<string[]>([]);

  const [data, setData] = useState<ExplorerResponse | null>(null);
  const [hiddenCols, setHiddenCols] = useState<Record<string, boolean>>({});
  const [showColMenu, setShowColMenu] = useState<boolean>(false);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Record<number, boolean>>({});
  const [drawerRow, setDrawerRow] = useState<Record<string, unknown> | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Debounce search query
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput);
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [trendRes, brRes, catRes] = await Promise.all([
          fetchRevenueTrend({}, "day"),
          fetchBranchPerformance({}),
          fetchCategoryPerformance({}),
        ]);
        if (!active) return;
        setAnchorEnd(getLatestDate(trendRes.series));
        setBranches(brRes.branches);
        setCategories(catRes.categories.map((c) => c.category));
      } catch {
        // Handled by main explorer loader
      } finally {
        if (active) setAnchorReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const dateWindow = useMemo(
    () => computeWindow(timeframe, anchorEnd),
    [timeframe, anchorEnd]
  );

  useEffect(() => {
    if (dateWindow.start_date && dateWindow.end_date) {
      setResolvedDateLabel(`${dateWindow.start_date} → ${dateWindow.end_date}`);
    } else {
      setResolvedDateLabel("All available dates");
    }
  }, [dateWindow.start_date, dateWindow.end_date, setResolvedDateLabel]);

  const loadExplorer = useCallback(async () => {
    if (!anchorReady) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchExplorerRecords({
        dataset,
        search: debouncedSearch || undefined,
        branch_id: branchId || undefined,
        category: category || undefined,
        start_date: dateWindow.start_date,
        end_date: dateWindow.end_date,
        sort_by: sortBy || undefined,
        sort_dir: sortDir,
        page,
        page_size: pageSize,
      });
      setData(res);
      setSelectedRowKeys({});
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [
    anchorReady,
    dataset,
    debouncedSearch,
    branchId,
    category,
    dateWindow.start_date,
    dateWindow.end_date,
    sortBy,
    sortDir,
    page,
    pageSize,
  ]);

  useEffect(() => {
    void loadExplorer();
  }, [loadExplorer]);

  const visibleColumns = useMemo<ExplorerColumnMeta[]>(() => {
    if (!data) return [];
    return data.columns.filter((col) => !hiddenCols[col.key]);
  }, [data, hiddenCols]);

  const handleSort = (colKey: string) => {
    if (sortBy === colKey || (!sortBy && data?.sort_by === colKey)) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(colKey);
      setSortDir("desc");
    }
    setPage(1);
  };

  const formatCell = (col: ExplorerColumnMeta, val: unknown): React.ReactNode => {
    if (val === null || val === undefined || val === "") {
      return <span className="italic text-ink-secondary">—</span>;
    }
    if (col.data_type === "currency") {
      return <span className="font-semibold tabular-nums">{formatINR(Number(val), true)}</span>;
    }
    if (col.data_type === "number") {
      return <span className="tabular-nums">{formatNumber(Number(val))}</span>;
    }
    if (col.data_type === "boolean") {
      const truthy = Boolean(val);
      return (
        <span
          className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ${
            truthy
              ? "bg-[#27B78A]/15 text-[#27B78A]"
              : "bg-elevated text-ink-secondary"
          }`}
        >
          {truthy ? "Yes" : "No"}
        </span>
      );
    }
    return String(val);
  };

  const selectedCount = Object.values(selectedRowKeys).filter(Boolean).length;

  const handleExport = () => {
    if (!data) return;
    const cols = visibleColumns.length > 0 ? visibleColumns : data.columns;
    const rowsToExport =
      selectedCount > 0
        ? data.rows.filter((_, idx) => selectedRowKeys[idx])
        : data.rows;
    downloadCsvFile(
      `insightx_${dataset}_page${data.page}.csv`,
      cols.map((c) => c.key),
      rowsToExport.map((row) => cols.map((c) => String(row[c.key] ?? "")))
    );
  };

  return (
    <div className="space-y-5">
      {/* Dataset Switcher Tabs */}
      <div className="flex flex-wrap items-center gap-1.5">
        {DATASETS.map((ds) => {
          const active = dataset === ds.value;
          return (
            <button
              key={ds.value}
              type="button"
              onClick={() => {
                setDataset(ds.value);
                setSortBy("");
                setHiddenCols({});
                setPage(1);
                setDrawerRow(null);
              }}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${
                active
                  ? "bg-[#7565F6] text-white shadow-sm"
                  : "border border-borderc bg-card text-ink-secondary hover:text-ink-primary"
              }`}
            >
              {ds.label}
            </button>
          );
        })}
      </div>

      {/* Controls Bar: Search, Filters, Column Visibility, Export */}
      <div className="insightx-card rounded-2xl p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-1 flex-wrap items-center gap-2.5">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder={`Search ${dataset}...`}
                className="w-full rounded-xl border border-borderc bg-elevated py-2 pl-9 pr-3 text-xs text-ink-primary placeholder:text-ink-secondary focus:border-brand focus:outline-none"
              />
            </div>

            <select
              aria-label="Filter by branch"
              value={branchId}
              disabled={isBranchLocked}
              onChange={(e) => {
                setBranchId(e.target.value);
                setPage(1);
              }}
              className="rounded-xl border border-borderc bg-elevated px-3 py-2 text-xs font-medium text-ink-primary focus:border-brand focus:outline-none disabled:cursor-not-allowed disabled:opacity-80"
            >
              {!isBranchLocked && <option value="">All branches</option>}
              {branches.map((b) => (
                <option key={b.branch_id} value={b.branch_id}>
                  {b.branch_name}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by category"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
              className="rounded-xl border border-borderc bg-elevated px-3 py-2 text-xs font-medium text-ink-primary focus:border-brand focus:outline-none"
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div className="relative flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowColMenu((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-borderc bg-elevated px-3 py-2 text-xs font-semibold text-ink-primary hover:bg-card"
            >
              <Columns3 className="h-3.5 w-3.5 text-brand" />
              Columns
            </button>

            {showColMenu && data && (
              <div className="insightx-card absolute right-0 top-11 z-40 w-56 rounded-xl p-3 shadow-xl">
                <div className="mb-2 flex items-center justify-between text-[11px] font-bold uppercase text-ink-secondary">
                  <span>Visible columns</span>
                  <button
                    type="button"
                    onClick={() => setShowColMenu(false)}
                    className="text-ink-secondary hover:text-ink-primary"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="max-h-60 space-y-1.5 overflow-y-auto">
                  {data.columns.map((col) => (
                    <label
                      key={col.key}
                      className="flex cursor-pointer items-center gap-2 text-xs text-ink-primary"
                    >
                      <input
                        type="checkbox"
                        checked={!hiddenCols[col.key]}
                        onChange={() =>
                          setHiddenCols((prev) => ({
                            ...prev,
                            [col.key]: !prev[col.key],
                          }))
                        }
                        className="h-3.5 w-3.5 rounded border-borderc text-brand"
                      />
                      <span>{col.label}</span>
                    </label>
                  ))}
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={handleExport}
              disabled={!data || data.rows.length === 0}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#7565F6] px-3.5 py-2 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {selectedCount > 0 ? `Export selected (${selectedCount})` : "Export CSV"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-500">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Data Table Card */}
      <div className="insightx-card rounded-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-borderc px-4 py-3 text-xs">
          <div className="flex items-center gap-2">
            <Table2 className="h-4 w-4 text-brand" />
            <span className="font-semibold text-ink-primary">
              {DATASETS.find((d) => d.value === dataset)?.label}
            </span>
            {data && (
              <span className="text-ink-secondary tabular-nums">
                · {formatNumber(data.total)} matching rows
              </span>
            )}
          </div>
          {loading && (
            <span className="inline-flex items-center gap-1.5 text-ink-secondary">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-brand" />
              Loading...
            </span>
          )}
        </div>

        <div className="overflow-x-auto">
          {!data && loading ? (
            <div className="p-8 text-center text-xs text-ink-secondary">
              Loading records from MySQL...
            </div>
          ) : !data || data.rows.length === 0 ? (
            <div className="p-12 text-center text-xs text-ink-secondary">
              No records match the current filters.
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderc bg-elevated text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                <tr>
                  <th className="w-10 px-3 py-2.5">
                    <input
                      type="checkbox"
                      aria-label="Select all rows on page"
                      checked={
                        data.rows.length > 0 &&
                        data.rows.every((_, idx) => selectedRowKeys[idx])
                      }
                      onChange={(e) => {
                        const checked = e.target.checked;
                        const next: Record<number, boolean> = {};
                        if (checked) {
                          data.rows.forEach((_, idx) => {
                            next[idx] = true;
                          });
                        }
                        setSelectedRowKeys(next);
                      }}
                      className="h-3.5 w-3.5 rounded border-borderc text-brand"
                    />
                  </th>
                  {visibleColumns.map((col) => {
                    const activeSort = data.sort_by === col.key;
                    return (
                      <th key={col.key} className="whitespace-nowrap px-3 py-2.5">
                        <button
                          type="button"
                          onClick={() => handleSort(col.key)}
                          className="inline-flex items-center gap-1 font-semibold hover:text-ink-primary"
                        >
                          <span>{col.label}</span>
                          {activeSort &&
                            (data.sort_dir === "asc" ? (
                              <ArrowUp className="h-3 w-3 text-brand" />
                            ) : (
                              <ArrowDown className="h-3 w-3 text-brand" />
                            ))}
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-borderc/70">
                {data.rows.map((row, idx) => (
                  <tr
                    key={idx}
                    onClick={() => setDrawerRow(row)}
                    className="cursor-pointer hover:bg-elevated/50"
                  >
                    <td
                      className="px-3 py-2.5"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(selectedRowKeys[idx])}
                        onChange={(e) =>
                          setSelectedRowKeys((prev) => ({
                            ...prev,
                            [idx]: e.target.checked,
                          }))
                        }
                        className="h-3.5 w-3.5 rounded border-borderc text-brand"
                      />
                    </td>
                    {visibleColumns.map((col) => (
                      <td
                        key={col.key}
                        className="max-w-[220px] truncate whitespace-nowrap px-3 py-2.5 text-ink-primary"
                      >
                        {formatCell(col, row[col.key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Pagination Footer */}
        {data && data.total > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-borderc px-4 py-3 text-xs text-ink-secondary">
            <div className="flex items-center gap-2 tabular-nums">
              <span>Rows per page:</span>
              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="rounded-lg border border-borderc bg-elevated px-2 py-1 text-xs font-medium text-ink-primary focus:outline-none"
              >
                {[10, 25, 50, 100].map((sz) => (
                  <option key={sz} value={sz}>
                    {sz}
                  </option>
                ))}
              </select>
              <span>
                Page {data.page} of {data.total_pages}
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-borderc bg-elevated px-2.5 py-1.5 font-semibold text-ink-primary hover:bg-card disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-borderc bg-elevated px-2.5 py-1.5 font-semibold text-ink-primary hover:bg-card disabled:opacity-40"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Row Details Slide-Over Drawer */}
      {drawerRow && data && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/50 backdrop-blur-sm">
          <div className="insightx-card flex h-full w-full max-w-md flex-col border-l border-borderc">
            <div className="flex items-center justify-between border-b border-borderc px-5 py-4">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  Record inspector · {dataset}
                </div>
                <h3 className="text-base font-bold text-ink-primary">
                  Row details
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setDrawerRow(null)}
                className="rounded-lg p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 space-y-2.5 overflow-y-auto p-5">
              {data.columns.map((col) => (
                <div
                  key={col.key}
                  className="flex items-start justify-between gap-4 rounded-xl border border-borderc bg-elevated/40 px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-ink-secondary">{col.label}</span>
                  <span className="text-right font-semibold text-ink-primary break-all">
                    {formatCell(col, drawerRow[col.key])}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
