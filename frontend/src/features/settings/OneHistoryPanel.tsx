import { useState } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { confirmAction } from "@/lib/confirmAction";
import { useAllTechnicians, type ListItem } from "@/lib/resources";
import { apiErrorMessage, invalidateQueries, useApiQuery } from "@/lib/useApiQuery";

interface Entry { id: number; name: string; linked: number | null; reason: string | null; version?: number }
const control = "h-9 rounded-xl border border-[var(--border)] bg-white px-2.5 text-sm text-[var(--foreground)]";

/**
 * SRS FR8.16 (Phase 7f): when a renamed operator became a second record, or two media lots are one, an administrator says
 * so and their histories are counted together in quality control and the technicians' comparison. No record is changed,
 * the reason is kept and audited, and the link can be taken back.
 */
function OneHistory({ title, what, entries, link, kind }: {
  title: string; what: string; entries: Entry[]; kind: string; link: (entry: Entry, target: number | null, reason: string | null) => Promise<unknown>;
}) {
  const [from, setFrom] = useState("");
  const [into, setInto] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = (id: number | null) => entries.find((e) => e.id === id)?.name ?? "—";
  const linked = entries.filter((e) => e.linked != null);
  const act = async (entry: Entry, target: number | null, why: string | null) => {
    setBusy(true);
    setError(null);
    try {
      await link(entry, target, why);
      setFrom("");
      setInto("");
      setReason("");
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="space-y-2" data-one-history={kind}>
      <h3 className="text-sm font-semibold text-[#2E3645]">{title}</h3>
      <ul className="space-y-1 text-sm">
        {linked.map((e) => (
          <li key={e.id} className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[#2E3645]">{e.name} is counted with {name(e.linked)} <span className="text-xs text-[#3F4758]">({e.reason})</span></span>
            <button type="button" disabled={busy} className="rounded-lg px-2 py-1 text-xs font-medium text-[#3F4758] hover:bg-black/[0.04]"
              onClick={() => { if (confirmAction(`Count ${e.name} on its own again?`)) void act(e, null, null); }}>Take back</button>
          </li>
        ))}
        {linked.length === 0 && <li className="text-xs text-[#3F4758]">Every {what} has a history of its own.</li>}
      </ul>
      {entries.length > 1 && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(ev) => {
          ev.preventDefault();
          const entry = entries.find((e) => e.id === Number(from));
          if (!entry || !confirmAction(`Count ${entry.name} together with ${name(Number(into))}? Their records stay as they are.`)) return;
          void act(entry, Number(into), reason.trim());
        }}>
          <label className="text-xs text-[#3F4758]">This {what} *
            <select required aria-label={`${title}: this ${what}`} value={from} onChange={(e) => setFrom(e.target.value)} className={`${control} mt-1 block`}>
              <option value="">Choose</option>
              {entries.filter((e) => e.linked == null).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select></label>
          <label className="text-xs text-[#3F4758]">is counted with *
            <select required aria-label={`${title}: counted with`} value={into} onChange={(e) => setInto(e.target.value)} className={`${control} mt-1 block`}>
              <option value="">Choose</option>
              {entries.filter((e) => e.linked == null && String(e.id) !== from).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select></label>
          <label className="grow text-xs text-[#3F4758]">Reason *
            <input required minLength={3} maxLength={300} aria-label={`${title}: reason`} value={reason} onChange={(e) => setReason(e.target.value)} className={`${control} mt-1 block w-full`} /></label>
          <button type="submit" disabled={busy || !from || !into || reason.trim().length < 3} className={`${control} text-xs font-medium disabled:opacity-60`}>Count together</button>
        </form>
      )}
      {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
    </section>
  );
}

export function OneHistoryPanel() {
  const technicians = useAllTechnicians();
  const media = useApiQuery<ListItem[]>("list:controlled-all:culture_medium", (signal) =>
    api.get<ListItem[]>("/lists/culture_medium", { params: { include_inactive: true }, signal }).then((r) => r.data));
  return (
    <Panel title="One history" description="A renamed operator recorded twice, or media lots that were merged (SRS FR8.16): their histories are counted together. A technician renamed on their own record needs nothing here.">
      <div className="grid gap-6 lg:grid-cols-2">
        <OneHistory kind="technicians" title="Technicians" what="technician"
          entries={(technicians.data ?? []).map((t) => ({ id: t.technician_id, name: t.name, linked: t.same_person_as_id ?? null, reason: t.same_person_reason ?? null, version: t.version }))}
          link={async (e, target, reason) => {
            await api.post(`/technicians/${e.id}/same-person`, { same_person_as_id: target, reason }, { params: { version: e.version } });
            invalidateQueries("list:technicians");
            technicians.reload();
          }} />
        <OneHistory kind="media" title="Culture media" what="medium"
          entries={(media.data ?? []).map((i) => ({ id: i.item_id, name: i.name, linked: i.merged_into_id ?? null, reason: i.merged_reason ?? null }))}
          link={async (e, target, reason) => {
            await api.post(`/lists/culture_medium/${e.id}/merge`, { into_item_id: target, reason });
            invalidateQueries("list:controlled");
            media.reload();
          }} />
      </div>
    </Panel>
  );
}
