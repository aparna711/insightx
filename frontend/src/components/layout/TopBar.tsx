import React from "react";
import { useNavigate } from "react-router-dom";
import { Calendar, Lock, LogOut, Shield } from "lucide-react";
import { useAuth } from "../../contexts/AuthContext";
import { UserRole } from "../../types/auth";
import { ThemeToggle } from "../common/ThemeToggle";

export type TimeframeKey = "12m" | "90d" | "30d" | "all";

export const TIMEFRAME_OPTIONS: Array<{ value: TimeframeKey; label: string }> = [
  { value: "12m", label: "Last 12 months" },
  { value: "90d", label: "Last 90 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "all", label: "All time" },
];

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  regional_manager: "Regional Manager",
  branch_manager: "Branch Manager",
  analyst: "Analyst",
};

const ROLE_BADGE_STYLES: Record<UserRole, string> = {
  admin: "bg-[#7565F6]/15 text-[#7565F6] dark:text-[#9185FF]",
  regional_manager: "bg-[#55A6F6]/15 text-[#55A6F6]",
  branch_manager: "bg-[#F4AD4E]/15 text-[#F4AD4E]",
  analyst: "bg-[#27B78A]/15 text-[#27B78A]",
};

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "IX";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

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
  const { user, isBranchLocked, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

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

        {/* Right: Timeframe, Verified badge, Scope indicator, ThemeToggle, User & Logout */}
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
            <span className="hidden md:inline">
              {dataVerified ? "Verified data" : "Awaiting data"}
            </span>
          </div>

          {/* Locked Branch / Region / Read-Only Indicator */}
          {user && isBranchLocked && (
            <div
              title={`Strictly locked to ${user.assigned_branch_name || user.assigned_branch_id}`}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#F4AD4E]/35 bg-[#F4AD4E]/12 px-2.5 py-1 text-xs font-semibold text-[#F4AD4E]"
            >
              <Lock className="h-3 w-3" />
              <span>
                Branch: {user.assigned_branch_id}
              </span>
            </div>
          )}

          {user &&
            user.role === "regional_manager" &&
            user.branch_scope.assigned_region && (
              <div
                title={`Scoped to ${user.branch_scope.assigned_region} region`}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#55A6F6]/35 bg-[#55A6F6]/12 px-2.5 py-1 text-xs font-semibold text-[#55A6F6]"
              >
                <Shield className="h-3 w-3" />
                <span>Region: {user.branch_scope.assigned_region}</span>
              </div>
            )}

          <ThemeToggle />

          {/* Logged-in User Identity + Role Badge + Logout */}
          {user && (
            <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-2.5 py-1">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-soft text-[11px] font-bold text-brand ring-1 ring-inset ring-brand/30">
                {getInitials(user.full_name)}
              </div>
              <div className="hidden min-w-0 sm:block">
                <div className="max-w-[140px] truncate text-xs font-semibold text-ink-primary">
                  {user.full_name}
                </div>
                <div className="flex items-center gap-1">
                  <span
                    className={`inline-flex rounded px-1.5 py-0.2 text-[10px] font-semibold ${
                      ROLE_BADGE_STYLES[user.role]
                    }`}
                  >
                    {ROLE_LABELS[user.role]}
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                aria-label="Log out"
                title="Log out"
                className="ml-1 inline-flex items-center gap-1 rounded-lg border border-borderc bg-card px-2 py-1 text-xs font-medium text-ink-secondary hover:border-rose-500/40 hover:text-rose-500"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden lg:inline">Logout</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
