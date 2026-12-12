import { useMemo, useState, type FormEvent } from "react";
import { goneOn } from "@/lib/animalStatus";
import api, { fetchAllPages } from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { FindInList } from "@/components/common/FindInList";
import { useFind } from "@/lib/useFind";
import { EmbryoLink, EntityLink } from "@/components/common/EntityLink";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { useAllRecipients } from "@/lib/resources";
import { invalidateQueries, useApiQuery } from "@/lib/useApiQuery";
import type { Embryo } from "@/lib/types";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { useEmbryoNames, embryoName } from "@/lib/embryoNames";

/**
 * Planned transfers (SRS FR4.19, §3.12.6; migration 035; DEC-107 step 11). A plan reserves an embryo for a recipient on
 * a date; saving her transfer carries it out. A cancellation records the reason and the embryo's fate, as §3.12.3
 * allows: a frozen embryo never thawed returns to stock; a thawed one is discarded; a fresh one either. A plan more
 * than 2 days past its day is listed for action (Appendix F); nothing closes it automatically.
 */

export interface Plan {
  planned_id: number;
  recipient_id: number;
  recipient_tag: string | null;
  embryo_id: number;
  embryo: string;
  embryo_status: string | null;
  planned_date: string;
  state: "upcoming" | "today" | "past" | "stale" | null;
  version: number;
  order_code?: string | null; // the client order of its embryo (DEC-184)
  recipient_gone?: string | null; // DEC-186: why she can no longer take it (sold, dead, culled, deactivated)
}

const STATE: Record<NonNullable<Plan["state"]>, [string, Tone]> = {
  stale: ["Listed for action", "danger"], past: ["Past its day", "warning"], today: ["Today", "warning"],
  upcoming: ["Upcoming", "info"],
};
const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const button = "inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return err instanceof Error ? err.message : "The request failed";
}

function localToday(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** The fates §3.12.3 allows for this embryo: a thawed one is discarded, a frozen one never thawed returns to stock. */
function fatesFor(status: string | null): string[] {
  if (status === "Thawed") return ["Discarded"];
  if (status === "Frozen") return ["Returned to stock"];
  return ["Returned to stock", "Discarded"];
}

export function PlannedTransfers({ plans, canWrite, onChanged }: { plans: Plan[]; canWrite: boolean; onChanged: () => void }) {
  const [cancelling, setCancelling] = useState<Plan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [message, setMessage] = useState("");

  return (
    <Panel
      title="Planned transfers"
      info="Embryos reserved for a recipient's transfer. Saving her transfer carries the plan out; a cancelled plan keeps its reason and the embryo's fate. A plan more than 2 days past its day is listed for action."
      actions={canWrite ? <button type="button" className={button} onClick={() => setPlanning((p) => !p)}>Plan a transfer</button> : undefined}
    >
      <div className="space-y-4" aria-label="Planned transfers">
        {message && <p role="status" className="text-sm text-[#3F4758]">{message}</p>}
        {planning && <PlanForm plans={plans} onDone={(text) => { setPlanning(false); setMessage(text); onChanged(); }} onCancel={() => setPlanning(false)} />}
        <DataTable
          caption="Planned transfers"
          rows={plans}
          rowKey={(p) => p.planned_id}
          searchable={false}
          emptyTitle="No transfer is planned"
          columns={[
            { key: "state", header: "State", value: (p) => (p.recipient_gone ? "recipient gone" : p.state),
              cell: (p) => (p.recipient_gone
                ? <StatusBadge tone="danger">Recipient gone</StatusBadge>
                : p.state ? <StatusBadge tone={STATE[p.state][1]}>{STATE[p.state][0]}</StatusBadge> : null) },
            { key: "date", header: "Planned for", value: (p) => p.planned_date, cell: (p) => fmtDate(p.planned_date) },
            { key: "recipient", header: "Recipient", value: (p) => p.recipient_tag, cell: (p) => (
              <>
                <EntityLink mono to={paths.recipient(p.recipient_id)}>{p.recipient_tag}</EntityLink>
                {p.recipient_gone && (
                  <span className="mt-0.5 block min-w-[14rem] max-w-xs whitespace-normal text-xs text-[#9d3730]" data-plan-recipient-gone>
                    {p.recipient_gone.split(": nothing can")[0].split(": it stays")[0]}. Cancel this plan and plan another recipient.
                  </span>
                )}
              </>
            ) },
            { key: "embryo", header: "Embryo reserved", value: (p) => p.embryo_id, cell: (p) => <><EmbryoLink id={p.embryo_id} /> <span className="text-[#3F4758]">{p.embryo} · {p.embryo_status}</span></> },
            { key: "order", header: "For order", value: (p) => p.order_code ?? null },
            ...(canWrite ? [{
              key: "cancel", header: "", inert: true,
              cell: (p: Plan) => <button type="button" className="text-xs font-semibold underline underline-offset-4" onClick={() => setCancelling(p)}>Cancel plan</button>,
            }] : []),
          ]}
        />
        {cancelling && (
          <CancelForm key={cancelling.planned_id} plan={cancelling} onCancel={() => setCancelling(null)}
            onDone={(text) => { setCancelling(null); setMessage(text); onChanged(); }} />
        )}
      </div>
    </Panel>
  );
}

function CancelForm({ plan, onDone, onCancel }: { plan: Plan; onDone: (t: string) => void; onCancel: () => void }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const fates = fatesFor(plan.embryo_status);
  const [reason, setReason] = useState("");
  const [fate, setFate] = useState(fates[0]);
  const [error, setError] = useState("");
  // SRS USE-12: a cancellation typed and not saved is asked about before leaving or closing, and kept for this plan.
  const unsavedWork = useUnsavedWork({ form: `planned-transfer-cancel-${plan.planned_id}`, values: { reason, fate },
    initial: { reason: "", fate: fates[0] }, onRestore: (v) => { setReason(v.reason); setFate(v.fate); } });
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post(`/vet/planned-transfers/${plan.planned_id}/cancel`, { reason: reason.trim(), embryo_fate: fate },
        { params: { version: plan.version } });
      invalidateQueries("plan:embryos");  // the embryo may be offered again
      unsavedWork.saved();
      onDone(`The plan for ${plan.recipient_tag} was cancelled; embryo ${nameOf(plan.embryo_id)}: ${fate.toLowerCase()}.`);
    } catch (err) {
      setError(errorText(err));
    }
  };
  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl border border-[var(--border)] p-3 sm:grid-cols-3" aria-label="Cancel the planned transfer">
      <p className="text-sm font-semibold sm:col-span-3">Cancel the transfer planned for {plan.recipient_tag} on {fmtDate(plan.planned_date)}</p>
      {unsavedWork.banner && <div className="sm:col-span-3">{unsavedWork.banner}</div>}
      <label className="text-sm">Why <span className="text-[#9d3730]">*</span>
        <input id="plan_cancel_reason" className={`${control} mt-1`} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="for example recipient rejected on the day" required minLength={3} />
      </label>
      <label className="text-sm">The embryo's fate
        <select id="plan_cancel_fate" className={`${control} mt-1`} value={fate} onChange={(e) => setFate(e.target.value)}>
          {fates.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
        <span className="mt-1 block text-xs text-[#3F4758]">
          {plan.embryo_status === "Thawed" ? "A thawed embryo is never frozen again." : plan.embryo_status === "Frozen" ? "Never thawed: it stays in the bank." : "A fresh embryo returns to stock or is discarded."}
        </span>
      </label>
      <div className="flex items-end gap-2">
        <button type="submit" className={button}>Cancel the plan</button>
        <button type="button" className={button} onClick={onCancel}>Keep it</button>
      </div>
      {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-3">{error}</p>}
    </form>
  );
}

function PlanForm({ plans, onDone, onCancel }: { plans: Plan[]; onDone: (t: string) => void; onCancel: () => void }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const recipients = useAllRecipients();
  const embryos = useApiQuery<Embryo[]>("plan:embryos", async (signal) => {
    const lists = await Promise.all(["Transferable", "Frozen", "Thawed"].map((status) =>
      fetchAllPages<Embryo>("/embryos/", { status }, 100, 20, signal)));
    return lists.flat();
  });
  const blank = () => ({ recipient_id: "", embryo_id: "", planned_date: localToday() });
  const [v, setV] = useState(blank);
  // SRS USE-12: asked about before leaving, and kept as a draft until the plan is saved.
  const unsavedWork = useUnsavedWork({ form: "planned-transfer-new", values: v, initial: blank(), onRestore: setV });
  const [error, setError] = useState("");
  // A recipient or an embryo with an open plan is not offered again: one plan each (FR4.19).
  const sorted = useMemo(() => {
    const planned = new Set(plans.map((p) => p.recipient_id));
    return (recipients.data ?? []).filter((r) => !planned.has(r.recipient_id)).sort((a, b) => a.tag_id.localeCompare(b.tag_id));
  }, [recipients.data, plans]);
  const findRecipient = useFind(sorted, (r) => r.tag_id, (r) => String(r.recipient_id) === v.recipient_id);  // DEC-185
  const free = useMemo(() => {
    const reserved = new Set(plans.map((p) => p.embryo_id));
    return (embryos.data ?? []).filter((e) => !reserved.has(e.embryo_id));
  }, [embryos.data, plans]);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await api.post<Plan>("/vet/planned-transfers", {
        recipient_id: Number(v.recipient_id), embryo_id: Number(v.embryo_id), planned_date: v.planned_date });
      invalidateQueries("plan:embryos");  // it is no longer free to plan
      unsavedWork.saved();
      onDone(`Embryo ${nameOf(data.embryo_id)} is reserved for ${data.recipient_tag} on ${fmtDate(data.planned_date)}.`);
    } catch (err) {
      setError(errorText(err));
    }
  };
  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl border border-[var(--border)] p-3 sm:grid-cols-4" aria-label="Plan a transfer">
      {unsavedWork.banner && <div className="sm:col-span-4">{unsavedWork.banner}</div>}
      <label className="text-sm">Recipient <span className="text-[#9d3730]">*</span>
        <FindInList id="plan_recipient_find" query={findRecipient.query} onQuery={findRecipient.setQuery}
          shown={findRecipient.shown.length} total={findRecipient.total} what="recipient" />
        <select id="plan_recipient" className={`${control} mt-1`} value={v.recipient_id} onChange={(e) => setV((s) => ({ ...s, recipient_id: e.target.value }))} required>
          <option value="">Choose the recipient</option>
          {findRecipient.shown.map((r) => { const gone = goneOn(r, v.planned_date); return <option key={r.recipient_id} value={r.recipient_id} disabled={gone !== null}>{r.tag_id}{gone ? ` (${gone})` : ""}</option>; })}
        </select>
      </label>
      <label className="text-sm">Embryo <span className="text-[#9d3730]">*</span>
        <select id="plan_embryo" className={`${control} mt-1`} value={v.embryo_id} onChange={(e) => setV((s) => ({ ...s, embryo_id: e.target.value }))} required>
          <option value="">Choose the embryo</option>
          {free.map((e) => (
            <option key={e.embryo_id} value={e.embryo_id}>
              {embryoName(e)} · {[e.stage != null && `stage ${e.stage}`, e.grade != null && `grade ${e.grade}`, e.status].filter(Boolean).join(" · ")}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm">Planned for <span className="text-[#9d3730]">*</span>
        <input id="plan_date" type="date" className={`${control} mt-1`} min={localToday()} value={v.planned_date}
          onChange={(e) => setV((s) => ({ ...s, planned_date: e.target.value }))} required />
      </label>
      <div className="flex items-end gap-2">
        <button type="submit" className={button}>Reserve the embryo</button>
        <button type="button" className={button} onClick={onCancel}>Close</button>
      </div>
      {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-4">{error}</p>}
    </form>
  );
}
