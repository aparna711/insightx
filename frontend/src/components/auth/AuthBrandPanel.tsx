import React from "react";
import { BarChart3, Lock, ShieldCheck, Sparkles, Store } from "lucide-react";

const HIGHLIGHTS = [
  {
    Icon: Lock,
    title: "Branch-Level RBAC",
    desc: "Strict server-side data isolation for Branch Managers, Regional scoping, and Read-Only Analysts.",
  },
  {
    Icon: BarChart3,
    title: "Verified Retail KPIs (INR ₹)",
    desc: "Net Revenue, COGS, Gross Profit, and non-double-counted Operational Loss across all stores.",
  },
  {
    Icon: ShieldCheck,
    title: "Auditable CSV Pipeline",
    desc: "Row-level validation, data quality reports, and atomic batch rollback.",
  },
  {
    Icon: Sparkles,
    title: "Grounded Gemini AI Analyst",
    desc: "Allowlisted SQLAlchemy queries with zero fabricated numbers.",
  },
];

export const AuthBrandPanel: React.FC = () => {
  return (
    <aside className="relative flex flex-col justify-between bg-[#10172A] px-8 py-10 text-slate-200 lg:w-[46%] lg:px-12 lg:py-12">
      {/* Subtle ambient accent */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-24 -top-24 h-72 w-72 rounded-full bg-[#7565F6]/15 blur-3xl" />
        <div className="absolute -bottom-24 right-0 h-72 w-72 rounded-full bg-[#55A6F6]/10 blur-3xl" />
      </div>

      <div className="relative z-10">
        {/* Brand Logo */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#7565F6] to-[#55A6F6] text-white shadow-lg">
            <span className="text-sm font-bold tracking-tight">IX</span>
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight text-white">
              InsightX
            </div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
              BUSINESS INTELLIGENCE
            </div>
          </div>
        </div>

        {/* Hero Copy */}
        <div className="mt-10">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-700/80 bg-slate-900/80 px-3 py-1 text-xs font-medium text-slate-300">
            <Store className="h-3.5 w-3.5 text-[#9185FF]" />
            <span>Indian Supermarket Decision Support</span>
          </div>
          <h1 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Turn business data into clarity
          </h1>
          <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-400">
            Executive analytics, SciPy hypothesis testing, and grounded AI insights
            with branch-scoped role-based access control.
          </p>
        </div>

        {/* Feature List */}
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
          {HIGHLIGHTS.map(({ Icon, title, desc }) => (
            <div
              key={title}
              className="flex items-start gap-3 rounded-xl border border-slate-800/90 bg-slate-900/50 p-3.5"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#7565F6]/20 text-[#9185FF]">
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white">{title}</div>
                <div className="mt-0.5 text-xs leading-relaxed text-slate-400">
                  {desc}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Footer */}
      <div className="relative z-10 mt-10 flex items-center justify-between border-t border-slate-800/80 pt-5 text-xs text-slate-400">
        <span>Mumbai · Pune · Delhi · Bengaluru</span>
        <span className="font-medium text-slate-300">INR (₹)</span>
      </div>
    </aside>
  );
};
