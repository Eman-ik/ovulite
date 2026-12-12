import { useState } from "react";

/**
 * A long list's finder (DEC-185, P1 phase 5): keeps only the choices whose words hold what is typed; the chosen entry
 * stays offered whatever is typed. `components/common/FindInList.tsx` draws the box, shown only for a list longer
 * than FIND_FROM.
 */
export const FIND_FROM = 25;

export function useFind<T>(items: T[], words: (item: T) => string, chosen: (item: T) => boolean) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  // A few thousand short strings: filtered on each render, so the chosen entry is always today's.
  const shown = q ? items.filter((item) => chosen(item) || words(item).toLowerCase().includes(q)) : items;
  return { query, setQuery, shown, total: items.length };
}
