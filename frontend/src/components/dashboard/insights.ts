import type { DashboardKpiItem } from "@/lib/types";
import { deltaTone, kpiMeta, type DeltaTone } from "./kpiConfig";

export interface InsightItem {
  /** The sentence, as the server's labels and comparison period give it. */
  text: string;
  direction: "up" | "down";
  /** Good, bad or neutral for this metric (direction × polarity). */
  tone: DeltaTone;
}

function describeDelta(kpi: DashboardKpiItem): string | null {
  if (kpi.value === null || kpi.delta_pct === null || kpi.delta_direction === "flat" || !kpi.delta_direction) {
    return null;
  }
  const amount =
    kpi.unit === "percent"
      ? `${Math.abs(kpi.delta_pct).toFixed(1)} percentage points`
      : `${Math.abs(kpi.delta_pct).toFixed(1)}%`;
  // SRS FR7.8: a change within chance is said to be one, never presented as an improvement or a decline.
  if (kpi.delta_clear === false) {
    return `${kpi.label} moved ${kpi.delta_direction} by ${amount} ${kpi.comparison_label}, which is not a clear difference at these numbers of results.`;
  }
  const verb = kpi.delta_direction === "up" ? "improved" : "declined";
  return `${kpi.label} ${verb} by ${amount} ${kpi.comparison_label}.`;
}

/** The changes this page can state since the previous period, with direction and tone. At most three; none when there is no change. */
export function insightItems(kpis: DashboardKpiItem[]): InsightItem[] {
  const items: InsightItem[] = [];
  for (const kpi of kpis) {
    const text = describeDelta(kpi);
    if (!text || (kpi.delta_direction !== "up" && kpi.delta_direction !== "down")) continue;
    items.push({
      text,
      direction: kpi.delta_direction,
      tone: deltaTone(kpi.delta_direction, kpiMeta(kpi.key).polarity, kpi.delta_clear ?? undefined),
    });
  }
  return items.slice(0, 3);
}

export function describeInsights(kpis: DashboardKpiItem[]): string[] {
  return insightItems(kpis).map((i) => i.text);
}
