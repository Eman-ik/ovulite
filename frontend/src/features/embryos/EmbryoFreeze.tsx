import { useState } from "react";
import { Link } from "react-router-dom";
import { Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { useAllTechnicians } from "@/lib/resources";
import type { Embryo } from "@/lib/types";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { embryoName } from "@/lib/embryoNames";

const FREEZABLE = ["In Culture", "Transferable"];
const METHODS = ["Slow freezing", "Vitrification", "Direct transfer", "Other"];
const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const blank = () => ({ freezing_date: today(), freezing_method: "", frozen_by_technician_id: "", straw_label: "", notes: "" });

/**
 * Freezing a fresh embryo (DEC-180): the one way an embryo of the laboratory becomes Frozen. It records the day, how,
 * by whom and the straw's label; the storage end follows from the embryo's order, and an order that stores none of its
 * embryos refuses it. The embryo is then placed in a straw in the embryo bank.
 */
export function EmbryoFreeze({ embryo, canWrite, onSaved }: { embryo: Embryo; canWrite: boolean; onSaved: () => void }) {
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `embryo-freeze-${embryo.embryo_id}`, values: form, initial: blank(), onRestore: setForm });
  const technicians = useAllTechnicians(canWrite);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [frozen, setFrozen] = useState(false);

  if (frozen && embryo.status === "Frozen") {
    return (
      <Panel title="Frozen" info="Its freezing is recorded. It waits in the bank as “location not recorded” until it is placed in a free straw.">
        <p className="text-sm" data-embryo-frozen>
          Embryo {embryoName(embryo)} is frozen.{" "}
          <Link to={`/embryos/bank?embryo=${embryo.embryo_id}`} className="font-medium underline underline-offset-4">Place it in a straw in the embryo bank</Link>
        </p>
      </Panel>
    );
  }
  if (!canWrite || !FREEZABLE.includes(embryo.status ?? "") || embryo.fresh_or_frozen === "Frozen") return null;

  const set = (k: keyof ReturnType<typeof blank>) => (ev: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: ev.target.value }));
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post(`/embryos/${embryo.embryo_id}/freeze`, {
        freezing_date: form.freezing_date, freezing_method: form.freezing_method || null,
        frozen_by_technician_id: form.frozen_by_technician_id ? Number(form.frozen_by_technician_id) : null,
        straw_label: form.straw_label.trim() || null, notes: form.notes.trim() || null,
      }, { params: { version: embryo.version } });
      unsaved.saved();
      setForm(blank());
      setFrozen(true);
      onSaved();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Freeze this embryo" info="Records the day it was frozen, how and by whom. Its storage end follows from its client's order; an order that stores none of its embryos refuses the freezing. It is then placed in a straw in the embryo bank.">
      {unsaved.banner}
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5" data-embryo-freeze-form>
        <label className="text-xs dash-muted">Frozen on *
          <input id="freeze_date" type="date" value={form.freezing_date} max={today()} className={control} onChange={set("freezing_date")} required />
        </label>
        <label className="text-xs dash-muted">Method
          <select id="freeze_method" value={form.freezing_method} className={control} onChange={set("freezing_method")}>
            <option value="">Not recorded</option>
            {METHODS.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
        <label className="text-xs dash-muted">Frozen by
          <select id="freeze_by" value={form.frozen_by_technician_id} className={control} onChange={set("frozen_by_technician_id")}>
            <option value="">Not recorded</option>
            {(technicians.data ?? []).filter((t) => t.active).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
          </select>
        </label>
        <label className="text-xs dash-muted">Straw label
          <input id="freeze_straw" value={form.straw_label} maxLength={60} className={control} onChange={set("straw_label")} placeholder={embryoName(embryo)} title="Left empty, the straw is labelled with the embryo's code (DEC-188)" />
        </label>
        <label className="text-xs dash-muted">Notes
          <input id="freeze_notes" value={form.notes} maxLength={2000} className={control} onChange={set("notes")} />
        </label>
      </div>
      <button id="freezeBtn" type="button" disabled={busy || !form.freezing_date} onClick={() => void save()}
        className="mt-3 h-9 rounded-xl bg-[var(--primary)] px-4 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Freeze the embryo"}
      </button>
      {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
    </Panel>
  );
}
