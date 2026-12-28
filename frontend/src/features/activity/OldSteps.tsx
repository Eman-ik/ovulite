import { useState, type FormEvent } from "react";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { fmtDate } from "@/lib/format";
import { inputCls } from "@/lib/forms";
import { apiErrorMessage } from "@/lib/useApiQuery";

/** A step overdue for longer than the worklist's `old_after_days` (DEC-206, the review's #18). */
export interface OldStep { id: number; tag: string | null; step_name: string; due_date: string; protocol_name: string | null }

type Closed = { closed_enrollments: number; closed_cycles: number; refused: { kind: string; id: number; message: string }[] };

/**
 * The old overdue steps of a worklist list, folded below today's work so they no longer bury it. Whoever records the
 * cycles can close them together: each cycle (a synchronization enrolment, or an insemination protocol) ends once,
 * with the reason given, as it would one at a time (FR4.29, FR4.33). Nothing is closed without asking first.
 */
export function OldSteps({ kind, steps, days, canClose, onClosed }: {
  kind: "enrollment" | "cycle"; steps: OldStep[]; days: number; canClose: boolean; onClosed: () => void;
}) {
  const [closing, setClosing] = useState(false);
  const [reason, setReason] = useState("");
  const [outcome, setOutcome] = useState<"Not transferred" | "Cancelled">("Not transferred");
  const [saving, setSaving] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!steps.length) return null;
  const ids = [...new Set(steps.map((s) => s.id))];
  const what = kind === "enrollment" ? "synchronisation cycle" : "insemination protocol";
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 3) return setError("Give the reason, in three characters or more.");
    const ending = kind === "enrollment" ? `end ${outcome === "Cancelled" ? "Cancelled" : "Not transferred"}` : "stop";
    if (!confirmAction(`Close ${plural(ids.length, what)}? Each will ${ending}, with your reason; a closed one is not reopened.`)) return;
    setSaving(true);
    setError(null);
    try {
      const { data } = await api.post<Closed>("/vet/worklist/close-old", {
        reason: reason.trim(), ...(kind === "enrollment" ? { enrollment_ids: ids, enrollment_outcome: outcome } : { cycle_ids: ids }),
      });
      const done = data.closed_enrollments + data.closed_cycles;
      setSaid(`${plural(done, what)} closed.${data.refused.length ? ` ${data.refused.length} not closed: ${data.refused.map((r) => r.message).join("; ")}` : ""}`);
      setClosing(false);
      setReason("");
      onClosed();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <details className="mt-3 rounded-xl border border-[var(--border)] bg-white/60 p-3 text-sm" data-old-steps={kind}>
      <summary className="cursor-pointer font-medium text-[var(--foreground)]">
        {plural(steps.length, "step")} overdue more than {days} days ({plural(ids.length, what)})
      </summary>
      <ul className="mt-2 max-h-56 space-y-1 overflow-y-auto text-xs text-[#3F4758]">
        {steps.map((s) => (
          <li key={`${s.id}-${s.step_name}-${s.due_date}`}>
            <span className="font-mono">{s.tag ?? "—"}</span> · {s.step_name} · due {fmtDate(s.due_date)}{s.protocol_name ? ` · ${s.protocol_name}` : ""}
          </li>
        ))}
      </ul>
      {said && <p role="status" className="mt-2 text-xs text-[#3F4758]">{said}</p>}
      {canClose && !closing && (
        <button type="button" className="mt-2 h-8 rounded-lg border border-[#2E3645] px-3 text-xs font-semibold text-[#2E3645]" onClick={() => setClosing(true)} data-close-old={kind}>
          Close these {plural(ids.length, what)}
        </button>
      )}
      {canClose && closing && (
        <form onSubmit={submit} className="mt-2 grid gap-2" aria-label={`Close the old ${what}s`}>
          {kind === "enrollment" && (
            <label className="text-xs">Each cycle ends *
              <select className={inputCls} value={outcome} onChange={(e) => setOutcome(e.target.value as typeof outcome)}>
                <option value="Not transferred">Not transferred</option>
                <option value="Cancelled">Cancelled</option>
              </select>
            </label>
          )}
          <label className="text-xs">Reason *
            <input className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={500}
              placeholder="For example: imported cycles, the treatments were never recorded" />
          </label>
          {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
          <div className="flex gap-2">
            <button type="submit" disabled={saving} className="h-8 rounded-lg bg-[#2E3645] px-3 text-xs font-semibold text-[#EAF1F1] disabled:opacity-60">
              {saving ? "Closing…" : "Close them"}
            </button>
            <button type="button" className="h-8 rounded-lg border border-[var(--border)] bg-white px-3 text-xs" onClick={() => { setClosing(false); setError(null); }}>Cancel</button>
          </div>
        </form>
      )}
    </details>
  );
}
