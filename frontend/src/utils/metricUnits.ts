import { formatCompactINR, formatINR, formatNumber, formatPercent } from "./format";

const CURRENCY_KEYS = new Set([
  "revenue",
  "net_revenue",
  "gross_amount",
  "net_amount",
  "cost_price",
  "selling_price",
  "unit_cost",
  "unit_price",
  "discount_amount",
  "cogs",
  "wastage_value",
  "replacement_value",
  "stock_value",
]);

const QUANTITY_KEYS = new Set([
  "quantity",
  "qty",
  "received_qty",
  "sold_qty",
  "wasted_qty",
  "quantity_wasted",
  "quantity_replaced",
  "opening_stock",
  "closing_stock",
  "reorder_level",
]);

const PERCENT_KEYS = new Set([
  "margin",
  "gross_margin_pct",
  "discount_pct",
  "tax_rate",
  "gst_rate",
  "cv_pct",
  "share_pct",
]);

const COUNT_KEYS = new Set([
  "frequency",
  "count",
  "records",
  "transactions",
  "complaints",
  "orders",
  "replacements",
  "n",
]);

const SHAPE_KEYS = new Set([
  "pearson",
  "pearson_r",
  "spearman",
  "spearman_rho",
  "skew",
  "skewness",
  "kurtosis",
]);

/**
 * Deterministic unit resolver when an explicit backend `unit` is absent.
 */
export function resolveMetricUnit(
  variableOrKey: string,
  explicitUnit?: string | null
): string {
  if (explicitUnit !== undefined && explicitUnit !== null && explicitUnit.trim() !== "") {
    return explicitUnit.trim();
  }
  const key = variableOrKey.trim().toLowerCase();

  if (CURRENCY_KEYS.has(key) || /(revenue|amount|price|cost|cogs|value)/.test(key)) {
    return "₹";
  }
  if (PERCENT_KEYS.has(key) || /(?:_pct|rate|margin)$/.test(key)) {
    return "%";
  }
  if (key === "resolution_hours" || key.endsWith("_hours")) {
    return "hours";
  }
  if (key === "shelf_life_days" || key.endsWith("_days")) {
    return "days";
  }
  if (key === "floor_area_sqft" || key === "area_sqft") {
    return "sq ft";
  }
  if (key === "total_items") {
    return "items";
  }
  if (QUANTITY_KEYS.has(key) || /qty|stock|quantity/.test(key)) {
    return "units";
  }
  if (COUNT_KEYS.has(key)) {
    return "records";
  }
  if (key === "covariance") {
    return "cov";
  }
  if (SHAPE_KEYS.has(key)) {
    return "dimensionless";
  }
  return "";
}

/**
 * Format a numeric value cleanly alongside its resolved measurement unit.
 */
export function formatMetricValue(
  value: number | null | undefined,
  variableOrKey: string,
  explicitUnit?: string | null,
  options: { precise?: boolean; compact?: boolean } = {}
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const unit = resolveMetricUnit(variableOrKey, explicitUnit);

  if (unit === "₹") {
    return options.compact
      ? formatCompactINR(value)
      : formatINR(value, options.precise ?? true);
  }
  if (unit === "%") {
    return formatPercent(value, 1);
  }
  if (unit === "dimensionless" || unit === "index / ratio" || unit === "") {
    if (SHAPE_KEYS.has(variableOrKey.toLowerCase())) {
      return value.toFixed(2);
    }
    return formatNumber(value);
  }

  const formattedNum = Number.isInteger(value)
    ? formatNumber(value)
    : new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);
  return `${formattedNum} ${unit}`;
}

/**
 * Compact axis tick formatter respecting currency, percent, and count/unit scales.
 */
export function formatAxisTick(
  value: number,
  variableOrKey: string,
  explicitUnit?: string | null
): string {
  if (!Number.isFinite(value)) return "0";
  const unit = resolveMetricUnit(variableOrKey, explicitUnit);
  if (unit === "₹") {
    return formatCompactINR(value);
  }
  if (unit === "%") {
    return `${value.toFixed(0)}%`;
  }
  return formatNumber(value);
}
