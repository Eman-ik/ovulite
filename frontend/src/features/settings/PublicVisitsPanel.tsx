import { useState } from "react";
import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";

type Visits = { pages: string[]; totals: Record<string, number>; rows: ({ period: string } & Record<string, number | string>)[]; note: string };
const LABEL: Record<string, string> = { home: "Home", results: "Our results", login: "Sign in", signup: "Sign up" };

/** SRS FR7.34 (Phase 7e): how the public pages are used, as counts by page and period. No visitor is named or identified. */
export function PublicVisitsPanel() {
  const [period, setPeriod] = useState("week");
  const q = useApiQuery<Visits>(`page-visits:${period}`, (signal) => api.get<Visits>("/admin/page-visits", { params: { period }, signal }).then((r) => r.data));
  return (
    <Panel title="Visits to the public pages" description="Counts by page and period; visitors are not named or identified (SRS FR7.34).">
      <div data-page-visits>
        <label className="text-xs dash-muted">Period
          <select id="visits_period" value={period} onChange={(e) => setPeriod(e.target.value)} className="ml-2 h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-xs text-[var(--foreground)]">
            <option value="day">Day</option><option value="week">Week</option><option value="month">Month</option>
          </select>
        </label>
        {q.error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{q.error}</p>}
        <DataTable caption="Visits to the public pages" rows={q.data?.rows} loading={q.loading && !q.data} rowKey={(r) => r.period} searchable={false}
          emptyTitle="No visit counted in this period" initialSort={{ key: "period", dir: "desc" }}
          columns={[{ key: "period", header: "Period", value: (r) => r.period },
            ...(q.data?.pages ?? []).map((p) => ({ key: p, header: LABEL[p] ?? p, align: "right" as const, value: (r: Visits["rows"][number]) => r[p] as number }))]} />
        {q.data && <p className="mt-2 text-xs text-[#3F4758]">{q.data.note}</p>}
      </div>
    </Panel>
  );
}
