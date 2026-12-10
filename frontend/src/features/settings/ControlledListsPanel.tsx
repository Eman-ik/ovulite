import { useState } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { apiErrorMessage, invalidateQueries, useApiQuery } from "@/lib/useApiQuery";
import type { ListItem, ListName } from "@/lib/resources";

const LISTS: { name: ListName; title: string; usedBy: string; addedOnOrder?: boolean }[] = [
  { name: "culture_medium", title: "Culture media", usedBy: "an IVM batch's medium, an IVF batch's culture and fertilization media" },
  { name: "semen_supplier", title: "Semen suppliers", usedBy: "a sire's semen supplier" },
  // DEC-172: a new breed is one a client brings, added on that client's order (Client orders, + New breed).
  { name: "breed", title: "Breeds", usedBy: "an order's donor, sire and recipient breeds", addedOnOrder: true },
];

/**
 * SRS FR2.12 (Phase 4a, migration 045): the controlled lists the laboratory's forms choose from. An entry is retired,
 * never deleted, so the records that name it still read; the server refuses a value not on its list.
 */
function ListEditor({ name, title, usedBy, addedOnOrder }: { name: ListName; title: string; usedBy: string; addedOnOrder?: boolean }) {
  const items = useApiQuery<ListItem[]>(`list:controlled-all:${name}`, (signal) =>
    api.get<ListItem[]>(`/lists/${name}`, { params: { include_inactive: true }, signal }).then((r) => r.data));
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // The forms' cached lists are dropped, and this list is read again: dropping the cache alone left the panel as it
  // was until the page was reloaded.
  const refresh = () => {
    invalidateQueries(`list:controlled`);
    items.reload();
  };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      refresh();
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="space-y-2" data-controlled-list={name}>
      <h3 className="text-sm font-semibold text-[#2E3645]">{title}</h3>
      <p className="text-xs text-[#3F4758]">Chosen for {usedBy}.</p>
      <ul className="space-y-1 text-sm">
        {(items.data ?? []).map((item) => (
          <li key={item.item_id} className="flex items-center justify-between gap-2">
            <span className={item.active ? "text-[#2E3645]" : "text-[#3F4758] line-through"}>{item.name}</span>
            {item.merged_into_id != null && <span className="text-xs text-[#3F4758]">counted with {(items.data ?? []).find((o) => o.item_id === item.merged_into_id)?.name}</span>}
            <button type="button" disabled={busy} className="rounded-lg px-2 py-1 text-xs font-medium text-[#3F4758] hover:bg-black/[0.04]"
              onClick={() => void run(() => api.patch(`/lists/${name}/${item.item_id}`, { active: !item.active }))}>
              {item.active ? "Retire" : "Bring back"}
            </button>
          </li>
        ))}
        {items.data && items.data.length === 0 && <li className="text-xs text-[#3F4758]">Nothing on this list yet.</li>}
      </ul>
      {addedOnOrder ? (
        <p className="text-xs text-[#3F4758]">A new breed is added on the order of the client who brings it (Client orders, + New breed).</p>
      ) : (
      <form className="flex gap-2" onSubmit={(e) => {
        e.preventDefault();
        if (!draft.trim()) return;
        void run(async () => { await api.post(`/lists/${name}`, { name: draft.trim() }); setDraft(""); });
      }}>
        <input aria-label={`New ${title.toLowerCase()} entry`} value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={120}
          className="h-9 flex-1 rounded-xl border border-[var(--border)] bg-white px-3 text-sm" />
        <button type="submit" disabled={busy || !draft.trim()} className="h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
          Add
        </button>
      </form>
      )}
      {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
    </section>
  );
}

export function ControlledListsPanel() {
  return (
    <Panel title="Lists" description="What the laboratory's forms choose from (SRS FR2.12). Retired entries stay on the records that name them.">
      <div className="grid gap-6 md:grid-cols-2">
        {LISTS.map((list) => <ListEditor key={list.name} {...list} />)}
      </div>
    </Panel>
  );
}
