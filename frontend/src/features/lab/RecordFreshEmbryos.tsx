import { useState, type FormEvent } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { fmtDate } from "@/lib/format";
import type { IVFBatch } from "@/lib/types";
import { invalidateQueries } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";

/**
 * Fresh embryos recorded by hand from their IVF batch (SRS FR3.4, BR3.4; DEC-107 step 16; the owner's choice of 18
 * November: entered on a form, no camera). Each embryo gets its IETS stage, grade and status; the server gives it the
 * batch's OPU session, donor, sire and OPU date, so they are shown here, not asked for. An embryo of a pooled session
 * has mixed lineage and no single donor. Frozen embryos are recorded in the embryo bank.
 *
 * Nothing is chosen for the user (the Must gaps, step 20a): a row starts with no stage and no grade, and is not recorded
 * until both are chosen, "not graded" being a choice of its own. The form used to start every row at stage 7, grade 1,
 * and 930 of the 931 imported embryos carry grade 1: a grade nobody chose looks like a measurement.
 */

type Row = { stage: string; grade: string; status: "In Culture" | "Transferable" | "Discarded"; discarded_reason: string; notes: string };
const NOT_GRADED = "none";
const EMPTY: Row = { stage: "", grade: "", status: "In Culture", discarded_reason: "", notes: "" };
const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2 text-sm text-[var(--foreground)]";
const button = "inline-flex h-9 items-center rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: (string | number)[] };
    const where = first.loc?.find((p) => typeof p === "number");
    return `${where !== undefined ? `Embryo ${Number(where) + 1}: ` : ""}${(first.msg ?? "").replace(/^Value error, /, "")}`;
  }
  return "The embryos could not be recorded.";
}

export function RecordFreshEmbryos({ batch, onSaved }: { batch: IVFBatch; onSaved: () => void }) {
  const [rows, setRows] = useState<Row[]>([{ ...EMPTY }]);
  // SRS USE-12: rows typed and not recorded are asked about before leaving, and kept as a draft for this batch.
  const unsavedWork = useUnsavedWork({ form: `fresh-embryos-${batch.ivf_batch_id}`, values: rows, initial: [EMPTY],
    onRestore: setRows });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const pooled = /\(pooled\)/.test(batch.opu_donor_tag ?? "");
  const set = (i: number, patch: Partial<Row>) => setRows((all) => all.map((r, n) => (n === i ? { ...r, ...patch } : r)));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const { data } = await api.post<{ embryo_id: number }[]>(`/lab/ivf-batches/${batch.ivf_batch_id}/embryos`, {
        embryos: rows.map((r) => ({
          stage: Number(r.stage), grade: r.grade && r.grade !== NOT_GRADED ? Number(r.grade) : null, status: r.status,
          discarded_reason: r.status === "Discarded" ? r.discarded_reason.trim() || null : null, notes: r.notes.trim() || null,
        })),
      });
      unsavedWork.saved();
      setSaved(`${data.length} embryo${data.length === 1 ? "" : "s"} recorded: ${data.map((d) => `#${d.embryo_id}`).join(", ")}.`);
      setRows([{ ...EMPTY }]);
      invalidateQueries("list:embryos");
      onSaved();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Record fresh embryos" description="One row per embryo, entered by hand. Each takes this batch's lineage; frozen embryos are recorded in the embryo bank.">
      <form onSubmit={save} className="space-y-3" aria-label="Record fresh embryos">
        {unsavedWork.banner}
        <p className="text-sm text-[#3F4758]" data-lineage>
          Lineage: {pooled ? <>pooled OPU session ({batch.opu_donor_tag}): <strong>mixed lineage, no single donor</strong></> : <>donor {batch.opu_donor_tag ?? "not recorded"}</>}
          {" · "}sire {batch.sire_name ?? "not recorded"}{" · "}OPU {batch.opu_date ? fmtDate(batch.opu_date) : "date not recorded"}
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="text-left text-xs text-[#3F4758]">
                <th className="py-1 pr-2 font-medium">#</th>
                <th className="py-1 pr-2 font-medium">IETS stage *</th>
                <th className="py-1 pr-2 font-medium">IETS grade *</th>
                <th className="py-1 pr-2 font-medium">Status</th>
                <th className="py-1 pr-2 font-medium">Why discarded / notes</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="py-1 pr-2 text-[#3F4758]">{i + 1}</td>
                  <td className="py-1 pr-2">
                    <select aria-label={`Embryo ${i + 1} stage`} data-field="stage" aria-required="true" className={control} value={r.stage} required onChange={(e) => set(i, { stage: e.target.value })}>
                      <option value="" disabled>Choose…</option>
                      {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </td>
                  <td className="py-1 pr-2">
                    <select aria-label={`Embryo ${i + 1} grade`} data-field="grade" aria-required="true" className={control} value={r.grade} required onChange={(e) => set(i, { grade: e.target.value })}>
                      <option value="" disabled>Choose…</option>
                      <option value={NOT_GRADED}>Not graded</option>
                      <option value="1">1 excellent or good</option>
                      <option value="2">2 fair</option>
                      <option value="3">3 poor</option>
                      <option value="4">4 degenerate</option>
                    </select>
                  </td>
                  <td className="py-1 pr-2">
                    <select aria-label={`Embryo ${i + 1} status`} data-field="status" className={control} value={r.status} onChange={(e) => set(i, { status: e.target.value as Row["status"] })}>
                      <option value="In Culture">In culture</option>
                      <option value="Transferable" disabled={r.grade === "4"}>Transferable</option>
                      <option value="Discarded">Discarded</option>
                    </select>
                  </td>
                  <td className="py-1 pr-2">
                    {r.status === "Discarded" ? (
                      <input aria-label={`Embryo ${i + 1} reason discarded`} data-field="reason" className={control} value={r.discarded_reason} required
                        onChange={(e) => set(i, { discarded_reason: e.target.value })} placeholder="Why it was discarded" />
                    ) : (
                      <input aria-label={`Embryo ${i + 1} notes`} data-field="notes" className={control} value={r.notes}
                        onChange={(e) => set(i, { notes: e.target.value })} placeholder="Optional" />
                    )}
                  </td>
                  <td className="py-1">
                    {rows.length > 1 && (
                      <button type="button" className="text-xs underline underline-offset-4" onClick={() => setRows((all) => all.filter((_, n) => n !== i))}>Remove</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={button} disabled={rows.length >= 50} onClick={() => setRows((all) => [...all, { ...EMPTY }])}>
            Add another embryo
          </button>
          <button type="submit" id="recordEmbryosBtn" className={button} disabled={busy}>
            {busy ? "Recording…" : `Record ${rows.length} embryo${rows.length === 1 ? "" : "s"}`}
          </button>
        </div>
        {saved && <p role="status" className="text-sm text-[#3F4758]">{saved}</p>}
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      </form>
    </Panel>
  );
}
