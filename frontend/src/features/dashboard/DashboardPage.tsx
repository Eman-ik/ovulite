import { useCallback, useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { MEANING } from "@/lib/chartPalette";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import ProgrammeRecords from "./ProgrammeRecords";
import { getPermissions, normalizeRole, type CanonicalRole } from "@/lib/roleRoutes";
import type {
  DashboardAlertsResponse,
  DashboardFilterOptions,
  DashboardFilterValues,
  DashboardFunnelResponse,
  DashboardKpiResponse,
  DashboardPipelineRow,
  DashboardTrendResponse,
  PaginatedResponse,
} from "@/lib/types";
import KpiRow from "@/components/dashboard/KpiRow";
import ChartGallery from "@/components/dashboard/ChartGallery";
import FilterBar from "@/components/dashboard/FilterBar";
import ReproductiveFunnel from "@/components/dashboard/ReproductiveFunnel";
import ActivePipelineTable from "@/components/dashboard/ActivePipelineTable";
import TrendChart from "@/components/dashboard/TrendChart";
import AlertsPanel from "@/components/dashboard/AlertsPanel";
import IntelligencePanel from "@/components/dashboard/IntelligencePanel";
import InsightCards from "@/components/dashboard/InsightCards";
import PerformancePanel from "@/components/dashboard/PerformancePanel";
import { OPERATIONS_TILES, type OperationsTile } from "./roleScope";
import RoleHome from "./RoleHome";

/** Trend bucket size. "auto" follows the date range; the others drill down or roll up. */
type Grain = "auto" | "day" | "week" | "month";
const GRAIN_OPTIONS: { value: Grain; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "day", label: "Day" },
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
];

type QCSummary = {
  total_alerts: number;
  anomalous_batches: number;
  anomaly_rate: number;
};

type RoleConfig = {
  kpiKeys?: string[];
  funnelStages?: string[];
  /** Today's tiles in the role's view (roleScope.ts); used to ask for the checks due on the record counts. */
  operationsTiles?: OperationsTile[];
  pipelineStages?: DashboardPipelineRow["stage"][];
  trendMetrics: { metric: string; title: string; color: string }[];
  performanceDimensions: ("donor" | "sire" | "protocol")[];
  showIntelligence: boolean;
  filterFields?: Array<keyof DashboardFilterValues>;
  alertFilter?: (metricKey: string) => boolean;
};

/**
 * Each role's homepage (FR7.11). The server enforces the same scope (DASHBOARD_SCOPE in
 * backend/app/api/dashboard.py), so this table only decides what to ask for and lay out; change the two together.
 * Comparisons by donor, sire, protocol or technician (the Performance panel) and the model's AUC are programme
 * analytics, for administrators and researchers only (DEC-08, DEC-24).
 */
function buildRoleConfig(role: CanonicalRole, canViewAnalytics: boolean): RoleConfig {
  if (role === "embryologist") {
    return {
      kpiKeys: ["oocytes_recovered", "maturation_rate", "cleavage_rate", "blastocyst_rate"],
      funnelStages: ["Oocytes Recovered", "Mature Oocytes", "Cleaved Embryos", "Blastocysts"],
      operationsTiles: OPERATIONS_TILES.embryologist,
      pipelineStages: ["opu", "ivf", "grading"],
      trendMetrics: [{ metric: "cleavage_rate", title: "Cleavage Rate", color: MEANING.process }],
      performanceDimensions: [],
      showIntelligence: canViewAnalytics,
      filterFields: ["date_from", "date_to", "farm_location", "breed", "donor_id", "sire_id", "fresh_or_frozen"],  // staff filters are the administrator's and researcher's (FR7.27)
      alertFilter: (key) => ["blastocyst_rate", "predictions_pending_outcome"].includes(key),
    };
  }
  if (role === "veterinarian") {
    return {
      kpiKeys: ["transferable_embryos", "transfers_completed", "pregnancy_rate"],
      funnelStages: ["Transferable Embryos", "Transfers", "Pregnancies", "Ongoing Pregnancies"],
      operationsTiles: OPERATIONS_TILES.veterinarian,
      pipelineStages: ["transfer_scheduled", "pending_pc"],
      trendMetrics: [{ metric: "pregnancy_rate", title: "PC1 pregnancy rate", color: MEANING.positive }],
      performanceDimensions: [],
      showIntelligence: canViewAnalytics,
      filterFields: ["date_from", "date_to", "farm_location", "protocol_id", "fresh_or_frozen"],  // staff filters are the administrator's and researcher's (FR7.27)
      alertFilter: (key) => ["pregnancy_rate", "pregnancy_checks_due"].includes(key),
    };
  }
  if (role === "researcher") {
    // Outcome analysis, not daily operations: no "today" tiles and no active
    // pipeline, but every comparative dimension and both outcome trends.
    return {
      kpiKeys: [
        "oocytes_recovered",
        "blastocyst_rate",
        "transferable_embryos",
        "transfers_completed",
        "pregnancy_rate",
        "model_auc",
      ],
      operationsTiles: OPERATIONS_TILES.researcher,
      pipelineStages: [],
      trendMetrics: [
        { metric: "pregnancy_rate", title: "PC1 pregnancy rate", color: MEANING.positive },
        { metric: "blastocyst_rate", title: "Blastocyst Rate", color: MEANING.process },
      ],
      performanceDimensions: ["donor", "sire", "protocol"],
      showIntelligence: true,
    };
  }
  // Administrators see everything. Viewers never reach this page (they land on /welcome).
  return {
    trendMetrics: [
      { metric: "pregnancy_rate", title: "PC1 pregnancy rate", color: MEANING.positive },
      { metric: "blastocyst_rate", title: "Blastocyst Rate", color: MEANING.process },
    ],
    performanceDimensions: ["donor", "sire", "protocol"],
    showIntelligence: canViewAnalytics,
  };
}

export default function HomepageDashboard() {
  const { user } = useAuth();
  const role = normalizeRole(user?.role);
  const permissions = getPermissions(user?.role);
  const roleConfig = useMemo(
    () => buildRoleConfig(role, permissions.canViewAnalytics),
    [role, permissions.canViewAnalytics]
  );
  // An empty tile/stage list means the role has no operational view at all
  // (researcher), and the server refuses it; undefined means "show everything" (admin).
  const showOperations = roleConfig.operationsTiles?.length !== 0;
  const showPipeline = roleConfig.pipelineStages?.length !== 0;
  const showPerformance = roleConfig.performanceDimensions.length > 0;

  // Farm and date range belong to the topbar (useWorkspace), so the topbar,
  // this page's filter bar and a chart click all set the same filter. The
  // other dimensions are this page's own.
  const workspace = useWorkspace();
  const [localFilters, setLocalFilters] = useState<DashboardFilterValues>({});
  const filters = useMemo<DashboardFilterValues>(
    () => ({ ...localFilters, farm_location: workspace.farm, date_from: workspace.dateFrom, date_to: workspace.dateTo }),
    [localFilters, workspace.farm, workspace.dateFrom, workspace.dateTo]
  );
  const { setFarm, setDateRange } = workspace;
  const setFilters = useCallback(
    (next: DashboardFilterValues | ((current: DashboardFilterValues) => DashboardFilterValues)) => {
      const value = typeof next === "function" ? next(filters) : next;
      const { farm_location, date_from, date_to, ...rest } = value;
      setLocalFilters(rest);
      setFarm(farm_location);
      setDateRange(date_from, date_to);
    },
    [filters, setFarm, setDateRange]
  );
  const [filterOptions, setFilterOptions] = useState<DashboardFilterOptions | null>(null);
  const [kpis, setKpis] = useState<DashboardKpiResponse | null>(null);
  const [funnel, setFunnel] = useState<DashboardFunnelResponse | null>(null);
  const [pipeline, setPipeline] = useState<DashboardPipelineRow[]>([]);
  const [alerts, setAlerts] = useState<DashboardAlertsResponse | null>(null);
  const [trends, setTrends] = useState<Record<string, DashboardTrendResponse>>({});
  const [grain, setGrain] = useState<Grain>("auto");
  const [qcSummary, setQcSummary] = useState<QCSummary | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<DashboardFilterOptions>("/dashboard/filters")
      .then((res) => setFilterOptions(res.data))
      .catch(() => setFilterOptions(null));
  }, []);

  // State changes only when the requests settle; a response for filters that have since changed is ignored.
  useEffect(() => {
    let cancelled = false;
    // A part the role's view leaves out is not requested: the server would refuse it, and one refusal would fail
    // the whole page.
    Promise.all([
      api.get<DashboardKpiResponse>("/dashboard/kpis", { params: filters }),
      api.get<DashboardFunnelResponse>("/dashboard/funnel", { params: filters }),
      showPipeline
        ? api
            .get<PaginatedResponse<DashboardPipelineRow>>("/dashboard/pipeline", { params: { ...filters, page_size: 50 } })
            .then((r) => r.data.items)
        : Promise.resolve([] as DashboardPipelineRow[]),
    ])
      .then(([kpiRes, funnelRes, pipelineRows]) => {
        if (cancelled) return;
        setKpis(kpiRes.data);
        setFunnel(funnelRes.data);
        setPipeline(pipelineRows);
        setLoadError(null);
      })
      .catch(() => {
        if (!cancelled) setLoadError("Unable to load dashboard data from the server.");
      });
    return () => {
      cancelled = true;
    };
  }, [filters, showPipeline]);

  useEffect(() => {
    api.get<DashboardAlertsResponse>("/dashboard/alerts").then((res) => setAlerts(res.data)).catch(() => setAlerts(null));
    // Quality control is the lab's (DEC-82); a veterinarian's view does not ask for it.
    if (!permissions.canViewLab) return;
    api
      .get<QCSummary>("/qc/summary")
      .then((res) => setQcSummary(res.data))
      .catch(() => setQcSummary(null));
  }, [permissions.canViewLab]);

  useEffect(() => {
    // A failed level (e.g. daily points over a long range) leaves that chart without data
    // rather than failing the others.
    const level = grain === "auto" ? {} : { granularity: grain };
    Promise.all(
      roleConfig.trendMetrics.map((t) =>
        api
          .get<DashboardTrendResponse>("/dashboard/trends", { params: { ...filters, ...level, metric: t.metric } })
          .then((res) => [t.metric, res.data] as const)
          .catch(() => null)
      )
    ).then((entries) => {
      setTrends(Object.fromEntries(entries.filter((e): e is readonly [string, DashboardTrendResponse] => e !== null)));
    });
  }, [filters, grain, roleConfig.trendMetrics]);

  const filteredAlerts = alerts
    ? roleConfig.alertFilter
      ? alerts.alerts.filter((a) => roleConfig.alertFilter!(a.metric_key))
      : alerts.alerts
    : [];

  const qcExtra =
    qcSummary && qcSummary.total_alerts > 0
      ? [
          {
            title: "Lab QC alerts",
            detail: `${qcSummary.total_alerts} QC alert(s) across ${qcSummary.anomalous_batches} anomalous batch(es) (${(qcSummary.anomaly_rate * 100).toFixed(1)}% anomaly rate).`,
          },
        ]
      : [];

  return (
    <div className="dash-blue space-y-5">
      <RoleHome />

      <div className="border-t border-[var(--border)] pt-4">
        <h2 className="text-lg font-semibold dash-heading">Under your filters</h2>
        <p className="mt-1 text-sm dash-muted">
          The figures below follow the farm and dates at the top of the page and the filters here; the home above does not.
        </p>
      </div>

      {/* Programme-wide record counts and outcomes are analysis (GET /dashboard/charts): admins and researchers. */}
      {permissions.canViewAnalytics && <ProgrammeRecords showQc={permissions.canEnterLabData} showChecksDue={showOperations} />}

      <FilterBar filters={filters} options={filterOptions} onChange={setFilters} visibleFields={roleConfig.filterFields} />

      {loadError && (
        <div className="rounded-2xl border border-[rgba(179,69,63,0.28)] bg-[rgba(117, 127, 153,0.16)] p-4 text-sm text-[#9d3730]">
          {loadError}
        </div>
      )}

      <KpiRow kpis={kpis?.kpis ?? []} keys={roleConfig.kpiKeys} />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <div className="dash-card xl:col-span-2">
          <h3 className="mb-4 text-base font-semibold dash-heading">Reproductive Funnel</h3>
          <ReproductiveFunnel data={funnel} stageNames={roleConfig.funnelStages} />
        </div>
        <div className="dash-card">
          {roleConfig.showIntelligence ? (
            <IntelligencePanel />
          ) : (
            <div>
              <h3 className="mb-3 text-base font-semibold dash-heading">Attention Required</h3>
              <AlertsPanel alerts={filteredAlerts} />
            </div>
          )}
        </div>
      </div>

      {kpis && (
        <div className="dash-card">
          <h3 className="mb-3 text-base font-semibold dash-heading">What Changed</h3>
          <InsightCards kpis={roleConfig.kpiKeys ? kpis.kpis.filter((k) => roleConfig.kpiKeys!.includes(k.key)) : kpis.kpis} />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 text-xs dash-muted">
        <span className="font-medium">Drill level</span>
        {GRAIN_OPTIONS.map((g) => (
          <button
            key={g.value}
            type="button"
            onClick={() => setGrain(g.value)}
            aria-pressed={grain === g.value}
            className={`rounded-full px-3 py-1 font-semibold transition ${
              grain === g.value ? "bg-white shadow-sm dash-heading" : "bg-black/[0.045] dash-muted hover:bg-white/70"
            }`}
          >
            {g.label}
          </button>
        ))}
        <span className="opacity-80">Day view covers a year or less.</span>
      </div>

      <div className={`grid grid-cols-1 gap-5 ${roleConfig.trendMetrics.length > 1 ? "xl:grid-cols-2" : ""}`}>
        {roleConfig.trendMetrics.map((t) => (
          <div key={t.metric} className="dash-card">
            <h3 className="mb-2 text-base font-semibold dash-heading">{t.title} Trend</h3>
            <TrendChart data={trends[t.metric] ?? null} title={t.title} color={t.color} />
          </div>
        ))}
      </div>

      {showPerformance && (
        <div className="dash-card">
          <h3 className="mb-4 text-base font-semibold dash-heading">Performance</h3>
          <PerformancePanel
            filters={filters}
            dimensions={roleConfig.performanceDimensions}
            onSlice={(key, id) => setFilters((f) => ({ ...f, [key]: id ?? undefined }))}
            visibleFilters={roleConfig.filterFields}
          />
        </div>
      )}

      {permissions.canViewAnalytics && <ChartGallery filters={filters} onFilter={(patch) => setFilters((f) => ({ ...f, ...patch }))} />}

      {showPipeline && (
        <div className="dash-card">
          <h3 className="mb-4 text-base font-semibold dash-heading">Active Pipeline</h3>
          <ActivePipelineTable rows={pipeline} stages={roleConfig.pipelineStages} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-5">
        {roleConfig.showIntelligence && (
          <div className="dash-card">
            <h3 className="mb-4 text-base font-semibold dash-heading">Attention Required</h3>
            <AlertsPanel alerts={filteredAlerts} extra={qcExtra} />
          </div>
        )}
      </div>
    </div>
  );
}
