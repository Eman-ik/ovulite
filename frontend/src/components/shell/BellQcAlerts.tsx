import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { QcAlertState, type AlertState } from "@/components/common/QcAlertState";
import { qcFigure, qcTitle, usualRange, type QcFinding } from "@/lib/qcWords";

type Finding = QcFinding & AlertState;
const FIRST = 3;

/** The quality-control findings to answer, in the bell, each with its answer (owner, 25 November, DEC-149). Administrators only. */
export function BellQcAlerts({ onLeave }: { onLeave: () => void }) {
  const [alerts, setAlerts] = useState<Finding[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [read, setRead] = useState(0);
  useEffect(() => {
    let cancelled = false;
    api.get<{ alerts?: Finding[] }>("/qc/anomalies")
      .then((r) => { if (!cancelled) setAlerts((r.data.alerts ?? []).filter((a) => a.status !== "Resolved")); })
      .catch((e: unknown) => { if (!cancelled) setError(e instanceof Error ? e.message : "The quality alerts could not be read."); });
    return () => { cancelled = true; };
  }, [read]);
  const list = [...alerts].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "critical" ? -1 : 1)).slice(0, FIRST);
  if (error) return <p role="alert" className="px-2 py-2 text-xs text-[#9d3730]">{error}</p>;
  if (!list.length) return null;
  return (
    <div className="border-t border-[var(--border)]" data-bell-qc>
      {list.map((a) => (
        <div key={a.fingerprint ?? qcTitle(a)} className="space-y-1.5 px-2 py-2.5">
          <p className="text-sm font-medium text-[var(--foreground)]">{qcTitle(a)}</p>
          <p className="text-xs text-[#3F4758]">{qcFigure(a.metric_value, a.is_rate) ?? "—"}{usualRange(a) ? `; usually ${usualRange(a)}` : ""}</p>
          <QcAlertState alert={a} canAct staff={[]} steps={false} onChanged={() => setRead((n) => n + 1)} />
        </div>
      ))}
      {alerts.length > FIRST && (
        <Link to="/quality" onClick={onLeave} className="block px-2 pb-2.5 text-xs font-semibold underline underline-offset-4">All {alerts.length} quality alerts</Link>
      )}
    </div>
  );
}
