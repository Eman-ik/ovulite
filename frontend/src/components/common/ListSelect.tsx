import type { ListName } from "@/lib/resources";
import { useControlledList } from "@/lib/resources";

/**
 * SRS FR2.12 (Phase 4a): a value chosen from its controlled list (culture media, semen suppliers), never typed. A value
 * recorded before the list existed stays shown and selected, so editing an old record keeps it.
 */
export default function ListSelect({ listName, value, onChange, id, className, emptyLabel = "Not recorded" }: {
  listName: ListName; value: string; onChange: (value: string) => void; id?: string; className?: string;
  emptyLabel?: string;
}) {
  const items = useControlledList(listName);
  const names = (items.data ?? []).map((i) => i.name);
  const kept = value && !names.some((n) => n.toLowerCase() === value.toLowerCase()) ? [value] : [];
  return (
    <select id={id} className={className} value={value} onChange={(e) => onChange(e.target.value)} data-list={listName}>
      <option value="">{items.loading && !items.data ? "Loading…" : emptyLabel}</option>
      {[...kept, ...names].map((name) => <option key={name} value={name}>{name}</option>)}
    </select>
  );
}
