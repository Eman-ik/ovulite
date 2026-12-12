import { FIND_FROM } from "@/lib/useFind";

/**
 * A long list's finder (DEC-185, P1 phase 5): a box above a select of hundreds of animals that keeps only the choices
 * whose words hold what is typed (`useFind()` in `lib/useFind.ts`). The select itself is unchanged (same id, same
 * value): the finder only shortens it. Shown only for a list longer than FIND_FROM.
 */
export function FindInList({ id, query, onQuery, shown, total, what, by = "tag" }: {
  id: string;
  query: string;
  onQuery: (value: string) => void;
  shown: number;
  total: number;
  what: string;
  by?: string;
}) {
  if (total <= FIND_FROM && !query) return null;
  return (
    <div className="flex items-center gap-2" data-find-in-list={id}>
      <input id={id} type="search" value={query} onChange={(e) => onQuery(e.target.value)}
        placeholder={`Find a ${what} by ${by}`} aria-label={`Find a ${what} by ${by}`} autoComplete="off"
        className="h-8 w-full rounded-lg border border-[var(--border)] bg-white px-2 text-xs" />
      <span className="shrink-0 text-[11px] text-[#3F4758]" aria-live="polite" data-find-count>
        {query.trim() ? `${shown} of ${total}` : `${total}`}
      </span>
    </div>
  );
}
