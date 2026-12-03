import React from "react";
import { NavLink } from "react-router-dom";
import {
  BarChart3,
  FlaskConical,
  LayoutDashboard,
  Lock,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Sigma,
  Sparkles,
  Store,
  Table2,
  UploadCloud,
} from "lucide-react";
import { useAuth } from "../../contexts/AuthContext";

export interface NavItemConfig {
  label: string;
  to: string;
  Icon: React.ComponentType<{ className?: string }>;
}

export interface NavGroupConfig {
  title: string;
  items: NavItemConfig[];
}

export const NAV_GROUPS: NavGroupConfig[] = [
  {
    title: "CORE ANALYTICS",
    items: [
      { label: "Overview", to: "/overview", Icon: LayoutDashboard },
      { label: "Visualizations", to: "/visualizations", Icon: BarChart3 },
    ],
  },
  {
    title: "DATA PIPELINE",
    items: [
      { label: "Data upload", to: "/upload", Icon: UploadCloud },
      { label: "Data quality", to: "/quality", Icon: ShieldCheck },
      { label: "Data explorer", to: "/explorer", Icon: Table2 },
    ],
  },
  {
    title: "ADVANCED INTELLIGENCE",
    items: [
      { label: "Statistical analysis", to: "/statistics", Icon: Sigma },
      {
        label: "Hypothesis testing",
        to: "/hypothesis-testing",
        Icon: FlaskConical,
      },
      { label: "AI data analyst", to: "/ai-analyst", Icon: Sparkles },
      { label: "Ask your data", to: "/ask-your-data", Icon: MessageSquareText },
    ],
  },
];

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  collapsed,
  onToggleCollapse,
}) => {
  const { user, isBranchLocked } = useAuth();

  const workspaceTitle = isBranchLocked
    ? user?.assigned_branch_name || `Branch ${user?.assigned_branch_id}`
    : user?.role === "regional_manager" && user.branch_scope.assigned_region
      ? `${user.branch_scope.assigned_region} Region`
      : "Supermarket Ops";

  const workspaceSubtitle = isBranchLocked
    ? `Locked: ${user?.assigned_branch_id} • INR (₹)`
    : user?.branch_scope.read_only
      ? "Read-Only • INR (₹)"
      : "India Retail • INR (₹)";

  return (
    <aside
      style={{ width: collapsed ? 72 : 256 }}
      className="sticky top-0 flex h-screen shrink-0 flex-col bg-[#10172A] text-slate-200 border-r border-slate-800/80 select-none"
    >
      {/* Brand Header */}
      <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-3.5">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#7565F6] to-[#55A6F6] text-white shadow-md">
            <span className="text-sm font-bold tracking-tight">IX</span>
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-base font-bold tracking-tight text-white">
                InsightX
              </div>
              <div className="truncate text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                BUSINESS INTELLIGENCE
              </div>
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <PanelLeftClose className="h-4 w-4" />
          )}
        </button>
      </div>

      {/* Workspace Pill */}
      <div className="px-3 pt-4 pb-2">
        <div
          className={`flex items-center rounded-xl border border-slate-800 bg-slate-900/80 px-2.5 py-2 ${
            collapsed ? "justify-center" : "gap-2.5"
          }`}
          title="Supermarket Workspace"
        >
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#7565F6]/20 text-[#9185FF]">
            {isBranchLocked ? (
              <Lock className="h-4 w-4 text-[#F4AD4E]" />
            ) : (
              <Store className="h-4 w-4" />
            )}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-1.5">
                <span className="truncate text-xs font-semibold text-white">
                  {workspaceTitle}
                </span>
                <span
                  className={`h-2 w-2 shrink-0 rounded-full ${
                    isBranchLocked ? "bg-[#F4AD4E]" : "bg-[#27B78A]"
                  }`}
                />
              </div>
              <div className="truncate text-[11px] text-slate-400">
                {workspaceSubtitle}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Navigation Groups */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-3">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            {!collapsed && (
              <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                {group.title}
              </div>
            )}
            <ul className="space-y-0.5">
              {group.items.map(({ label, to, Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    title={collapsed ? label : undefined}
                    className={({ isActive }) =>
                      `group flex items-center rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors ${
                        collapsed ? "justify-center" : "gap-2.5"
                      } ${
                        isActive
                          ? "bg-[#7565F6]/18 text-white ring-1 ring-inset ring-[#7565F6]/40"
                          : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          className={`h-4 w-4 shrink-0 ${
                            isActive
                              ? "text-[#9185FF]"
                              : "text-slate-400 group-hover:text-slate-200"
                          }`}
                        />
                        {!collapsed && <span className="truncate">{label}</span>}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      {/* Footer Tagline */}
      {!collapsed && (
        <div className="border-t border-slate-800/80 px-4 py-3 text-[11px] text-slate-400">
          Turn business data into clarity
        </div>
      )}
    </aside>
  );
};
