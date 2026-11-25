import { useEffect, useState } from "react";
import api from "@/lib/api";
import { MEANING } from "@/lib/chartPalette";
import type { DashboardFilterOptions, DashboardFilterValues, DashboardTrendResponse } from "@/lib/types";
import ChartGallery from "@/components/dashboard/ChartGallery";
import FilterBar from "@/components/dashboard/FilterBar";
import PerformancePanel from "@/components/dashboard/PerformancePanel";
import TrendChart from "@/components/dashboard/TrendChart";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { useDashboardFilters } from "./dashboardFilters";
import { GrainPicker, type Grain } from "./GrainPicker";

const METRICS = [
  { metric: "pregnancy_rate", title: "PC1 pregnancy rate", color: MEANING.positive },
  { metric: "blastocyst_rate", title: "Blastocyst Rate", color: MEANING.process },
];
const DIMENSIONS: ("donor" | "sire" | "protocol")[] = ["donor", "sire", "protocol"];

/**
 * The programme's charts: trends, donors, sires and protocols side by side, and the gallery. The researcher's dashboard
 * and Analytics › Charts; not on the administrator's dashboard, which holds the day's work (owner, 25 November, DEC-146).
 * A role without the records gets no farm and no staff filter; the server refuses both.
 */
export default function AnalysisView() {
  const { user } = useAuth();
  const { filters, setFilters } = useDashboardFilters();
  const [options, setOptions] = useState<DashboardFilterOptions | null>(null);
  const [trends, setTrends] = useState<Record<string, DashboardTrendResponse>>({});
  const [grain, setGrain] = useState<Grain>("auto");
  const fields: Array<keyof DashboardFilterValues> = getPermissions(user?.role).canViewRecords
    ? ["date_from", "date_to", "farm_location", "breed", "donor_id", "sire_id", "embryologist_id", "technician_id", "protocol_id", "fresh_or_frozen"]
    : ["date_from", "date_to", "breed", "donor_id", "sire_id", "protocol_id", "fresh_or_frozen"];

  useEffect(() => {
    api.get<DashboardFilterOptions>("/dashboard/filters").then((res) => setOptions(res.data)).catch(() => setOptions(null));
  }, []);

  useEffect(() => {
    // A failed level (daily points over a long range) leaves that chart without data rather than failing the others.
    let cancelled = false;
    const level = grain === "auto" ? {} : { granularity: grain };
    Promise.all(METRICS.map((t) => api.get<DashboardTrendResponse>("/dashboard/trends", { params: { ...filters, ...level, metric: t.metric } })
      .then((res) => [t.metric, res.data] as const).catch(() => null)))
      .then((entries) => {
        if (!cancelled) setTrends(Object.fromEntries(entries.filter((e): e is readonly [string, DashboardTrendResponse] => e !== null)));
      });
    return () => {
      cancelled = true;
    };
  }, [filters, grain]);

  return (
    <div className="dash-blue space-y-5" data-analysis-view>
      <FilterBar filters={filters} options={options} onChange={setFilters} visibleFields={fields} />
      <GrainPicker grain={grain} onChange={setGrain} />
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {METRICS.map((t) => (
          <div key={t.metric} className="dash-card">
            <h3 className="mb-2 text-base font-semibold dash-heading">{t.title} Trend</h3>
            <TrendChart data={trends[t.metric] ?? null} title={t.title} color={t.color} />
          </div>
        ))}
      </div>
      <div className="dash-card">
        <h3 className="mb-4 text-base font-semibold dash-heading">Performance</h3>
        <PerformancePanel filters={filters} dimensions={DIMENSIONS} onSlice={(key, id) => setFilters((f) => ({ ...f, [key]: id ?? undefined }))} visibleFilters={fields} />
      </div>
      <ChartGallery filters={filters} onFilter={(patch) => setFilters((f) => ({ ...f, ...patch }))} />
    </div>
  );
}
