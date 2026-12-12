import { useState } from "react";
import { Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { fmtDate } from "@/lib/format";
import type { Embryo } from "@/lib/types";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { embryoName } from "@/lib/embryoNames";

const RELEASABLE = ["In Culture", "Transferable", "Frozen", "Assigned"];
const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const blank = () => ({ released_on: today(), released_to: "", notes: "" });

/**
 * SRS FR3.15 (Phase 7c, migration 050): an embryo released to a client or sold. Final: it leaves the inventory and its
 * straw, and is not counted as discarded. Only the laboratory records it.
 */
export function EmbryoRelease({ embryo, canWrite, onSaved }: { embryo: Embryo; canWrite: boolean; onSaved: () => void }) {
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `embryo-release-${embryo.embryo_id}`, values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (embryo.status === "Released") {
    return (
      <Panel title="Released" description="Released to a client or sold: out of the inventory, and not counted as discarded (SRS FR3.15).">
        <p className="text-sm" data-embryo-released>Released to <strong>{embryo.released_to}</strong> on {fmtDate(embryo.released_on ?? null)}.</p>
      </Panel>
    );
  }
  if (!canWrite || !RELEASABLE.includes(embryo.status ?? "")) return null;

  const save = async () => {
    if (!confirmAction(`Release embryo ${embryoName(embryo)} to ${form.released_to.trim()}? It leaves the inventory for good.`)) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/embryos/${embryo.embryo_id}/release`, {
        released_on: form.released_on, released_to: form.released_to.trim(), notes: form.notes.trim() || null,
      }, { params: { version: embryo.version } });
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
    <Panel title="Release to a client or record it sold" description="Final: the embryo leaves the inventory and its straw. It is not counted as discarded (SRS FR3.15).">
      {unsaved.banner}
      <div className="grid gap-2 sm:grid-cols-3" data-embryo-release-form>
        <label className="text-xs dash-muted">Destination *
          <input id="release_to" value={form.released_to} placeholder="Client, farm or buyer" className={control}
            onChange={(e) => setForm({ ...form, released_to: e.target.value })} required />
        </label>
        <label className="text-xs dash-muted">Released on *
          <input id="release_on" type="date" value={form.released_on} max={today()} className={control}
            onChange={(e) => setForm({ ...form, released_on: e.target.value })} required />
        </label>
        <label className="text-xs dash-muted">Notes
          <input id="release_notes" value={form.notes} className={control} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
        </label>
      </div>
      <button id="releaseBtn" type="button" disabled={busy || form.released_to.trim().length < 2 || !form.released_on}
        onClick={() => void save()}
        className="mt-3 h-9 rounded-xl bg-[var(--primary)] px-4 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Release the embryo"}
      </button>
      {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
    </Panel>
  );
}
