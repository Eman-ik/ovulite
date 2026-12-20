/**
 * The heat day and the estrus date are one fact (SRS FR4.27, DEC-199): the heat day is the days from the estrus to the
 * transfer. A form that takes one works out the other with these, so the two never disagree.
 */
const DAY = 86_400_000;
const at = (iso: string) => (/^20\d{2}-\d{2}-\d{2}$/.test(iso) ? Date.parse(`${iso}T00:00:00Z`) : NaN);

/** The heat day for an estrus date and a transfer date; "" while either is missing or the estrus is after the transfer. */
export function heatDayOf(estrus: string, transfer: string): string {
  const days = (at(transfer) - at(estrus)) / DAY;
  return Number.isFinite(days) && days >= 0 ? String(days) : "";
}

/** The estrus date a heat day means for a transfer date; "" while either is missing or the day is negative. */
export function estrusDateOf(heatDay: string, transfer: string): string {
  const start = at(transfer);
  return /^\d{1,2}$/.test(heatDay.trim()) && Number.isFinite(start)
    ? new Date(start - Number(heatDay) * DAY).toISOString().slice(0, 10) : "";
}
