import React, { useMemo, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { NAV_GROUPS, Sidebar } from "./Sidebar";
import { TimeframeKey, TopBar } from "./TopBar";

export interface AppShellOutletContext {
  timeframe: TimeframeKey;
  setResolvedDateLabel: (label: string | null) => void;
  setDataVerified: (verified: boolean) => void;
}

export const AppShell: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [timeframe, setTimeframe] = useState<TimeframeKey>("12m");
  const [resolvedDateLabel, setResolvedDateLabel] = useState<string | null>(null);
  const [dataVerified, setDataVerified] = useState<boolean>(true);
  const location = useLocation();

  const pageTitle = useMemo(() => {
    for (const group of NAV_GROUPS) {
      const match = group.items.find((item) => item.to === location.pathname);
      if (match) return match.label;
    }
    return "Overview";
  }, [location.pathname]);

  const outletContext = useMemo<AppShellOutletContext>(
    () => ({
      timeframe,
      setResolvedDateLabel,
      setDataVerified,
    }),
    [timeframe]
  );

  return (
    <div className="flex min-h-screen bg-canvas text-ink-primary">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          pageTitle={pageTitle}
          timeframe={timeframe}
          onTimeframeChange={setTimeframe}
          resolvedDateLabel={resolvedDateLabel}
          dataVerified={dataVerified}
        />
        <main className="flex-1 p-6">
          <Outlet context={outletContext} />
        </main>
      </div>
    </div>
  );
};
