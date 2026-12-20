/**
 * The animals a form offers for a client order (DEC-198): when the order asks for a breed, only those of that breed, and
 * the one already chosen. When none of that breed is registered every animal stays offered, and `note` says so.
 */
export function ofOrderBreed<T extends { breed?: string | null }>(
  items: T[], breed: string | null | undefined, what: string, chosen: (item: T) => boolean,
): { offered: T[]; note: string | null } {
  const wanted = breed?.trim();
  if (!wanted || !items.length) return { offered: items, note: null };
  const fits = (item: T) => (item.breed ?? "").trim().toLowerCase() === wanted.toLowerCase();
  const count = items.filter(fits).length;
  if (!count) return { offered: items, note: `The order asks for ${wanted}; no ${what} of that breed is registered.` };
  return { offered: items.filter((i) => fits(i) || chosen(i)), note: `The order asks for ${wanted}: only ${wanted} ${what}s are listed (${count}).` };
}
