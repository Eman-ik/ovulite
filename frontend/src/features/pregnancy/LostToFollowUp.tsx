import { confirmAction } from "@/lib/confirmAction";
import { useCallback, useEffect, useState } from "react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { useUnsavedWork } from "@/lib/unsavedWork";
import type { ETTransfer } from "@/lib/types";

// DEC-186: Failed is a transfer whose embryo was not deposited, recorded on the transfer's own day.
const REASONS: [string, string][] = [["Sold", "Sold"], ["Died", "Died"], ["Moved", "Moved"], ["Other", "Other"],
  ["Failed", "Transfer failed: embryo not deposited"]];

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  return err instanceof Error ? err.message : "Request failed";
}

/** Today in the browser's own time zone, as a date input wants it. */
function localToday(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/**
 * Lost to follow-up (SRS FR4.20, migration 033): the recipient could not be checked (sold, died, moved). It is kept
 * apart from Open, left out of every rate and counted on its own; it takes no check. Only an administrator clears
 * it, as a correction with a reason (FR2.46).
 */
export function LostToFollowUp({ transferId, hasResult, canWrite, onChanged }: {
  transferId: number;
  hasResult: boolean;
  canWrite: boolean;
  onChanged: () => void;
}) {
  const { user } = useAuth();
  const isAdmin = getPermissions(user?.role).canManageUsers;
  const [transfer, setTransfer] = useState<ETTransfer | null>(null);
  const blank = () => ({ lost_on: localToday(), reason: "", note: "" });
  const [form, setForm] = useState(blank);
  // SRS USE-12: asked about before leaving, and kept as a draft for this transfer until recorded.
  const unsavedWork = useUnsavedWork({ form: `lost-to-follow-up-${transferId}`, values: form, initial: blank(),
    onRestore: setForm, ready: transfer !== null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get<ETTransfer>(`/transfers/${transferId}`).then(({ data }) => setTransfer(data)).catch(() => setTransfer(null));
  }, [transferId]);
  useEffect(() => { load(); }, [load]);

  const run = async (request: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await request();
      unsavedWork.saved();
      setForm(blank());
      load();
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (!transfer) return null;
  if (transfer.follow_up_lost_on && transfer.follow_up_lost_reason === "Failed") {
    return (
      <div className="mt-5 rounded-2xl bg-[#faf6ef] p-4 text-sm" aria-label="Transfer failed" data-failed-transfer>
        <p className="font-semibold dash-heading">Transfer failed on {transfer.follow_up_lost_on}: embryo not deposited</p>
        {transfer.follow_up_lost_note && <p className="mt-1 dash-muted">{transfer.follow_up_lost_note}</p>}
        <p className="mt-1 text-[11px] dash-muted">
          Takes no pregnancy check, is left out of every pregnancy rate and counted on its own; on a client order it counts as failed.
        </p>
        {isAdmin && (
          <button type="button" disabled={busy}
            onClick={() => confirmAction("Clear the failed-transfer record? The transfer then awaits its check again.")
              && void run(() => api.delete(`/vet/transfers/${transferId}/lost-to-follow-up`))}
            className="mt-2 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
            Undo (a correction, with a reason)
          </button>
        )}
        {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
      </div>
    );
  }
  if (transfer.follow_up_lost_on) {
    return (
      <div className="mt-5 rounded-2xl bg-[#faf6ef] p-4 text-sm" aria-label="Lost to follow-up">
        <p className="font-semibold dash-heading">
          Lost to follow-up since {transfer.follow_up_lost_on}: {transfer.follow_up_lost_reason}
        </p>
        {transfer.follow_up_lost_note && <p className="mt-1 dash-muted">{transfer.follow_up_lost_note}</p>}
        <p className="mt-1 text-[11px] dash-muted">
          Left out of every pregnancy rate and counted on its own; no check can follow.
        </p>
        {isAdmin && (
          <button type="button" disabled={busy}
            onClick={() => confirmAction("Clear the lost-to-follow-up record? The transfer then awaits its check again.")
              && void run(() => api.delete(`/vet/transfers/${transferId}/lost-to-follow-up`))}
            className="mt-2 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
            Undo (a correction, with a reason)
          </button>
        )}
        {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
      </div>
    );
  }
  if (!canWrite || hasResult) return null;
  const failedChosen = form.reason === "Failed";
  return (
    <div className="mt-5 rounded-2xl bg-[#faf6ef] p-4" aria-label="Could not be checked">
      <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Could not be checked</p>
      {unsavedWork.banner && <div className="mt-2">{unsavedWork.banner}</div>}
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
        <label className="text-[11px] dash-muted">
          Found on
          <input id="lost_on" type="date" value={failedChosen ? (transfer.et_date ?? form.lost_on) : form.lost_on}
            disabled={failedChosen} onChange={(e) => setForm({ ...form, lost_on: e.target.value })}
            className="mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]" />
        </label>
        <label className="text-[11px] dash-muted">
          Why
          <select id="lost_reason" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}
            className="mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]">
            <option value="" disabled>Choose why</option>
            {REASONS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>
        <label className="text-[11px] dash-muted">
          Note{form.reason === "Other" ? " (say what happened)" : " (optional)"}
          <input id="lost_note" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })}
            className="mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]" />
        </label>
        <div className="flex items-end">
          <button id="lostBtn" type="button" disabled={busy || !form.reason}
            onClick={() => void run(() => api.post(`/vet/transfers/${transferId}/lost-to-follow-up`,
              { lost_on: failedChosen ? (transfer.et_date ?? form.lost_on) : form.lost_on, reason: form.reason,
                note: form.note.trim() || null }))}
            className="h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
            {failedChosen ? "Record the failed transfer" : "Record lost to follow-up"}
          </button>
        </div>
      </div>
      <p className="mt-3 text-[11px] dash-muted">
        For a recipient sold, dead or moved before her check, or a transfer whose embryo was not deposited (recorded on
        the transfer's day): not Open, takes no check, and left out of every rate.
      </p>
      {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}
