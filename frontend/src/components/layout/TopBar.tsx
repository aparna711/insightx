import React from "react";
import { Calendar } from "lucide-react";
import { ThemeToggle } from "../common/ThemeToggle";

export type TimeframeKey = "12m" | "90d" | "30d" | "all";

export const TIMEFRAME_OPTIONS: Array<{ value: TimeframeKey; label: string }> = [
  { value: "12m", label: "Last 12 months" },
  { value: "90d", label: "Last 90 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "all", label: "All time" },
];

interface TopBarProps {
  pageTitle: string;
  timeframe: TimeframeKey;
  onTimeframeChange: (next: TimeframeKey) => void;
  resolvedDateLabel?: string | null;
  dataVerified?: boolean;
}

export const TopBar: React.FC<TopBarProps> = ({
  pageTitle,
  timeframe,
  onTimeframeChange,
  resolvedDateLabel,
  dataVerified = true,
}) => {
  return (
    <header className="sticky top-0 z-30 border-b border-borderc bg-card/95 backdrop-blur-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
        {/* Left: Breadcrumb + Page Title */}
        <div className="min-w-0">
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-secondary">
            INSIGHTX / WORKSPACE
          </div>
          <h1 className="truncate text-xl font-bold tracking-tight text-ink-primary">
            {pageTitle}
          </h1>
        </div>

        {/* Right: Timeframe selector, Verified badge, ThemeToggle, Profile */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Timeframe Selector */}
          <div className="flex items-center gap-1.5 rounded-lg border border-borderc bg-elevated px-2.5 py-1.5">
            <Calendar className="h-3.5 w-3.5 text-brand" />
            <select
              aria-label="Timeframe selector"
              value={timeframe}
              onChange={(e) => onTimeframeChange(e.target.value as TimeframeKey)}
              className="cursor-pointer bg-transparent text-xs font-medium text-ink-primary focus:outline-none"
            >
              {TIMEFRAME_OPTIONS.map((opt) => (
                <option
                  key={opt.value}
                  value={opt.value}
                  className="bg-card text-ink-primary"
                >
                  {opt.label}
                </option>
              ))}
            </select>
            {resolvedDateLabel && (
              <span className="hidden border-l border-borderc pl-2 text-[11px] text-ink-secondary sm:inline tabular-nums">
                {resolvedDateLabel}
              </span>
            )}
          </div>

          {/* Verified Data Badge */}
          <div
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
              dataVerified
                ? "bg-[#27B78A]/12 text-[#27B78A]"
                : "bg-[#F4AD4E]/15 text-[#F4AD4E]"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                dataVerified ? "bg-[#27B78A]" : "bg-[#F4AD4E]"
              }`}
            />
            <span>{dataVerified ? "Verified data" : "Awaiting data"}</span>
          </div>

          <ThemeToggle />

          {/* User Profile Avatar */}
          <div
            title="InsightX Analyst"
            className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-soft text-xs font-semibold text-brand ring-1 ring-inset ring-brand/30"
          >
            IX
          </div>
        </div>
      </div>
    </header>
  );
};
