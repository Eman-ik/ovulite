import { useState, type FormEvent } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { fmtDate } from "@/lib/format";
import { apiErrorDetail, useApiQuery } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";

/**
 * An animal's status (SRS FR2.27, the Must gaps step 21): Active, Sold or moved, Died or Culled, with its date and
 * reason, and every change kept. The server refuses scheduling an animal that is not Active from its status date on
 * (an OPU session for a donor; a transfer, protocol, insemination or plan for a recipient); a sire's status blocks
 * nothing, since its frozen semen stays usable (DEC-120). Nothing is chosen in advance on the form.
 */

export type AnimalKind = "donors" | "recipients" | "sires";
export interface AnimalStatusFields {
  status?: string;
  status_date?: string | null;
  status_reason?: string | null;
  version?: number;
}
interface StatusChange {
  change_id: number;
  status: string;
  status_date: string | null;
  reason: string;
  changed_by: string | null;
  changed_at: string;
}

const STATUSES = ["Active", "Sold or moved", "Died", "Culled"] as const;
const TONE: Record<string, Tone> = { Active: "positive", "Sold or moved": "neutral", Died: "danger", Culled: "warning" };
const control = "h-9 rounded-xl border border-[var(--border)] bg-[var(--input)] px-2 text-sm text-[var(--foreground)]";
const EMPTY = { status: "", status_date: "", reason: "" };

const BLOCKS: Record<AnimalKind, string> = {
  donors: "No new OPU session can be recorded for it from that date.",
  recipients: "No transfer, protocol, insemination or planned transfer can be recorded for her from that date.",
  sires: "This blocks nothing: the sire's frozen semen can still be used.",
};

export function AnimalStatusBadge({ status }: { status?: string }) {
  const s = status ?? "Active";
  return <StatusBadge tone={TONE[s] ?? "neutral"}>{s}</StatusBadge>;
}

export function AnimalStatusPanel({ kind, id, animal, canWrite, onChanged }: {
  kind: AnimalKind; id: number; animal: AnimalStatusFields; canWrite: boolean; onChanged: () => void;
}) {
  const history = useApiQuery<StatusChange[]>(`status-history:${kind}:${id}`,
    (signal) => api.get<StatusChange[]>(`/${kind}/${id}/status-history`, { signal }).then((r) => r.data));
  const [form, setForm] = useState(EMPTY);
  const unsavedWork = useUnsavedWork({ form: `animal-status-${kind}-${id}`, values: form, initial: EMPTY, onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = animal.status ?? "Active";

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post(`/${kind}/${id}/status`, {
        status: form.status, status_date: form.status_date || null, reason: form.reason.trim(),
      }, { params: animal.version != null ? { version: animal.version } : undefined });
      unsavedWork.saved();
      setForm(EMPTY);
      history.reload();
      onChanged();
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The status could not be recorded.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Status" description="Active, sold or moved, died or culled, with the date and the reason (SRS FR2.27). Its records stay whatever the status.">
      <div className="space-y-3 text-sm" data-animal-status={status}>
        <p className="flex flex-wrap items-center gap-2">
          <AnimalStatusBadge status={status} />
          {status !== "Active" && (
            <span className="text-[#2E3645]">
              since {animal.status_date ? fmtDate(animal.status_date) : "a date not recorded"}: {animal.status_reason}
            </span>
          )}
        </p>
        {status !== "Active" && <p className="text-[#3F4758]">{BLOCKS[kind]}</p>}

        {canWrite && (
          <form onSubmit={save} className="space-y-2 rounded-xl border border-[var(--border)] bg-white p-3" aria-label="Record the status">
            {unsavedWork.banner}
            <div className="flex flex-wrap items-end gap-2">
              <label className="text-xs text-[#3F4758]">
                Status
                <select aria-label="New status" data-status-field="status" className={`${control} mt-1 block`} value={form.status} required
                  onChange={(e) => setForm({ ...form, status: e.target.value })}>
                  <option value="" disabled>Choose…</option>
                  {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
              <label className="text-xs text-[#3F4758]">
                Date
                <input type="date" aria-label="Status date" data-status-field="date" className={`${control} mt-1 block`}
                  value={form.status_date} required={form.status !== "" && form.status !== "Active"}
                  onChange={(e) => setForm({ ...form, status_date: e.target.value })} />
              </label>
              <label className="min-w-[14rem] flex-1 text-xs text-[#3F4758]">
                Reason
                <input aria-label="Reason for the status" data-status-field="reason" className={`${control} mt-1 block w-full`}
                  value={form.reason} required maxLength={500} placeholder="Why, in a few words"
                  onChange={(e) => setForm({ ...form, reason: e.target.value })} />
              </label>
              <button type="submit" id="recordStatusBtn" disabled={busy}
                className="inline-flex h-9 items-center rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50">
                {busy ? "Recording…" : "Record status"}
              </button>
            </div>
            {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
          </form>
        )}

        <div>
          <p className="text-xs font-medium text-[#3F4758]">Changes</p>
          {history.data && history.data.length > 0 ? (
            <ul className="mt-1 space-y-1" data-status-history>
              {history.data.map((c) => (
                <li key={c.change_id} className="text-xs text-[#2E3645]">
                  <strong>{c.status}</strong>
                  {c.status_date ? ` from ${fmtDate(c.status_date)}` : ""} · {c.reason} · recorded by {c.changed_by ?? "an unknown user"} on {fmtDate(c.changed_at)}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-xs text-[#3F4758]">{history.error ? history.error : history.data ? "No change recorded: Active since it was registered." : "Loading…"}</p>
          )}
        </div>
      </div>
    </Panel>
  );
}
