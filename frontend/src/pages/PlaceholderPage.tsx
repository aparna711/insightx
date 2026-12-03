import React from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Layers } from "lucide-react";

interface PlaceholderPageProps {
  title: string;
  section: string;
  description: string;
}

export const PlaceholderPage: React.FC<PlaceholderPageProps> = ({
  title,
  section,
  description,
}) => {
  return (
    <div className="mx-auto max-w-3xl py-10">
      <div className="insightx-card rounded-2xl p-8 text-center">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-soft text-brand">
          <Layers className="h-6 w-6" />
        </div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-secondary">
          {section}
        </div>
        <h2 className="mt-1 text-2xl font-bold text-ink-primary">{title}</h2>
        <p className="mx-auto mt-2 max-w-xl text-sm text-ink-secondary">
          {description}
        </p>
        <div className="mt-6">
          <Link
            to="/overview"
            className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:opacity-90"
          >
            <ArrowLeft className="h-4 w-4" />
            Return to Overview
          </Link>
        </div>
      </div>
    </div>
  );
};
