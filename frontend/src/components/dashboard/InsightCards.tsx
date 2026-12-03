import type { DashboardKpiItem } from "@/lib/types";
import { Lightbulb } from "lucide-react";
import { humanizeDates } from "@/lib/format";
import { describeInsights } from "./insights";

export default function InsightCards({ kpis }: { kpis: DashboardKpiItem[] }) {
  const insights = describeInsights(kpis);

  // Nothing to say is said by saying nothing: the caller hides the card when there are no insights.
  if (insights.length === 0) return null;

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {insights.map((text, i) => (
        <div key={i} className="dash-tile flex items-start gap-2.5 p-3.5 text-sm dash-muted">
          <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-[var(--primary)]" />
          <span>{humanizeDates(text)}</span>
        </div>
      ))}
    </div>
  );
}
