import React from "react";
import { ArrowDownRight, ArrowUpRight, LucideIcon } from "lucide-react";

interface KpiCardProps {
  title: string;
  value: string;
  caption: string;
  Icon: LucideIcon;
  deltaPct?: number | null;
  invertDeltaColor?: boolean;
}

export const KpiCard: React.FC<KpiCardProps> = ({
  title,
  value,
  caption,
  Icon,
  deltaPct,
  invertDeltaColor = false,
}) => {
  const hasDelta = deltaPct !== undefined && deltaPct !== null;
  const isPositive = hasDelta && deltaPct > 0;
  const isNegative = hasDelta && deltaPct < 0;
  const isFavorable = invertDeltaColor ? isNegative : isPositive;
  const isUnfavorable = invertDeltaColor ? isPositive : isNegative;

  return (
    <div className="insightx-card flex flex-col justify-between rounded-2xl p-4">
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium text-ink-secondary">{title}</span>
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
          <Icon className="h-4 w-4" />
        </div>
      </div>

      <div className="mt-3 flex items-baseline justify-between gap-2">
        <div className="text-2xl font-bold tracking-tight text-ink-primary tabular-nums">
          {value}
        </div>
        {hasDelta && (
          <span
            className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
              isFavorable
                ? "bg-[#27B78A]/12 text-[#27B78A]"
                : isUnfavorable
                  ? "bg-rose-500/12 text-rose-500"
                  : "bg-elevated text-ink-secondary"
            }`}
          >
            {isPositive ? (
              <ArrowUpRight className="h-3 w-3" />
            ) : isNegative ? (
              <ArrowDownRight className="h-3 w-3" />
            ) : null}
            {deltaPct > 0 ? `+${deltaPct.toFixed(1)}%` : `${deltaPct.toFixed(1)}%`}
          </span>
        )}
      </div>

      <div className="mt-2 truncate text-[11px] text-ink-secondary">{caption}</div>
    </div>
  );
};
