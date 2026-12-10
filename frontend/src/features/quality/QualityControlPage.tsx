import { confirmAction } from "@/lib/confirmAction";
import { LabQualityPanel } from "./LabQualityPanel";
import { useState, useEffect, useCallback } from "react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import type { StaffMember } from "@/components/common/QcAlertState";
import { Panel } from "@/components/common/Panel";
import Working from "@/components/common/Working";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { AlertCircle, AlertTriangle, Activity, RefreshCw, Loader2 } from "lucide-react";
import { TechnicianFairUse } from "@/features/analytics/FairComparisons";
import { QcAlertCards } from "./QcAlertCards";
import { QcAlertsTable, type QCAlert } from "./QcAlertsTable";
import { QcRunsPanel, RunSettings } from "./QcRunsPanel";

/* ─── Types ─────────────────────────────────────────────── */

interface QCSummary {
  total_records: number;
  total_batches: number;
  /** Null for a reader who does not see operators' figures (SRS FR7.27). */
  anomalous_batches: number | null;
  anomaly_rate: number | null;
  chart_alerts: number;
  total_alerts: number;
  technicians_analyzed: number;
  protocols_analyzed: number;
  months_analyzed: number;
  /** What the figures were computed from, as the API states it. */
  data_source?: string | null;
  transfers_with_result?: number | null;
  /** SRS FR8.13 (Phase 4e): groups with fewer transfers than the minimum, listed and never flagged. */
  too_few_cases?: {
    minimum: number;
    technicians: FewCases[];
    protocols: FewCases[];
    technician_months: FewCases[];
    laboratory_operator_months?: FewCases[];
    media_months?: FewCases[];
  } | null;
  /** The run itself (SRS FR8.2, FR8.7, FR8.8) and what it was measured against (FR8.15, FR8.17, FR8.11). */
  status?: "complete" | "stopped";
  reason?: string | null;
  run_key?: string | null;
  observations?: number;
  observations_required?: number;
  critical_alerts?: number;
  settings?: Record<string, unknown>;
  baseline?: string | null;
  seasons?: string | null;
  notes?: string[];
  confound?: { group: string; v: number | null; strong: boolean; text: string }[];
  model_drift?: string | null;
  operators_hidden?: boolean;
}

interface FewCases { name: string; cases: number }

interface EWMAPoint {
  value: number;
  ewma: number;
  target: number;
  ucl: number;
  lcl: number;
  out_of_control: boolean;
}

interface CUSUMPoint {
  value: number;
  cusum_pos: number;
  cusum_neg: number;
  threshold_pos: number;
  threshold_neg: number;
  shift_detected: boolean;
  shift_direction: string;
}

interface ControlChart {
  metric: string;
  periods: string[];
  ewma: EWMAPoint[];
  cusum: CUSUMPoint[];
  alerts: QCAlert[];
  status?: "ok" | "insufficient_history";
  periods_available?: number | null;
  periods_required?: number | null;
}

/* ─── Page Component ────────────────────────────────────── */

export default function QCDashboardPage() {
  const [summary, setSummary] = useState<QCSummary | null>(null);
  const [alerts, setAlerts] = useState<QCAlert[]>([]);
  const [hiddenAlerts, setHiddenAlerts] = useState(false);
  const [runsRead, setRunsRead] = useState(0);
  const [charts, setCharts] = useState<ControlChart[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The detector's synthetic self-test reports here; it never changes the figures on the page.
  const [selfTest, setSelfTest] = useState<string | null>(null);
  const [activeChart, setActiveChart] = useState<string>("pregnancy_rate");
  // Only administrators acknowledge and resolve alerts (SRS FR8.6, FR8.7; migration 031).
  const { user } = useAuth();
  const canActOnAlerts = getPermissions(user?.role).canManageUsers;
  // SRS FR7.27: operators are compared for administrators only, adjusted for their cases.
  const seesOperators = getPermissions(user?.role).canViewAnalytics;
  const [staff, setStaff] = useState<StaffMember[]>([]);

  /* ── Data fetching ────────────────────────────────────── */

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, alertRes, chartRes] = await Promise.all([
        api.get("/qc/summary"),
        api.get("/qc/anomalies"),
        api.get("/qc/charts"),
      ]);

      if (!isQcSummary(sumRes.data)) {
        throw new Error("Unexpected QC summary response format.");
      }

      setSummary(sumRes.data);
      setAlerts(
        Array.isArray((alertRes.data as { alerts?: unknown }).alerts)
          ? (alertRes.data as { alerts: QCAlert[] }).alerts
          : []
      );
      setHiddenAlerts((alertRes.data as { operator_alerts_hidden?: boolean }).operator_alerts_hidden === true);
      setCharts(
        Array.isArray((chartRes.data as { charts?: unknown }).charts)
          ? (chartRes.data as { charts: ControlChart[] }).charts
          : []
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to load QC data";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  useEffect(() => {
    if (!canActOnAlerts) return;
    api.get<{ items: { user_id: number; username: string; full_name: string | null; role: string; active: boolean }[] }>(
      "/admin/users", { params: { page_size: 100, include_inactive: false } })
      .then(({ data }) => setStaff(data.items.filter((u) => u.active && u.role !== "viewer")
        .map((u) => ({ user_id: u.user_id, label: u.full_name || u.username }))))
      .catch(() => setStaff([]));
  }, [canActOnAlerts]);

  // After an acknowledgement or a resolution, only the alert list is fetched again.
  const reloadAlerts = useCallback(async () => {
    try {
      const res = await api.get<{ alerts?: QCAlert[] }>("/qc/anomalies");
      setAlerts(Array.isArray(res.data.alerts) ? res.data.alerts : []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load QC alerts");
    }
  }, []);

  const runPipeline = useCallback(
    async (withSynthetic: boolean = false) => {
      // SRS USE-11: running quality control is recorded in the audit trail; it asks first.
      if (!confirmAction(withSynthetic ? "Run the synthetic self-test? The figures shown stay as they are."
        : "Run quality control on the current records now? The run is kept with its settings and recorded in the audit trail.")) return;
      setRunning(true);
      try {
        const res = await api.post<{ note?: string }>(`/qc/run?with_synthetic=${withSynthetic}`);
        setSelfTest(res.data.note ?? (withSynthetic ? "Synthetic self-test complete; the figures shown are unchanged." : "The run is kept."));
        setRunsRead((n) => n + 1);
        await fetchAll();
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "Pipeline failed";
        setError(msg);
      } finally {
        setRunning(false);
      }
    },
    [fetchAll]
  );

  /* ── Helpers ──────────────────────────────────────────── */

  const pct = (v: number | null | undefined) =>
    v != null ? `${(v * 100).toFixed(1)}%` : "—";

  /* ── Loading state ────────────────────────────────────── */

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <span className="ml-3 text-muted-foreground">Loading QC data…</span>
      </div>
    );
  }

  if (error && !summary) {
    return (
      <div className="flex h-96 flex-col items-center justify-center gap-4">
        <AlertCircle className="h-12 w-12 text-destructive" />
        <p className="text-muted-foreground">{error}</p>
        <div className="flex flex-wrap justify-center gap-2">
          <Button onClick={() => runPipeline(false)}>
            <Activity className="mr-2 h-4 w-4" />
            Run QC Pipeline
          </Button>
          <Button variant="outline" onClick={() => runPipeline(true)}>
            Run with Synthetic Anomalies
          </Button>
        </div>
      </div>
    );
  }

  const toAnswer = alerts.filter((a) => a.status !== "Resolved");
  const serious = toAnswer.filter((a) => a.severity === "critical").length;
  const headline = summary?.status === "stopped" ? "Quality control could not judge the records; the reason is below."
    : toAnswer.length === 0 ? "Nothing needs an answer. No month lies outside its usual range."
      : `${toAnswer.length} ${toAnswer.length === 1 ? "thing needs" : "things need"} an answer: ${serious} serious, ${toAnswer.length - serious} worth a look.`;

  /* ── Active chart data ────────────────────────────────── */

  const currentChart = charts.find((c) => c.metric === activeChart) ?? charts[0];

  /* ─── Render ──────────────────────────────────────────── */

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="ov-reveal ov-stagger-1 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Lab quality</h2>
          <p className="text-muted-foreground">
            <span className="text-base font-semibold text-[var(--foreground)]" data-qc="headline">{headline}</span>
          </p>
          {summary?.data_source && <p className="mt-1 text-xs text-muted-foreground">Computed from {summary.data_source}</p>}
        </div>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <Button variant="outline" size="sm" onClick={fetchAll} disabled={running}>
            <RefreshCw className={`mr-2 h-4 w-4 ${running ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          {canActOnAlerts && <Button size="sm" onClick={() => runPipeline(false)} disabled={running}>
            {running ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Activity className="mr-2 h-4 w-4" />
            )}
            Run quality control
          </Button>}
        </div>
      </div>

      {error && (
        <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {selfTest && (
        <div role="status" className="rounded-md border border-[var(--border)] bg-[var(--card)] p-3 text-sm text-[var(--foreground)]">
          {selfTest}
        </div>
      )}

      {running && <Working label="Reading the records and running the three methods" />}
      {/* SRS FR8.8: a run with too little data stops, and says why. */}
      {summary?.status === "stopped" && (
        <div role="status" data-qc="stopped" className="rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-4 text-sm text-[#5c440d]">
          <p className="font-semibold">Quality control stopped</p>
          <p className="mt-1">{summary.reason}</p>
          <p className="mt-1">The charts and the laboratory's rates below are shown for reading; no alert is raised from them.</p>
        </div>
      )}

      {/* SRS FR8.1 (Phase 6): the laboratory's own rates, first and in words; then what needs an answer (DEC-149). */}
      <LabQualityPanel />
      <QcAlertCards alerts={alerts} canAct={canActOnAlerts} staff={staff} stopped={summary?.status === "stopped"} onChanged={() => void reloadAlerts()} />
      <details className="space-y-6" data-qc="details">
        <summary className="cursor-pointer text-sm font-semibold text-[var(--foreground)]">The details: methods, control charts, every figure and the runs</summary>
        <div className="mt-4 space-y-6">
        <p className="text-sm text-[#3F4758]">
          Months that are unlike the records' own baseline, seen by three methods: a robust z-score, EWMA with CUSUM, and an Isolation Forest. A finding says what is unusual, never why.
        </p>
        {canActOnAlerts && <Button variant="outline" size="sm" onClick={() => runPipeline(true)} disabled={running}>Self-test</Button>}
      {/* Summary Cards */}
      {summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="ov-reveal ov-stagger-1 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Total Records</CardDescription>
              <CardTitle className="text-3xl">{summary.total_records.toLocaleString()}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">
                {summary.observations ?? summary.total_batches} operator months on record, of {summary.observations_required ?? 12} needed; {summary.total_batches} with enough cases to judge
              </p>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-2 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Operator months flagged</CardDescription>
              <CardTitle className="text-3xl">
                {summary.operators_hidden || summary.status === "stopped" ? "—" : summary.anomalous_batches}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">
                {/* SRS AIG-4: the rate with what it is out of. */}
                {summary.operators_hidden ? "For administrators (FR7.27)"
                  : summary.status === "stopped" ? "Nothing was assessed: the run stopped"
                    : `${pct(summary.anomaly_rate)} of ${summary.total_batches} operator months assessed`}
              </p>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-3 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Alerts</CardDescription>
              <CardTitle className="text-3xl">{summary.total_alerts}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">
                {alerts.filter((a) => a.severity === "critical").length} critical,{" "}
                {alerts.filter((a) => a.severity === "warning").length} warning
              </p>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-4 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Operators assessed</CardDescription>
              <CardTitle className="text-3xl">{summary.technicians_analyzed}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">
                {summary.months_analyzed} months · {summary.protocols_analyzed} protocols
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {summary && (
        <Panel title="What this is measured against" description={summary.run_key ? `Run key ${summary.run_key}: the same records under the same settings have the same key.` : undefined}>
          <div className="space-y-2 text-sm text-[#2E3645]" data-qc="measured-against">
            <p>Baseline: {summary.baseline ?? "not stated"}. Known seasons: {summary.seasons ?? "none declared"}.</p>
            {(summary.confound ?? []).map((c) => <p key={c.group} data-qc-confound={c.strong ? "strong" : "weak"}>Before any alert about an operator ({c.group}): {c.text}</p>)}
            {summary.model_drift && <p data-qc="model-drift">Pregnancy estimate: {summary.model_drift}</p>}
            {(summary.notes ?? []).map((n) => <p key={n} className="text-xs text-[#3F4758]">{n}</p>)}
            <details className="text-xs"><summary className="cursor-pointer text-[#3F4758]">Thresholds and model settings</summary>
              <div className="mt-2"><RunSettings settings={summary.settings ?? {}} /></div></details>
          </div>
        </Panel>
      )}

      {/* Control Charts Section */}
      {charts.length > 0 && currentChart && (
        <Card className="ov-reveal ov-stagger-5 ov-hover-lift">
          <CardHeader>
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Activity className="h-5 w-5" />
                  Control Charts
                </CardTitle>
                <CardDescription>
                  The programme's months in order: EWMA for gradual drift, CUSUM for small sustained shifts
                </CardDescription>
              </div>
              <div className="flex flex-wrap gap-1">
                {charts.map((c) => (
                  <Button
                    key={c.metric}
                    variant={activeChart === c.metric ? "default" : "outline"}
                    size="sm"
                    onClick={() => setActiveChart(c.metric)}
                  >
                    {c.metric.replace(/_/g, " ")}
                  </Button>
                ))}
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {/* A control chart tests each point against a baseline estimated
                from the series itself, so a handful of periods makes it flag
                its own noise. Saying so beats drawing an empty axis that reads
                as a process in control. */}
            {currentChart.status === "insufficient_history" && (
              <div className="mb-6 rounded-lg border border-[#7a5a12]/30 bg-[#7a5a12]/10 p-4">
                <p className="text-sm font-medium text-[#7a5a12]">
                  Not enough history to run a control chart
                </p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {currentChart.metric.replace(/_/g, " ")} has{" "}
                  {currentChart.periods_available ?? 0} month
                  {currentChart.periods_available === 1 ? "" : "s"} of data;{" "}
                  {currentChart.periods_required ?? 8} are needed before a
                  baseline means anything. Below that, the chart flags ordinary
                  month-to-month variation as an excursion.
                </p>
              </div>
            )}

            {/* EWMA Chart (text-based visualization) */}
            <div className="mb-6">
              <h4 className="mb-3 text-sm font-medium">EWMA — {currentChart.metric.replace(/_/g, " ")}</h4>
              {currentChart.ewma.length > 0 ? (
                <div className="overflow-x-auto">
                  <div className="flex items-end gap-1" style={{ minHeight: 120 }}>
                    {currentChart.ewma.map((point, i) => {
                      const range = point.ucl - point.lcl || 1;
                      const normalizedHeight = Math.max(
                        10,
                        Math.min(100, ((point.ewma - point.lcl) / range) * 100)
                      );
                      return (
                        <div
                          key={i}
                          className="group relative flex flex-col items-center"
                          title={`Period: ${currentChart.periods[i] ?? i}\nValue: ${point.value.toFixed(3)}\nEWMA: ${point.ewma.toFixed(3)}\nUCL: ${point.ucl.toFixed(3)}\nLCL: ${point.lcl.toFixed(3)}`}
                        >
                          <div
                            className={`w-3 rounded-t transition-colors ${
                              point.out_of_control
                                ? "bg-[#9d3730]"
                                : "bg-primary opacity-70"
                            }`}
                            style={{ height: `${normalizedHeight}px` }}
                          />
                          {point.out_of_control && (
                            <div className="absolute -top-4">
                              <AlertTriangle className="h-3 w-3 text-[#9d3730]" />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                  <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">
                    <span>{currentChart.periods[0]}</span>
                    <span>{currentChart.periods[currentChart.periods.length - 1]}</span>
                  </div>
                  <div className="mt-2 flex gap-4 text-xs text-muted-foreground">
                    <span>
                      UCL: {currentChart.ewma[0]?.ucl.toFixed(3)}
                    </span>
                    <span>
                      Target: {currentChart.ewma[0]?.target.toFixed(3)}
                    </span>
                    <span>
                      LCL: {currentChart.ewma[0]?.lcl.toFixed(3)}
                    </span>
                    <span className="text-[#9d3730]">
                      ▲ = Out of control ({currentChart.ewma.filter((p) => p.out_of_control).length})
                    </span>
                  </div>
                </div>
              ) : (
                currentChart.status !== "insufficient_history" && (
                  <p className="text-sm text-muted-foreground">No EWMA data available</p>
                )
              )}
            </div>

            {/* CUSUM Chart */}
            <div>
              <h4 className="mb-3 text-sm font-medium">CUSUM — {currentChart.metric.replace(/_/g, " ")}</h4>
              {currentChart.cusum.length > 0 ? (
                <div className="overflow-x-auto">
                  <div className="flex items-end gap-1" style={{ minHeight: 80 }}>
                    {currentChart.cusum.map((point, i) => {
                      const maxThresh = Math.max(point.threshold_pos, Math.abs(point.threshold_neg)) || 1;
                      const posH = Math.min(60, (Math.abs(point.cusum_pos) / maxThresh) * 60);
                      const negH = Math.min(60, (Math.abs(point.cusum_neg) / maxThresh) * 60);
                      return (
                        <div
                          key={i}
                          className="group relative flex flex-col items-center"
                          title={`Period: ${currentChart.periods[i] ?? i}\nC+: ${point.cusum_pos.toFixed(3)}\nC-: ${point.cusum_neg.toFixed(3)}${point.shift_detected ? "\n⚠ SHIFT DETECTED (" + point.shift_direction + ")" : ""}`}
                        >
                          <div
                            className={`w-1.5 rounded-t ${
                              point.shift_detected ? "bg-[#9d3730]" : "bg-[#35748a]"
                            }`}
                            style={{ height: `${Math.max(2, posH)}px` }}
                          />
                          <div
                            className={`w-1.5 rounded-b ${
                              point.shift_detected ? "bg-[#7a5a12]" : "bg-[#94A9BE]"
                            }`}
                            style={{ height: `${Math.max(2, negH)}px` }}
                          />
                        </div>
                      );
                    })}
                  </div>
                  <div className="mt-2 flex gap-4 text-xs text-muted-foreground">
                    <span className="text-[#1f5468]">■ C+ (positive shift)</span>
                    <span className="text-[#35748a]">■ C− (negative shift)</span>
                    <span className="text-[#9d3730]">
                      Shifts detected: {currentChart.cusum.filter((p) => p.shift_detected).length}
                    </span>
                  </div>
                </div>
              ) : (
                currentChart.status !== "insufficient_history" && (
                  <p className="text-sm text-muted-foreground">No CUSUM data available</p>
                )
              )}
            </div>
          </CardContent>
        </Card>
      )}

      <QcAlertsTable alerts={alerts} hidden={hiddenAlerts} stopped={summary?.status === "stopped"} />
      {/* SRS FR8.4, FR7.27: operators beside what their own cases predict, for administrators only. */}
      {seesOperators ? <TechnicianFairUse /> : (
        <Panel title="Operators">
          <p className="text-sm text-[#3F4758]" data-qc="operators-hidden">Operators are compared for administrators only, adjusted for the cases each had (SRS FR7.27).</p>
        </Panel>
      )}
      <QcRunsPanel reloadKey={runsRead} />
      {summary?.too_few_cases && <TooFewCases few={summary.too_few_cases} />}
        </div>
      </details>
    </div>
  );
}

/** SRS FR8.13, AT-50: what was too small to judge is named, so its absence from the flags is not read as "fine". */
function TooFewCases({ few }: { few: NonNullable<QCSummary["too_few_cases"]> }) {
  const groups: [string, FewCases[]][] = [["Technicians", few.technicians], ["Protocols", few.protocols],
    ["A technician's month", few.technician_months], ["A laboratory operator's month", few.laboratory_operator_months ?? []],
    ["A culture medium's month", few.media_months ?? []]];
  const any = groups.some(([, list]) => list.length > 0);
  return (
    <Card data-qc="too-few-cases">
      <CardHeader>
        <CardTitle>Too few cases</CardTitle>
        <CardDescription>
          Fewer than {few.minimum} transfers: left out of the anomaly flags, because so few cases cannot show a real
          difference. Their absence from the alerts above says nothing about them.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {!any ? <p className="text-muted-foreground">Every group had at least {few.minimum} transfers.</p> : groups
          .filter(([, list]) => list.length > 0)
          .map(([title, list]) => (
            <p key={title}>
              <span className="font-semibold">{title}:</span>{" "}
              {list.map((g) => `${g.name} (${g.cases})`).join(", ")}
            </p>
          ))}
      </CardContent>
    </Card>
  );
}

function isQcSummary(v: unknown): v is QCSummary {
  if (!v || typeof v !== "object") return false;
  const x = v as Record<string, unknown>;
  return (
    typeof x.total_records === "number" &&
    typeof x.total_batches === "number" &&
    typeof x.total_alerts === "number" &&
    (typeof x.anomaly_rate === "number" || x.anomaly_rate === null)
  );
}
