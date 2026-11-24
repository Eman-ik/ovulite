import { AlertCircle, AlertTriangle } from "lucide-react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { fmtDate } from "@/lib/format";
import { QcAlertState, type AlertState, type StaffMember } from "./QcAlertState";

/** One finding (SRS FR8.3): its subject, measure, month, value and expected range, and the methods that signalled it. */
export interface QCAlert extends AlertState {
  alert_type: string;
  entity_type: string;
  entity_id: string;
  entity: string | null;
  severity: string;
  metric: string;
  metric_label: string | null;
  metric_value: number | null;
  baseline_value: number | null;
  expected_low: number | null;
  expected_high: number | null;
  is_rate: boolean | null;
  cases: number | null;
  description: string;
  period: string | null;
  continues_to: string | null;
  methods: string[];
  signals: string[];
  cautions: string[];
  run_key: string | null;
  first_run_key: string | null;
  first_raised_at: string | null;
}

const figure = (v: number | null, rate: boolean | null) => (v == null ? null : rate ? `${(v * 100).toFixed(1)}%` : v.toFixed(2));

function expectedRange(a: QCAlert): string | null {
  const low = figure(a.expected_low, a.is_rate);
  const high = figure(a.expected_high, a.is_rate);
  if (low && high) return `${low} to ${high}`;
  if (high) return `at most ${high}`;
  if (low) return `at least ${low}`;
  return null;
}

/** SRS FR8.3: Critical when at least two of the three methods agree, Warning when one signals. A word, not a colour. */
function Severity({ value }: { value: string }) {
  return value === "critical"
    ? <StatusBadge tone="negative"><AlertCircle className="mr-1 inline h-3 w-3" aria-hidden />Critical</StatusBadge>
    : <StatusBadge tone="warning"><AlertTriangle className="mr-1 inline h-3 w-3" aria-hidden />Warning</StatusBadge>;
}

/** The sortable alerts table (SRS FR8.4). Every alert says what is expected and which methods saw it, never why. */
export function QcAlertsTable({ alerts, hidden, canAct, staff, onChanged, stopped }: {
  alerts: QCAlert[]; hidden: boolean; canAct: boolean; staff: StaffMember[]; onChanged: () => void; stopped: boolean;
}) {
  const columns: Column<QCAlert>[] = [
    { key: "severity", header: "Severity", value: (a) => (a.severity === "critical" ? "0 Critical" : "1 Warning"), cell: (a) => <Severity value={a.severity} /> },
    { key: "entity", header: "Subject", value: (a) => a.entity ?? a.entity_id, cell: (a) => <span className="font-medium">{a.entity ?? a.entity_id}</span> },
    { key: "metric", header: "Measure", value: (a) => a.metric_label ?? a.metric.replace(/_/g, " ") },
    { key: "period", header: "Month", value: (a) => a.period ?? "", cell: (a) => `${a.period ?? "—"}${a.continues_to ? ` to ${a.continues_to}` : ""}` },
    { key: "value", header: "Value", align: "right", value: (a) => a.metric_value, cell: (a) => figure(a.metric_value, a.is_rate) ?? "—" },
    { key: "expected", header: "Expected range", align: "right", value: (a) => expectedRange(a), cell: (a) => expectedRange(a) ?? "not recorded" },
    { key: "methods", header: "Signalled by", value: (a) => a.methods.join(", "), className: "whitespace-normal min-w-[9rem]",
      cell: (a) => (a.methods.length ? `${a.methods.join(", ")}${a.entity_type === "prediction_model" ? "" : ` (${a.methods.length} of 3)`}` : a.alert_type.replace(/_/g, " ")) },
    { key: "detail", header: "What it says", value: (a) => `${a.description} ${a.cautions.join(" ")}`, className: "whitespace-normal min-w-[18rem]",
      cell: (a) => (
        <div className="space-y-1 text-xs text-[#2E3645]">
          <p>{a.description}</p>
          {a.cautions.map((c) => <p key={c} className="text-[#5c440d]" data-qc-caution>{c}</p>)}
          {a.signals.length > 0 && (
            <details>
              <summary className="cursor-pointer text-[#3F4758]">What each method saw</summary>
              <ul className="mt-1 list-disc pl-4 text-[#3F4758]">{a.signals.map((s) => <li key={s}>{s}</li>)}</ul>
            </details>
          )}
        </div>
      ) },
    { key: "raised", header: "First raised", value: (a) => a.first_raised_at ?? "", className: "whitespace-normal",
      cell: (a) => (a.first_run_key ? `${fmtDate(a.first_raised_at)} (${a.first_run_key})` : "in no kept run yet") },
    { key: "status", header: "Status", value: (a) => a.status ?? "Open",
      cell: (a) => <QcAlertState alert={a} canAct={canAct} staff={staff} onChanged={onChanged} /> },
  ];
  return (
    <Panel
      title="QC Alerts"
      description="Critical when at least two of the three methods agree, Warning when one signals. An alert stays Open until an administrator acknowledges it; a new run replaces only Open alerts and never raises the same finding twice."
    >
      <DataTable caption="Quality control alerts" rows={alerts} columns={columns} rowKey={(a) => a.fingerprint ?? `${a.entity_id}-${a.metric}-${a.period}`}
        initialSort={{ key: "severity", dir: "asc" }} exportName="qc-alerts" pageSize={25}
        emptyTitle={stopped ? "The run stopped, so no alert is raised" : "No finding"}
        emptyDescription={stopped ? "The reason is above." : "No month lies outside what the records' own baseline makes ordinary."} />
      {hidden && (
        <p className="mt-2 text-xs text-[#3F4758]" data-qc-operators-hidden>
          Alerts about a person's work are for administrators and researchers and are not listed here (SRS FR7.27).
        </p>
      )}
    </Panel>
  );
}
