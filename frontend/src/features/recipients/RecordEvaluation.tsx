import { useState } from "react";
import OrderLineSelect from "@/components/common/OrderLineSelect";
import api from "@/lib/api";
import { useAllTechnicians } from "@/lib/resources";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorDetail, apiErrorMessage } from "@/lib/useApiQuery";

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const QUALITY = ["Good", "Fair", "Poor"];
const blank = () => ({
  evaluation_date: "", technician_id: "", cl: "", cl_side: "", cl_diameter_mm: "", cl_quality: "", follicle_count: "", largest_follicle_mm: "",
  uterine_tone: "", progesterone_ng_ml: "", body_condition_score: "", eligibility: "", notes: "", order_line_id: "",
});

/**
 * SRS FR4.1: a recipient's assessment before a transfer. Nothing is chosen in advance; what was not measured stays empty and is
 * sent as not recorded, never as a value. The eligibility is the person's own decision: the system computes none. An
 * evaluation may name the client order she is prepared for (DEC-184): the order's own breed rule applies.
 */
export function RecordEvaluation({ recipientId, onSaved }: { recipientId: number; onSaved: () => void }) {
  const technicians = useAllTechnicians();
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `recipient-evaluation-${recipientId}`, values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const set = (key: keyof ReturnType<typeof blank>) => (e: { target: { value: string } }) => { setDone(""); setForm({ ...form, [key]: e.target.value }); };
  const present = form.cl === "present";
  const ready = form.evaluation_date && form.eligibility;
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const text = (v: string) => v.trim() || null;
      await api.post(`/vet/recipients/${recipientId}/evaluations`, {
        evaluation_date: form.evaluation_date,
        technician_id: form.technician_id ? Number(form.technician_id) : null,
        cl_present: form.cl ? present : null,
        cl_side: present ? text(form.cl_side) : null,
        cl_diameter_mm: present ? text(form.cl_diameter_mm) : null,
        cl_quality: present ? text(form.cl_quality) : null,
        follicle_count: form.follicle_count ? Number(form.follicle_count) : null,
        largest_follicle_mm: text(form.largest_follicle_mm),
        uterine_tone: text(form.uterine_tone),
        progesterone_ng_ml: text(form.progesterone_ng_ml),
        body_condition_score: text(form.body_condition_score),
        eligibility: form.eligibility,
        notes: text(form.notes),
        order_line_id: form.order_line_id ? Number(form.order_line_id) : null,
      });
      unsaved.saved();
      setForm(blank());
      setDone("The evaluation is recorded.");
      onSaved();
    } catch (err) {
      setError(apiErrorDetail(err) ?? apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const choice = (id: string, key: keyof ReturnType<typeof blank>, label: string, options: string[]) => (
    <label className="text-[11px] dash-muted">{label}
      <select id={id} value={form[key]} onChange={set(key)} className={control}>
        <option value="">Not recorded</option>
        {options.map((o) => <option key={o}>{o}</option>)}
      </select>
    </label>
  );
  const number = (id: string, key: keyof ReturnType<typeof blank>, label: string, min: string, max: string, step: string) => (
    <label className="text-[11px] dash-muted">{label}
      <input id={id} type="number" inputMode="decimal" min={min} max={max} step={step} value={form[key]} onChange={set(key)} className={control} />
    </label>
  );

  return (
    <div className="rounded-xl bg-[#f6faf7] p-3" aria-label="Record an evaluation" data-recipient-evaluation>
      <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record an evaluation</p>
      <p className="mt-1 text-xs text-[#3F4758]">Leave empty what was not measured. A transfer to a recipient marked Not Recommended needs a written reason.</p>
      {unsaved.banner && <div className="mt-2">{unsaved.banner}</div>}
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        <label className="text-[11px] dash-muted">Date *
          <input id="ev_date" type="date" value={form.evaluation_date} max={new Date().toLocaleDateString("en-CA")} onChange={set("evaluation_date")} className={control} required />
        </label>
        <label className="text-[11px] dash-muted">Decision *
          <select id="ev_eligibility" value={form.eligibility} onChange={set("eligibility")} className={control} required>
            <option value="" disabled>Choose the decision</option>
            <option>Excellent</option><option>Acceptable</option><option>Not Recommended</option>
          </select>
        </label>
        <label className="text-[11px] dash-muted">Assessed by
          <select id="ev_technician" value={form.technician_id} onChange={set("technician_id")} className={control}>
            <option value="">Not recorded</option>
            {(technicians.data ?? []).filter((t) => t.active).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
          </select>
        </label>
        <label className="text-[11px] dash-muted">Corpus luteum (CL)
          <select id="ev_cl" value={form.cl} onChange={set("cl")} className={control}>
            <option value="">Not recorded</option><option value="present">Present</option><option value="none">None found</option>
          </select>
        </label>
        {present && (
          <>
            {choice("ev_cl_side", "cl_side", "CL side", ["Left", "Right"])}
            {number("ev_cl_mm", "cl_diameter_mm", "CL size (mm)", "0", "60", "0.01")}
            {choice("ev_cl_quality", "cl_quality", "CL quality", QUALITY)}
          </>
        )}
        {number("ev_p4", "progesterone_ng_ml", "Progesterone, P4 (ng/mL)", "0", "100", "0.01")}
        {number("ev_bcs", "body_condition_score", "Body condition (1 to 5, in quarters)", "1", "5", "0.25")}
        {choice("ev_tone", "uterine_tone", "Uterine tone", QUALITY)}
        {number("ev_follicles", "follicle_count", "Follicles", "0", "100", "1")}
        {number("ev_largest", "largest_follicle_mm", "Largest follicle (mm)", "0", "60", "0.01")}
        <label className="text-[11px] dash-muted sm:col-span-3">Prepared for a client order
          <OrderLineSelect id="ev_order_line" className={control} value={form.order_line_id}
            onChange={(v) => { setDone(""); setForm({ ...form, order_line_id: v }); }} />
        </label>
        <label className="text-[11px] dash-muted sm:col-span-3">Notes
          <input id="ev_notes" value={form.notes} maxLength={2000} onChange={set("notes")} className={control} />
        </label>
      </div>
      <button id="evSaveBtn" type="button" disabled={busy || !ready} onClick={() => void save()}
        className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Record the evaluation"}
      </button>
      {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
      {done && <p role="status" className="mt-1 text-xs text-[#3F4758]">{done}</p>}
    </div>
  );
}
