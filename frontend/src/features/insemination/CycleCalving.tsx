import { useState } from "react";
import api from "@/lib/api";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorMessage } from "@/lib/useApiQuery";
import type { Calving } from "./InseminationPage";

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const OUTCOMES = [["Live Birth", "Live birth"], ["Stillbirth", "Stillbirth"], ["Abortion", "Pregnancy lost (abortion)"]] as const;

/**
 * SRS FR4.32 (Phase 4d, migration 047): an insemination's calving or loss, by the rules a transfer's follows (FR4.8,
 * FR4.9). One per cycle. A date is given, or the record says it is not recorded and keeps what was written instead; the
 * server works out the days of gestation from the insemination and never estimates a date.
 */
export function CycleCalving({ cycleId, calving, canWrite, onSaved }: {
  cycleId: number;
  calving: Calving | null;
  canWrite: boolean;
  onSaved: (updated: unknown) => void;
}) {
  const blank = () => ({ outcome: "", calving_date: "", undated: false, recorded_as: "", calf_sex: "", notes: "" });
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `insemination-calving-${cycleId}`, values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (calving) {
    const label = OUTCOMES.find(([v]) => v === calving.outcome)?.[1] ?? calving.outcome;
    const when = calving.calving_date ?? (calving.recorded_as ? `date not recorded (written "${calving.recorded_as}")` : "date not recorded");
    return (
      <div data-cycle-calving>
        <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Calving or loss</p>
        <p className="mt-1">
          <span className="font-semibold">{label}</span>, {when}
          {calving.calf_sex && calving.outcome !== "Abortion" ? ` · calf ${calving.calf_sex.toLowerCase()}` : ""}
          {calving.gestation_days != null ? ` · ${calving.gestation_days} days after the insemination` : ""}
          {calving.notes ? ` (${calving.notes})` : ""}
        </p>
      </div>
    );
  }
  if (!canWrite) return null;

  const ready = form.outcome && (form.undated ? form.recorded_as.trim() : form.calving_date);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post(`/inseminations/${cycleId}/calving`, {
        outcome: form.outcome,
        calving_date: form.undated ? null : form.calving_date,
        recorded_as: form.undated ? form.recorded_as.trim() : null,
        calf_sex: form.outcome !== "Abortion" && form.calf_sex ? form.calf_sex : null,
        notes: form.notes.trim() || null,
      });
      unsaved.saved();
      setForm(blank());
      onSaved(data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl bg-[#f6faf7] p-3" aria-label="Record the calving or loss" data-cycle-calving-form>
      <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record the calving or loss</p>
      {unsaved.banner && <div className="mt-2">{unsaved.banner}</div>}
      <div className="mt-2 grid grid-cols-2 gap-2">
        <label className="text-[11px] dash-muted">Outcome
          <select id="calv_outcome" value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} className={control}>
            <option value="" disabled>Choose the outcome</option>
            {OUTCOMES.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </select>
        </label>
        {form.undated ? (
          <label className="text-[11px] dash-muted">As written
            <input id="calv_written" value={form.recorded_as} placeholder="For example, Abort 150 days"
              onChange={(e) => setForm({ ...form, recorded_as: e.target.value })} className={control} />
          </label>
        ) : (
          <label className="text-[11px] dash-muted">Date
            <input id="calv_date" type="date" value={form.calving_date} onChange={(e) => setForm({ ...form, calving_date: e.target.value })} className={control} />
          </label>
        )}
        <label className="col-span-2 flex items-center gap-2 text-[11px] dash-muted">
          <input id="calv_undated" type="checkbox" checked={form.undated} onChange={(e) => setForm({ ...form, undated: e.target.checked })} />
          The date was not recorded: keep what was written instead (never estimated)
        </label>
        {form.outcome && form.outcome !== "Abortion" && (
          <label className="text-[11px] dash-muted">Calf
            <select id="calv_sex" value={form.calf_sex} onChange={(e) => setForm({ ...form, calf_sex: e.target.value })} className={control}>
              <option value="">Not recorded</option><option>Female</option><option>Male</option><option>Unknown</option>
            </select>
          </label>
        )}
        <label className="text-[11px] dash-muted">Notes
          <input id="calv_notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={control} />
        </label>
      </div>
      <button id="calvSaveBtn" type="button" disabled={busy || !ready} onClick={() => void save()}
        className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Record the calving or loss"}
      </button>
      {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}
