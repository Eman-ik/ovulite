import { useState } from "react";
import api from "@/lib/api";
import type { CalvingRecord } from "@/lib/types";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorMessage } from "@/lib/useApiQuery";

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const OUTCOMES = [["Live Birth", "Live birth"], ["Stillbirth", "Stillbirth"], ["Abortion", "Pregnancy lost (abortion)"]] as const;
const label = (outcome: string | null | undefined) => OUTCOMES.find(([v]) => v === outcome)?.[1] ?? outcome ?? "";

/** One calf, as the record says it: sex, live or stillborn, weight. Only what was recorded is named. */
function calfText(sex: string | null | undefined, outcome: string | null | undefined, weight: string | number | null | undefined) {
  return [sex && sex !== "Unknown" ? sex.toLowerCase() : "sex not recorded", outcome && label(outcome).toLowerCase(),
    weight != null && weight !== "" ? `${weight} kg` : null].filter(Boolean).join(", ");
}

/** The calving as recorded (SRS FR4.26): single or twins, each calf's sex, live or stillborn, weight, a difficult birth. */
export function CalvingSummary({ calving }: { calving: CalvingRecord }) {
  const when = calving.calving_date ? `on ${calving.calving_date}`
    : `date not recorded${calving.recorded_as ? ` (written "${calving.recorded_as}")` : ""}`;
  const loss = calving.outcome === "Abortion";
  return (
    <div className="mt-3 text-sm text-[var(--foreground)]" data-transfer-calving>
      <p>Calving: <strong>{label(calving.outcome)}</strong> {when}
        {calving.gestation_days != null ? ` · ${calving.gestation_days} days of gestation` : ""}</p>
      {!loss && (
        <ul className="mt-1 list-disc pl-5 text-[#3F4758]">
          <li>{calving.calf_count === 2 ? "Twins" : calving.calf_count === 1 ? "Single calf" : "Number of calves not recorded"}</li>
          <li>{calving.calf_count === 2 ? "First calf" : "Calf"}: {calfText(calving.calf_sex, calving.outcome, calving.calf_weight_kg)}</li>
          {calving.calf_count === 2 && (
            <li>Second calf: {calfText(calving.second_calf_sex, calving.second_calf_outcome, calving.second_calf_weight_kg)}</li>
          )}
          <li>{calving.assisted == null ? "Difficult birth: not recorded" : calving.assisted ? "Difficult birth (assisted)" : "Unassisted birth"}</li>
        </ul>
      )}
      {calving.notes && <p className="mt-1 text-[#3F4758]">{calving.notes}</p>}
    </div>
  );
}

const blank = () => ({
  outcome: "", calving_date: "", undated: false, recorded_as: "", calf_count: "", calf_sex: "", calf_weight_kg: "",
  assisted: "", second_calf_sex: "", second_calf_outcome: "", second_calf_weight_kg: "", notes: "",
});

/**
 * SRS FR4.26 (Phase 7a, migration 049): a transfer's calving or loss. One per transfer. An abortion is recorded as a
 * pregnancy loss, with no calves; a second calf's sex, outcome and weight only for twins. The server works out the days
 * of gestation and never estimates a date.
 */
export function TransferCalving({ transferId, calving, canWrite, onSaved }: {
  transferId: number;
  calving: CalvingRecord | null | undefined;
  canWrite: boolean;
  onSaved: () => void;
}) {
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `transfer-calving-${transferId}`, values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (calving) return <CalvingSummary calving={calving} />;
  if (!canWrite) return null;

  const set = (key: keyof ReturnType<typeof blank>) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const born = form.outcome !== "" && form.outcome !== "Abortion";
  const twins = born && form.calf_count === "2";
  const ready = form.outcome && (form.undated ? form.recorded_as.trim() : form.calving_date);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post(`/vet/transfers/${transferId}/calving`, {
        outcome: form.outcome,
        calving_date: form.undated ? null : form.calving_date,
        recorded_as: form.undated ? form.recorded_as.trim() : null,
        calf_count: born && form.calf_count ? Number(form.calf_count) : null,
        calf_sex: born && form.calf_sex ? form.calf_sex : null,
        calf_weight_kg: born && form.calf_weight_kg ? form.calf_weight_kg : null,
        assisted: born && form.assisted ? form.assisted === "yes" : null,
        second_calf_sex: twins && form.second_calf_sex ? form.second_calf_sex : null,
        second_calf_outcome: twins && form.second_calf_outcome ? form.second_calf_outcome : null,
        second_calf_weight_kg: twins && form.second_calf_weight_kg ? form.second_calf_weight_kg : null,
        notes: form.notes.trim() || null,
      });
      unsaved.saved();
      setForm(blank());
      onSaved();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-3 rounded-xl bg-[#f6faf7] p-3" aria-label="Record the calving or loss" data-transfer-calving-form>
      <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record the calving or loss</p>
      {unsaved.banner && <div className="mt-2">{unsaved.banner}</div>}
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        <label className="text-[11px] dash-muted">Outcome *
          <select id="tcalv_outcome" value={form.outcome} onChange={set("outcome")} className={control} required>
            <option value="" disabled>Choose the outcome</option>
            {OUTCOMES.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </select>
        </label>
        {form.undated ? (
          <label className="text-[11px] dash-muted">As written *
            <input id="tcalv_written" value={form.recorded_as} placeholder="For example, Abort 150 days" onChange={set("recorded_as")} className={control} required />
          </label>
        ) : (
          <label className="text-[11px] dash-muted">Date *
            <input id="tcalv_date" type="date" value={form.calving_date} onChange={set("calving_date")} className={control} required />
          </label>
        )}
        {born && (
          <label className="text-[11px] dash-muted">Calves
            <select id="tcalv_count" value={form.calf_count} onChange={set("calf_count")} className={control}>
              <option value="">Not recorded</option><option value="1">Single</option><option value="2">Twins</option>
            </select>
          </label>
        )}
        <label className="flex items-center gap-2 text-[11px] dash-muted sm:col-span-3">
          <input id="tcalv_undated" type="checkbox" checked={form.undated} onChange={(e) => setForm({ ...form, undated: e.target.checked })} />
          The date was not recorded: keep what was written instead (never estimated)
        </label>
        {born && (
          <>
            <label className="text-[11px] dash-muted">{twins ? "First calf's sex" : "Calf's sex"}
              <select id="tcalv_sex" value={form.calf_sex} onChange={set("calf_sex")} className={control}>
                <option value="">Not recorded</option><option>Female</option><option>Male</option><option>Unknown</option>
              </select>
            </label>
            <label className="text-[11px] dash-muted">{twins ? "First calf's birth weight (kg)" : "Birth weight (kg)"}
              <input id="tcalv_weight" type="number" min="0" max="120" step="0.01" value={form.calf_weight_kg} onChange={set("calf_weight_kg")} className={control} />
            </label>
            <label className="text-[11px] dash-muted">Difficult birth
              <select id="tcalv_assisted" value={form.assisted} onChange={set("assisted")} className={control}>
                <option value="">Not recorded</option><option value="yes">Yes, assisted</option><option value="no">No</option>
              </select>
            </label>
          </>
        )}
        {twins && (
          <>
            <label className="text-[11px] dash-muted">Second calf
              <select id="tcalv_second_outcome" value={form.second_calf_outcome} onChange={set("second_calf_outcome")} className={control}>
                <option value="">Not recorded</option><option value="Live Birth">Live birth</option><option value="Stillbirth">Stillbirth</option>
              </select>
            </label>
            <label className="text-[11px] dash-muted">Second calf's sex
              <select id="tcalv_second_sex" value={form.second_calf_sex} onChange={set("second_calf_sex")} className={control}>
                <option value="">Not recorded</option><option>Female</option><option>Male</option><option>Unknown</option>
              </select>
            </label>
            <label className="text-[11px] dash-muted">Second calf's birth weight (kg)
              <input id="tcalv_second_weight" type="number" min="0" max="120" step="0.01" value={form.second_calf_weight_kg} onChange={set("second_calf_weight_kg")} className={control} />
            </label>
          </>
        )}
        <label className="text-[11px] dash-muted sm:col-span-3">Notes
          <input id="tcalv_notes" value={form.notes} onChange={set("notes")} className={control} />
        </label>
      </div>
      <button id="tcalvSaveBtn" type="button" disabled={busy || !ready} onClick={() => void save()}
        className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Record the calving or loss"}
      </button>
      {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}
