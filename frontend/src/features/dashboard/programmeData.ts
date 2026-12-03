import api from "@/lib/api";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useCount } from "@/lib/resources";
import type { DashboardOperationsResponse } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * The programme's record counts and outcomes, read from the server. Registry counts are everything registered. Transfer
 * and outcome counts follow the top bar's farm and dates and come from /dashboard/charts, the same source as the chart
 * gallery, so one set of filters gives one pregnancy rate everywhere on the page.
 */

export interface ChartKpis {
  pregnant: number;
  /** Recorded "Open": a negative first check. */
  open: number;
  with_outcome: number;
  total_transfers: number;
}

export function useProgrammeData({ showQc, showChecksDue }: { showQc: boolean; showChecksDue: boolean }) {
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
  const qc = useApiQuery<{ total_alerts: number; status?: string }>(showQc ? "qc/summary" : null, (signal) =>
    api.get("/qc/summary", { signal }).then((r) => r.data)
  );

  const k = charts.data?.kpis;
  return {
    farm,
    dateFrom,
    dateTo,
    donors,
    recipients,
    opu,
    ivf,
    embryos,
    charts,
    ops,
    qc,
    k,
    /** Transfers with no result yet (a recheck, awaiting, or not recorded). */
    noResult: k ? k.total_transfers - k.with_outcome : null,
    chartsLoading: charts.loading && !charts.data,
  };
}
