import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { MEANING } from "@/lib/chartPalette";
import { useAuth } from "@/contexts/auth";
import AdminDashboard from "./AdminDashboard";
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
import FilterBar from "@/components/dashboard/FilterBar";
import ReproductiveFunnel from "@/components/dashboard/ReproductiveFunnel";
import ActivePipelineTable from "@/components/dashboard/ActivePipelineTable";
import TrendChart from "@/components/dashboard/TrendChart";
import AlertsPanel from "@/components/dashboard/AlertsPanel";
import InsightCards from "@/components/dashboard/InsightCards";
import { describeInsights } from "@/components/dashboard/insights";
import { OPERATIONS_TILES, type OperationsTile } from "./roleScope";
import { useDashboardFilters } from "@/components/dashboard/dashboardFilters";
import { GrainPicker, type Grain } from "@/components/dashboard/GrainPicker";
import AnalysisView from "@/components/dashboard/AnalysisView";
import RoleHome from "./RoleHome";

type RoleConfig = {
  kpiKeys?: string[];
  funnelStages?: string[];
  /** Today's tiles in the role's view (roleScope.ts); used to ask for the checks due on the record counts. */
  operationsTiles?: OperationsTile[];
  pipelineStages?: DashboardPipelineRow["stage"][];
  trendMetrics: { metric: string; title: string; color: string }[];
  filterFields?: Array<keyof DashboardFilterValues>;
  alertFilter?: (metricKey: string) => boolean;
};

/**
 * Each role's dashboard (FR7.11), and no two are alike (owner, 25 November, DEC-146): the day's work and counts for the
 * people who do the work, the programme's charts for the researcher (AnalysisView), who reads no record. The server
 * enforces the same scope (DASHBOARD_SCOPE in backend/app/api/dashboard.py), so this table only decides what to ask for
 * and lay out; change the two together. The administrator finds the charts in Analytics › Charts; the model's test is on
 * Model performance only.
 */
function buildRoleConfig(role: CanonicalRole): RoleConfig {
  if (role === "embryologist") {
    return {
      kpiKeys: ["oocytes_recovered", "maturation_rate", "cleavage_rate", "blastocyst_rate"],
      funnelStages: ["Oocytes Recovered", "Mature Oocytes", "Cleaved Embryos", "Blastocysts"],
      operationsTiles: OPERATIONS_TILES.embryologist,
      pipelineStages: ["opu", "ivf", "grading"],
      trendMetrics: [{ metric: "cleavage_rate", title: "Cleavage Rate", color: MEANING.process }],
      filterFields: ["date_from", "date_to", "farm_location", "breed", "donor_id", "sire_id", "fresh_or_frozen"],  // staff filters are the administrator's (FR7.27)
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
      filterFields: ["date_from", "date_to", "farm_location", "protocol_id", "fresh_or_frozen"],  // staff filters are the administrator's (FR7.27)
      alertFilter: (key) => ["pregnancy_rate", "pregnancy_checks_due"].includes(key),
    };
  }
  // The administrator: what waits, the records, the whole funnel. Viewers never reach this page (they land on /welcome).
  return { trendMetrics: [] };
}

export default function HomepageDashboard() {
  const { user } = useAuth();
  const role = normalizeRole(user?.role);
  return role === "researcher" ? <ResearcherDashboard /> : <WorkDashboard role={role} />;
}

/** The researcher's: the programme's results and the charts, over every record, without one. */
function ResearcherDashboard() {
  return (
    <div className="dash-blue space-y-5">
      <RoleHome />
      <div className="border-t border-[var(--border)] pt-4">
        <h2 className="text-lg font-semibold dash-heading">Charts under your filters</h2>
        <p className="mt-1 text-sm dash-muted">Rates and counts over the programme. Staff, farms and single records are not part of this view.</p>
      </div>
      <AnalysisView />
    </div>
  );
}

function WorkDashboard({ role }: { role: CanonicalRole }) {
  const { user } = useAuth();
  const permissions = getPermissions(user?.role);
  const roleConfig = useMemo(() => buildRoleConfig(role), [role]);
  const { filters, setFilters } = useDashboardFilters();
  const [filterOptions, setFilterOptions] = useState<DashboardFilterOptions | null>(null);
  const [kpis, setKpis] = useState<DashboardKpiResponse | null>(null);
  const [funnel, setFunnel] = useState<DashboardFunnelResponse | null>(null);
  const [pipeline, setPipeline] = useState<DashboardPipelineRow[]>([]);
  const [alerts, setAlerts] = useState<DashboardAlertsResponse | null>(null);
  const [alertsError, setAlertsError] = useState(false);
  const [trends, setTrends] = useState<Record<string, DashboardTrendResponse>>({});
  const [grain, setGrain] = useState<Grain>("auto");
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
    Promise.all([
      api.get<DashboardKpiResponse>("/dashboard/kpis", { params: filters }),
      api.get<DashboardFunnelResponse>("/dashboard/funnel", { params: filters }),
      api
        .get<PaginatedResponse<DashboardPipelineRow>>("/dashboard/pipeline", { params: { ...filters, page_size: 50 } })
        .then((r) => r.data.items),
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
  }, [filters]);

  useEffect(() => {
    api
      .get<DashboardAlertsResponse>("/dashboard/alerts")
      .then((res) => {
        setAlerts(res.data);
        setAlertsError(false);
      })
      .catch(() => {
        setAlerts(null);
        setAlertsError(true);
      });
  }, []);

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
  const attentionShown = alertsError || filteredAlerts.length > 0;
  const insightKpis = kpis ? (roleConfig.kpiKeys ? kpis.kpis.filter((k) => roleConfig.kpiKeys!.includes(k.key)) : kpis.kpis) : [];
  const insightsShown = describeInsights(insightKpis).length > 0;

  // The administrator's page has its own layout (AdminDashboard), built from the same data.
  if (role === "admin" || role === "organization_admin") {
    return (
      <AdminDashboard
        filterBar={{ filters, options: filterOptions, onChange: setFilters }}
        kpis={kpis}
        funnel={funnel}
        pipeline={pipeline}
        alerts={filteredAlerts}
        alertsError={alertsError}
        loadError={loadError}
      />
    );
  }

  return (
    <div className="dash-blue space-y-5">
      <RoleHome />

      <div className="border-t border-[var(--border)] pt-4">
        <h2 className="text-lg font-semibold dash-heading">Under your filters</h2>
        <p className="mt-1 text-sm dash-muted">
          The figures below follow the farm and dates at the top of the page and the filters here; the home above does not.
          {permissions.canViewAnalytics && <> The charts and comparisons are in <Link to="/analytics/charts" className="underline underline-offset-4">Analytics</Link>.</>}
        </p>
      </div>


      <FilterBar filters={filters} options={filterOptions} onChange={setFilters} visibleFields={roleConfig.filterFields} />

      {loadError && (
        <div className="rounded-2xl border border-[rgba(179,69,63,0.28)] bg-[rgba(117, 127, 153,0.16)] p-4 text-sm text-[#9d3730]">
          {loadError}
        </div>
      )}

      <KpiRow kpis={kpis?.kpis ?? []} keys={roleConfig.kpiKeys} />

      {/* Each card appears only when it has something to say: no alert and no change means no card. */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <div className={attentionShown ? "dash-card xl:col-span-2" : "dash-card xl:col-span-3"}>
          <h3 className="mb-4 text-base font-semibold dash-heading">Reproductive Funnel</h3>
          <ReproductiveFunnel data={funnel} stageNames={roleConfig.funnelStages} />
        </div>
        {attentionShown && (
          <div className="dash-card">
            <h3 className="mb-3 text-base font-semibold dash-heading">Attention Required</h3>
            {alertsError ? (
              <p role="alert" className="text-sm text-[#9d3730]">Alerts could not be loaded.</p>
            ) : (
              <AlertsPanel alerts={filteredAlerts} />
            )}
          </div>
        )}
      </div>

      {insightsShown && (
        <div className="dash-card">
          <h3 className="mb-3 text-base font-semibold dash-heading">What Changed</h3>
          <InsightCards kpis={insightKpis} />
        </div>
      )}

      {roleConfig.trendMetrics.length > 0 && <GrainPicker grain={grain} onChange={setGrain} />}
      {roleConfig.trendMetrics.map((t) => (
        <div key={t.metric} className="dash-card">
          <h3 className="mb-2 text-base font-semibold dash-heading">{t.title} Trend</h3>
          <TrendChart data={trends[t.metric] ?? null} title={t.title} color={t.color} />
        </div>
      ))}

      <div className="dash-card">
        <h3 className="mb-4 text-base font-semibold dash-heading">Active Pipeline</h3>
        <ActivePipelineTable rows={pipeline} stages={roleConfig.pipelineStages} />
      </div>
    </div>
  );
}
