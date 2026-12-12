import { useState } from "react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { LoadingSkeleton } from "@/components/common/states";
import api from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { tankName } from "@/lib/tankName";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { useEmbryoNames } from "@/lib/embryoNames";

type Summary = {
  in_bank: number; note: string;
  by_tank: { tank: string | null; label: string; embryos: number }[];
  by_owner: { client_id: number | null; owner: string; embryos: number }[];
  by_pairing: { donor_id: number | null; donor: string; sire_id: number | null; sire: string; embryos: number }[];
};
type Count = {
  count_id: number; tank: string; canister: string | null; counted_on: string; straws_counted: number;
  straws_recorded: number; difference: number; recorded_embryo_ids: number[]; counted_by: string | null; notes: string | null;
};

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const blank = () => ({ tank: "", canister: "", counted_on: today(), straws_counted: "", notes: "" });

function difference(d: number) {
  if (d === 0) return "Matches the records";
  return d < 0 ? `${-d} fewer than the records` : `${d} more than the records`;
}

/**
 * SRS FR3.22 (Phase 7c, migration 050): the bank by tank, owner and donor x sire pairing, and the physical stock counts,
 * each kept with the number the records held in the same place when it was counted.
 */
export function BankStock({ canWrite }: { canWrite: boolean }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const summary = useApiQuery<Summary>("bank:summary", (signal) => api.get<Summary>("/embryos/bank/summary", { signal }).then((r) => r.data));
  const counts = useApiQuery<Count[]>("bank:counts", (signal) => api.get<Count[]>("/embryos/bank/counts", { signal }).then((r) => r.data));
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: "bank-stock-count", values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post("/embryos/bank/counts", { tank: form.tank.trim(), canister: form.canister.trim() || null,
        counted_on: form.counted_on, straws_counted: Number(form.straws_counted), notes: form.notes.trim() || null });
      unsaved.saved();
      setForm(blank());
      counts.reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const countColumns: Column<Count>[] = [
    { key: "counted_on", header: "Counted", cell: (c) => fmtDate(c.counted_on), value: (c) => c.counted_on },
    { key: "place", header: "Place", cell: (c) => `${tankName(c.tank)}${c.canister ? ` · Canister ${c.canister}` : ""}` },
    { key: "straws_counted", header: "Straws counted", cell: (c) => c.straws_counted },
    { key: "straws_recorded", header: "In the records then", cell: (c) => c.straws_recorded },
    { key: "difference", header: "Difference", cell: (c) => difference(c.difference), value: (c) => c.difference },
    { key: "embryos", header: "Embryos the records placed there", cell: (c) => c.recorded_embryo_ids.map((id) => nameOf(id)).join(", ") || "None" },
    { key: "counted_by", header: "By", cell: (c) => c.counted_by ?? "Not recorded" },
  ];

  return (
    <>
      <Panel title="The bank by tank, owner and pairing" description={summary.data?.note ?? "SRS FR3.22"}>
        {summary.loading && !summary.data ? <LoadingSkeleton rows={3} label="Loading the bank summary" /> : summary.error ? (
          <p role="alert" className="text-sm text-[#9d3730]">{summary.error}</p>
        ) : summary.data && (
          <div className="grid gap-4 lg:grid-cols-3" data-bank-summary>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide dash-muted">By tank ({summary.data.in_bank} in the bank)</p>
              <ul className="mt-1 text-sm">{summary.data.by_tank.map((t) => <li key={t.label}>{t.label}: {t.embryos}</li>)}</ul>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide dash-muted">By owner</p>
              <ul className="mt-1 text-sm">{summary.data.by_owner.map((o) => <li key={`${o.client_id}`}>{o.owner}: {o.embryos}</li>)}</ul>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide dash-muted">By donor × sire</p>
              <ul className="mt-1 text-sm">{summary.data.by_pairing.slice(0, 20).map((p) => <li key={`${p.donor_id}-${p.sire_id}`}>{p.donor} × {p.sire}: {p.embryos}</li>)}</ul>
              {summary.data.by_pairing.length > 20 && <p className="text-xs dash-muted">…and {summary.data.by_pairing.length - 20} more pairings.</p>}
            </div>
          </div>
        )}
      </Panel>
      <Panel title="Stock counts" description="A physical count of a tank, or one canister of it, beside the number the records held there when it was counted (SRS FR3.22).">
        {canWrite && (
          <div className="mb-4 rounded-xl bg-[#f6faf7] p-3" data-stock-count-form>
            {unsaved.banner}
            <div className="grid gap-2 sm:grid-cols-5">
              <label className="text-xs dash-muted">Tank *
                <input id="count_tank" value={form.tank} className={control} onChange={(e) => setForm({ ...form, tank: e.target.value })} required />
              </label>
              <label className="text-xs dash-muted">Canister (blank: the whole tank)
                <input id="count_canister" value={form.canister} className={control} onChange={(e) => setForm({ ...form, canister: e.target.value })} />
              </label>
              <label className="text-xs dash-muted">Counted on *
                <input id="count_on" type="date" value={form.counted_on} max={today()} className={control} onChange={(e) => setForm({ ...form, counted_on: e.target.value })} required />
              </label>
              <label className="text-xs dash-muted">Straws counted *
                <input id="count_straws" type="number" min="0" value={form.straws_counted} className={control} onChange={(e) => setForm({ ...form, straws_counted: e.target.value })} required />
              </label>
              <label className="text-xs dash-muted">Notes
                <input id="count_notes" value={form.notes} className={control} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
              </label>
            </div>
            <button id="countSaveBtn" type="button" disabled={busy || !form.tank.trim() || form.straws_counted === "" || !form.counted_on}
              onClick={() => void save()}
              className="mt-2 h-9 rounded-xl bg-[var(--primary)] px-4 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
              {busy ? "Saving…" : "Record the count"}
            </button>
            {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
          </div>
        )}
        <DataTable caption="Stock counts" rows={counts.data ?? []} loading={counts.loading && !counts.data} columns={countColumns}
          rowKey={(c) => c.count_id} searchable={false} emptyTitle="No stock count recorded" />
      </Panel>
    </>
  );
}
