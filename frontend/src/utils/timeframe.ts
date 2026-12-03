import { TimeframeKey } from "../components/layout/TopBar";
import { RevenueTrendPoint } from "../types/analytics";

export function resolveAnchorEndDate(dailySeries: RevenueTrendPoint[]): string | null {
  if (!dailySeries.length) return null;
  const last = dailySeries[dailySeries.length - 1].period;
  return /^\d{4}-\d{2}-\d{2}$/.test(last) ? last : null;
}

export function computeDateWindow(
  timeframe: TimeframeKey,
  anchorEndDate: string | null
): { start_date?: string; end_date?: string; label: string } {
  if (timeframe === "all") {
    return { label: "All available dates" };
  }
  const endObj = anchorEndDate ? new Date(`${anchorEndDate}T00:00:00`) : new Date();
  const days = timeframe === "12m" ? 364 : timeframe === "90d" ? 89 : 29;
  const startObj = new Date(endObj);
  startObj.setDate(endObj.getDate() - days);
  const startIso = startObj.toISOString().slice(0, 10);
  const endIso = endObj.toISOString().slice(0, 10);
  return {
    start_date: startIso,
    end_date: endIso,
    label: `${startIso} → ${endIso}`,
  };
}
