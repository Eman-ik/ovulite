import { confirmAction } from "@/lib/confirmAction";
import { LabQualityPanel } from "./LabQualityPanel";
import { useState, useEffect, useCallback } from "react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { QcAlertState, type AlertState, type StaffMember } from "./QcAlertState";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Shield,
  AlertTriangle,
  AlertCircle,
  Info,
  Activity,
  Users,
  RefreshCw,
  Loader2,
  TrendingUp,
  TrendingDown,
  Minus,
} from "lucide-react";

/* ─── Types ─────────────────────────────────────────────── */

interface QCAlert extends AlertState {
  alert_type: string;
  entity_type: string;
  entity_id: string;
  severity: string;
  metric: string;
  metric_value: number | null;
  baseline_value: number | null;
  description: string;
  period: string | null;
  timestamp: string | null;
}

interface QCSummary {
  total_records: number;
  total_batches: number;
  anomalous_batches: number;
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
  } | null;
}

interface FewCases { name: string; cases: number }

interface TechnicianStats {
  technician_name: string;
  transfer_count: number;
  pregnancy_rate: number | null;
  avg_cl_measure: number | null;
  std_cl_measure: number | null;
  avg_embryo_grade: number | null;
  avg_bc_score: number | null;
  preg_rate_vs_mean: number | null;
}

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

/* ─── Constants ─────────────────────────────────────────── */

const SEVERITY_CONFIG: Record<
  string,
  { icon: typeof AlertCircle; color: string; badge: "destructive" | "default" | "secondary" }
> = {
  critical: { icon: AlertCircle, color: "text-[#9d3730]", badge: "destructive" },
  warning: { icon: AlertTriangle, color: "text-yellow-500", badge: "default" },
  info: { icon: Info, color: "text-[#1f5468]", badge: "secondary" },
};

/* ─── Page Component ────────────────────────────────────── */

export default function QCDashboardPage() {
  const [summary, setSummary] = useState<QCSummary | null>(null);
  const [alerts, setAlerts] = useState<QCAlert[]>([]);
  const [technicians, setTechnicians] = useState<TechnicianStats[]>([]);
  const [charts, setCharts] = useState<ControlChart[]>([]);
  const [globalPregRate, setGlobalPregRate] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The detector's synthetic self-test reports here; it never changes the figures on the page.
  const [selfTest, setSelfTest] = useState<string | null>(null);
  const [activeChart, setActiveChart] = useState<string>("pregnancy_rate");
  // Only administrators acknowledge and resolve alerts (SRS FR8.6, FR8.7; migration 031).
  const { user } = useAuth();
  const canActOnAlerts = getPermissions(user?.role).canManageUsers;
  const [staff, setStaff] = useState<StaffMember[]>([]);

  /* ── Data fetching ────────────────────────────────────── */

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, alertRes, techRes, chartRes] = await Promise.all([
        api.get("/qc/summary"),
        api.get("/qc/anomalies"),
        api.get("/qc/technicians"),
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
      setTechnicians(
        Array.isArray((techRes.data as { technicians?: unknown }).technicians)
          ? (techRes.data as { technicians: TechnicianStats[] }).technicians
          : []
      );
      setGlobalPregRate(
        typeof (techRes.data as { global_pregnancy_rate?: unknown }).global_pregnancy_rate === "number"
          ? (techRes.data as { global_pregnancy_rate: number }).global_pregnancy_rate
          : null
      );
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
        : "Run quality control on the current records now? The run is recorded in the audit trail.")) return;
      setRunning(true);
      try {
        const res = await api.post<{ note?: string }>(`/qc/run?with_synthetic=${withSynthetic}`);
        setSelfTest(withSynthetic ? res.data.note ?? "Synthetic self-test complete; the figures shown are unchanged." : null);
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

  const fmt = (v: number | null | undefined, decimals = 1) =>
    v != null ? v.toFixed(decimals) : "—";

  const pct = (v: number | null | undefined) =>
    v != null ? `${(v * 100).toFixed(1)}%` : "—";

  const trendIcon = (val: number | null) => {
    if (val == null) return <Minus className="h-3 w-3 text-muted-foreground" />;
    if (val > 0.02)
      return <TrendingUp className="h-3 w-3 text-green-500" />;
    if (val < -0.02)
      return <TrendingDown className="h-3 w-3 text-[#9d3730]" />;
    return <Minus className="h-3 w-3 text-muted-foreground" />;
  };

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

  /* ── Active chart data ────────────────────────────────── */

  const currentChart = charts.find((c) => c.metric === activeChart) ?? charts[0];

  /* ─── Render ──────────────────────────────────────────── */

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="ov-reveal ov-stagger-1 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Lab QC & Anomaly Detection</h2>
          <p className="text-muted-foreground">
            Monitor quality control metrics, detect anomalies, and track technician performance
          </p>
          {summary?.data_source && <p className="mt-1 text-xs text-muted-foreground">Computed from {summary.data_source}</p>}
        </div>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <Button variant="outline" size="sm" onClick={fetchAll} disabled={running}>
            <RefreshCw className={`mr-2 h-4 w-4 ${running ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button size="sm" onClick={() => runPipeline(false)} disabled={running}>
            {running ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Activity className="mr-2 h-4 w-4" />
            )}
            Run Pipeline
          </Button>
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
                {summary.total_batches} batches analyzed
              </p>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-2 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Anomalies Detected</CardDescription>
              <CardTitle className="text-3xl text-destructive">
                {summary.anomalous_batches}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">
                {/* SRS AIG-4: the rate with what it is out of. */}
                {pct(summary.anomaly_rate)} of {summary.total_batches} technician-months assessed
              </p>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-3 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Active Alerts</CardDescription>
              <CardTitle className="text-3xl">{summary.total_alerts}</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex gap-2">
                {alerts.filter((a) => a.severity === "critical").length > 0 && (
                  <Badge variant="destructive">
                    {alerts.filter((a) => a.severity === "critical").length} critical
                  </Badge>
                )}
                {alerts.filter((a) => a.severity === "warning").length > 0 && (
                  <Badge>
                    {alerts.filter((a) => a.severity === "warning").length} warning
                  </Badge>
                )}
              </div>
            </CardContent>
          </Card>

          <Card className="ov-reveal ov-stagger-4 ov-hover-lift">
            <CardHeader className="pb-2">
              <CardDescription>Technicians</CardDescription>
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
                  EWMA and CUSUM statistical process control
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
                                ? "bg-red-500"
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
                              point.shift_detected ? "bg-red-500" : "bg-blue-400"
                            }`}
                            style={{ height: `${Math.max(2, posH)}px` }}
                          />
                          <div
                            className={`w-1.5 rounded-b ${
                              point.shift_detected ? "bg-orange-500" : "bg-blue-300"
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

      {/* Alerts Table */}
      <Card className="ov-reveal ov-stagger-5 ov-hover-lift">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5" />
            QC Alerts
          </CardTitle>
          <CardDescription>
            Anomalies detected by Isolation Forest and control chart violations. An alert stays Open until an
            administrator acknowledges it; a new run replaces only Open alerts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {alerts.length === 0 ? (
            <p className="py-8 text-center text-muted-foreground">
              No alerts detected. Run the QC pipeline to analyze data.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[100px]">Severity</TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead>Entity</TableHead>
                  <TableHead>Period</TableHead>
                  <TableHead>Description</TableHead>
                  <TableHead className="text-right">Value</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {alerts.slice(0, 50).map((alert, i) => {
                  const sev = SEVERITY_CONFIG[alert.severity] ?? SEVERITY_CONFIG.info;
                  const SevIcon = sev.icon;
                  return (
                    <TableRow key={alert.fingerprint ?? i}>
                      <TableCell>
                        <Badge variant={sev.badge} className="gap-1">
                          <SevIcon className="h-3 w-3" />
                          {alert.severity}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-xs font-mono">
                        {alert.alert_type.replace(/_/g, " ")}
                      </TableCell>
                      <TableCell className="font-medium">{alert.entity_id}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {alert.period ?? "—"}
                      </TableCell>
                      <TableCell className="max-w-xs truncate text-sm">
                        {alert.description}
                      </TableCell>
                      <TableCell className="text-right font-mono">
                        {alert.metric_value != null ? alert.metric_value.toFixed(3) : "—"}
                      </TableCell>
                      <TableCell>
                        <QcAlertState alert={alert} canAct={canActOnAlerts} staff={staff} onChanged={() => void reloadAlerts()} />
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Technician Stats */}
      <Card className="ov-reveal ov-stagger-5 ov-hover-lift">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Users className="h-5 w-5" />
            Technician Performance
          </CardTitle>
          <CardDescription>
            Per-technician QC metrics compared to global average
            {globalPregRate != null && (
              <span className="ml-2 font-medium">
                (PC1 pregnancy rate over every transfer with a result: {pct(globalPregRate)}
                {summary?.transfers_with_result != null ? `, n=${summary.transfers_with_result}` : ""})
              </span>
            )}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {technicians.length === 0 ? (
            <p className="py-8 text-center text-muted-foreground">
              No technician data available.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Technician</TableHead>
                  <TableHead className="text-right">Transfers</TableHead>
                  <TableHead className="text-right">Preg. Rate</TableHead>
                  <TableHead className="text-right">vs Mean</TableHead>
                  <TableHead className="text-right">Avg CL (mm)</TableHead>
                  <TableHead className="text-right">Std CL</TableHead>
                  <TableHead className="text-right">Avg Grade</TableHead>
                  <TableHead className="text-right">Avg BC</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {technicians.map((tech) => (
                  <TableRow key={tech.technician_name}>
                    <TableCell className="font-medium">{tech.technician_name}</TableCell>
                    <TableCell className="text-right">{tech.transfer_count}</TableCell>
                    <TableCell className="text-right">{pct(tech.pregnancy_rate)}</TableCell>
                    <TableCell className="text-right">
                      <span className="inline-flex items-center gap-1">
                        {trendIcon(tech.preg_rate_vs_mean)}
                        {tech.preg_rate_vs_mean != null
                          ? `${(tech.preg_rate_vs_mean * 100).toFixed(1)}pp`
                          : "—"}
                      </span>
                    </TableCell>
                    <TableCell className="text-right">{fmt(tech.avg_cl_measure)}</TableCell>
                    <TableCell className="text-right">{fmt(tech.std_cl_measure, 2)}</TableCell>
                    <TableCell className="text-right">{fmt(tech.avg_embryo_grade)}</TableCell>
                    <TableCell className="text-right">{fmt(tech.avg_bc_score)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {summary?.too_few_cases && <TooFewCases few={summary.too_few_cases} />}
      {/* SRS FR8.1 (Phase 6): the laboratory's own rates, beside the transfers' quality control. */}
      <LabQualityPanel />
    </div>
  );
}

/** SRS FR8.13, AT-50: what was too small to judge is named, so its absence from the flags is not read as "fine". */
function TooFewCases({ few }: { few: NonNullable<QCSummary["too_few_cases"]> }) {
  const groups: [string, FewCases[]][] = [["Technicians", few.technicians], ["Protocols", few.protocols],
    ["A technician's month", few.technician_months]];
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
