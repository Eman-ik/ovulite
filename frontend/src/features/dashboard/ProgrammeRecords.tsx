import { Beaker, CalendarClock, Dna, FlaskConical, HeartPulse, PawPrint, ShieldAlert, Stethoscope } from "lucide-react";
import api from "@/lib/api";
import { MetricCard } from "@/components/common/MetricCard";
import { MIN_RATE_N } from "@/components/common/PregnancySummary";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { fmtDate } from "@/lib/format";
import { PREGNANCY_RATE_DEFINITION } from "@/lib/pregnancy";
import { useCount } from "@/lib/resources";
import type { DashboardOperationsResponse } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * Record counts behind the KPI row, each opening the records it counts.
 * Registry counts are everything registered. Transfer and outcome counts
 * follow the farm and date filters and come from /dashboard/charts, the same
 * source as the chart gallery below, so the page shows one pregnancy rate for
 * one set of filters. The KPI row uses its own default 90-day window and says
 * so on each card.
 */

interface ChartKpis {
  pregnant: number;
  /** Recorded "Open": a negative first check. */
  open: number;
  with_outcome: number;
  total_transfers: number;
}

export default function ProgrammeRecords({ showQc, showChecksDue }: { showQc: boolean; showChecksDue: boolean }) {
  const { farm, dateFrom, dateTo } = useWorkspace();
  const donors = useCount("donors", "/donors/");
  const recipients = useCount("recipients", "/recipients/");
  const opu = useCount("opu", "/opu-sessions/");
  const embryos = useCount("embryos", "/embryos/");
  const ivf = useCount("ivf", "/ivf-batches/");
  const charts = useApiQuery<{ kpis: ChartKpis }>(`dashboard/charts:${farm ?? ""}:${dateFrom ?? ""}:${dateTo ?? ""}`, (signal) =>
    api.get("/dashboard/charts", { params: { farm_location: farm, date_from: dateFrom, date_to: dateTo }, signal }).then((r) => r.data)
  );
  // Today's work is not in a researcher's view (features/dashboard/roleScope.ts); the server refuses it.
  const ops = useApiQuery<DashboardOperationsResponse>(showChecksDue ? `dashboard/operations:${farm ?? ""}` : null, (signal) =>
    api.get<DashboardOperationsResponse>("/dashboard/operations", { params: { farm_location: farm }, signal }).then((r) => r.data)
  );
  const qc = useApiQuery<{ total_alerts: number; status?: string }>(showQc ? "qc/summary" : null, (signal) => api.get("/qc/summary", { signal }).then((r) => r.data));

  const k = charts.data?.kpis;
  const tLoading = charts.loading && !charts.data;
  const noResult = k ? k.total_transfers - k.with_outcome : 0;
  const scope = [farm, dateFrom || dateTo ? `${dateFrom ? fmtDate(dateFrom) : "start"} – ${dateTo ? fmtDate(dateTo) : "today"}` : "all dates"]
    .filter(Boolean)
    .join(" · ");

  return (
    <section aria-labelledby="programme-records">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="programme-records" className="text-base font-semibold text-[var(--foreground)]">Programme records</h2>
        <p className="text-xs text-[#3F4758]">Registry: everything registered. Transfers and outcomes: {scope}.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-6">
        <MetricCard label="Donors" value={donors.data} loading={donors.loading} icon={PawPrint} to="/animals?kind=donor" />
        <MetricCard label="Recipients" value={recipients.data} loading={recipients.loading} icon={PawPrint} to="/animals?kind=recipient" />
        <MetricCard label="OPU sessions" value={opu.data} loading={opu.loading} icon={Dna} to="/opu" />
        <MetricCard label="IVF batches" value={ivf.data} loading={ivf.loading} icon={FlaskConical} to="/lab/batches" />
        <MetricCard label="Embryos recorded" value={embryos.data} loading={embryos.loading} icon={Beaker} detail="Individually recorded" to="/embryos" />
        <MetricCard label="Transfers" value={k?.total_transfers} loading={tLoading} icon={HeartPulse} detail={scope} to="/transfers" />
        <MetricCard
          label="Pregnant (PC1)"
          value={k?.pregnant}
          loading={tLoading}
          icon={HeartPulse}
          detail={k ? `of ${k.with_outcome.toLocaleString("en-GB")} with a result` : undefined}
          to="/pregnancy?status=pregnant"
        />
        <MetricCard
          label="Not pregnant (PC1)"
          value={k?.open}
          loading={tLoading}
          icon={HeartPulse}
          detail='Recorded as "Open" in the source data'
          to="/pregnancy?status=not_pregnant"
        />
        <MetricCard
          label="Pregnancy rate (PC1)"
          value={k ? (k.with_outcome >= MIN_RATE_N ? `${((k.pregnant / k.with_outcome) * 100).toFixed(1)}%` : null) : undefined}
          loading={tLoading}
          icon={Stethoscope}
          detail={
            k
              ? `${k.pregnant.toLocaleString("en-GB")} of ${k.with_outcome.toLocaleString("en-GB")} resolved; ${noResult.toLocaleString("en-GB")} without a result are excluded`
              : undefined
          }
          definition={PREGNANCY_RATE_DEFINITION}
        />
        <MetricCard
          label="No result yet"
          value={k ? noResult : undefined}
          loading={tLoading}
          icon={CalendarClock}
          detail="Includes rechecks. Not counted as negative."
          to="/pregnancy?status=no_result"
        />
        {showChecksDue && (
          <MetricCard
            label="Checks due"
            value={ops.data?.pregnancy_checks_due}
            loading={ops.loading && !ops.data}
            icon={CalendarClock}
            detail="No PC1 result 30–60 days after transfer"
            to="/pregnancy?status=due"
          />
        )}
        {showQc && <MetricCard label="QC alerts" value={qc.data?.status === "stopped" ? null : qc.data?.total_alerts} loading={qc.loading} icon={ShieldAlert} detail={qc.data?.status === "stopped" ? "Quality control stopped: too little data" : "Quality-control findings"} to="/quality" />}
      </div>
      {charts.error && <p className="mt-2 text-sm text-[#9d3730]">Transfer counts could not be loaded: {charts.error}</p>}
    </section>
  );
}
