import { useState } from "react";
import api from "@/lib/api";
import { Button } from "@/components/ui/button";
import { fmtDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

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

/** The SRS's states in plain words: Open, Acknowledged, Resolved. */
export const STATE_WORDS = { Open: "New", Acknowledged: "Being looked at", Resolved: "Closed" } as const;
const STEPS = ["Open", "Acknowledged", "Resolved"] as const;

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
 * New, being looked at (optionally given to a member of staff), closed, with who, when and what was done. Only
 * administrators act (FR8.7); everyone who reads QC sees the state. A new run replaces only new alerts. Enter saves.
 */
export function QcAlertState({ alert, canAct, staff, onChanged, steps = true }: {
  alert: AlertState;
  canAct: boolean;
  staff: StaffMember[];
  onChanged: () => void;
  /** The three steps above the buttons; left out where there is little room. */
  steps?: boolean;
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
    <div className="min-w-[11rem] space-y-1.5 text-xs" data-alert-status={status} data-fingerprint={alert.fingerprint ?? undefined}>
      <div className="font-semibold text-[#2E3645]">{STATE_WORDS[status]}{alert.still_detected === false && <span className="ml-1 font-normal text-[#3F4758]">(no longer detected)</span>}</div>
      {steps && (
        <ol className="flex gap-1" aria-hidden>
          {STEPS.map((s) => <li key={s} className={cn("h-1.5 flex-1 rounded-full", STEPS.indexOf(s) <= STEPS.indexOf(status) ? "bg-[#5f8fc4]" : "bg-[#D6E2EB]")} />)}
        </ol>
      )}
      {status !== "Open" && (
        <div className="text-[#3F4758]">
          Taken by {alert.acknowledged_by ?? "—"}, {fmtDateTime(alert.acknowledged_at)}
          {alert.assigned_to ? `; assigned to ${alert.assigned_to}` : ""}
        </div>
      )}
      {alert.acknowledgement_note && <div className="text-[#3F4758]">Note: {alert.acknowledgement_note}</div>}
      {status === "Resolved" && (
        <div className="text-[#3F4758]">
          Closed by {alert.resolved_by ?? "—"}, {fmtDateTime(alert.resolved_at)}: {alert.resolution}
        </div>
      )}
      {canAct && mode === "idle" && status === "Open" && alert.fingerprint && (
        <Button size="sm" onClick={() => setMode("acknowledge")}>I am looking at it</Button>
      )}
      {canAct && mode === "idle" && status === "Acknowledged" && alert.alert_id != null && (
        <Button size="sm" onClick={() => setMode("resolve")}>Close it</Button>
      )}
      {mode !== "idle" && (
        <form className="space-y-1.5" onSubmit={(e) => { e.preventDefault(); if (!busy && !(mode === "resolve" && text.trim().length < 3)) void submit(); }}>
          {mode === "acknowledge" && staff.length > 0 && (
            <select aria-label="Assign to" value={assignee} onChange={(e) => setAssignee(e.target.value)}
              className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-1">
              <option value="">Not assigned to anyone</option>
              {staff.map((s) => <option key={s.user_id} value={s.user_id}>{s.label}</option>)}
            </select>
          )}
          <input aria-label={mode === "acknowledge" ? "Note (optional)" : "What you did"} value={text} autoFocus
            onChange={(e) => setText(e.target.value)}
            placeholder={mode === "acknowledge" ? "Note (optional), then Enter" : "What you found and did, then Enter"}
            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-1" />
          <div className="flex gap-1">
            <Button type="submit" size="sm" disabled={busy || (mode === "resolve" && text.trim().length < 3)}>
              {mode === "acknowledge" ? "Save" : "Close it"}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={close}>Cancel</Button>
          </div>
        </form>
      )}
      {error && <div role="alert" className="text-[#9d3730]">{error}</div>}
    </div>
  );
}
