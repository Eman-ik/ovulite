import { useState } from "react";
import api from "@/lib/api";
import { Button } from "@/components/ui/button";
import { fmtDateTime } from "@/lib/format";

/** An alert's lifecycle as the API reports it (SRS FR8.6, §3.12.10; migration 031). Open alerts are not stored. */
export interface AlertState {
  fingerprint?: string | null;
  status?: "Open" | "Acknowledged" | "Resolved";
  alert_id?: number | null;
  still_detected?: boolean | null;
  assigned_to?: string | null;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  acknowledgement_note?: string | null;
  resolved_by?: string | null;
  resolved_at?: string | null;
  resolution?: string | null;
}

export interface StaffMember {
  user_id: number;
  label: string;
}

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  return err instanceof Error ? err.message : "Request failed";
}

/**
 * Open → Acknowledged (optionally assigned to a member of staff) → Resolved, with who, when and how. Only
 * administrators act (FR8.7); everyone who reads QC sees the state. A new run replaces only Open alerts.
 */
export function QcAlertState({ alert, canAct, staff, onChanged }: {
  alert: AlertState;
  canAct: boolean;
  staff: StaffMember[];
  onChanged: () => void;
}) {
  const [mode, setMode] = useState<"idle" | "acknowledge" | "resolve">("idle");
  const [assignee, setAssignee] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = alert.status ?? "Open";

  const close = () => {
    setMode("idle");
    setText("");
    setAssignee("");
    setError("");
  };

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      if (mode === "acknowledge") {
        await api.post("/qc/alerts", {
          fingerprint: alert.fingerprint,
          assigned_to_user_id: assignee ? Number(assignee) : null,
          note: text.trim() || null,
        });
      } else {
        await api.post(`/qc/alerts/${alert.alert_id}/resolve`, { resolution: text.trim() });
      }
      close();
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-w-[11rem] space-y-1 text-xs" data-alert-status={status} data-fingerprint={alert.fingerprint ?? undefined}>
      <div>
        <span className="font-semibold">{status}</span>
        {alert.still_detected === false && <span className="ml-1 text-muted-foreground">(no longer detected)</span>}
      </div>
      {status !== "Open" && (
        <div className="text-muted-foreground">
          Acknowledged by {alert.acknowledged_by ?? "—"}, {fmtDateTime(alert.acknowledged_at)}
          {alert.assigned_to ? `; assigned to ${alert.assigned_to}` : ""}
        </div>
      )}
      {alert.acknowledgement_note && <div className="text-muted-foreground">Note: {alert.acknowledgement_note}</div>}
      {status === "Resolved" && (
        <div className="text-muted-foreground">
          Resolved by {alert.resolved_by ?? "—"}, {fmtDateTime(alert.resolved_at)}: {alert.resolution}
        </div>
      )}
      {canAct && mode === "idle" && status === "Open" && alert.fingerprint && (
        <Button size="sm" variant="outline" onClick={() => setMode("acknowledge")}>Acknowledge</Button>
      )}
      {canAct && mode === "idle" && status === "Acknowledged" && alert.alert_id != null && (
        <Button size="sm" variant="outline" onClick={() => setMode("resolve")}>Resolve</Button>
      )}
      {mode !== "idle" && (
        <form className="space-y-1" onSubmit={(e) => { e.preventDefault(); if (!busy && !(mode === "resolve" && text.trim().length < 3)) void submit(); }}>
          {mode === "acknowledge" && (
            <select aria-label="Assign to" value={assignee} onChange={(e) => setAssignee(e.target.value)}
              className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-1">
              <option value="">Not assigned</option>
              {staff.map((s) => <option key={s.user_id} value={s.user_id}>{s.label}</option>)}
            </select>
          )}
          <input aria-label={mode === "acknowledge" ? "Note (optional)" : "How it was resolved"} value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={mode === "acknowledge" ? "Note (optional)" : "How it was resolved"}
            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-1" />
          <div className="flex gap-1">
            <Button type="submit" size="sm" disabled={busy || (mode === "resolve" && text.trim().length < 3)}>
              {mode === "acknowledge" ? "Confirm" : "Mark resolved"}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={close}>Cancel</Button>
          </div>
        </form>
      )}
      {error && <div role="alert" className="text-[#9d3730]">{error}</div>}
    </div>
  );
}
