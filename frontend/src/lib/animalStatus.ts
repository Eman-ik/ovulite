/**
 * SRS FR2.27 (the Must gaps step 21): whether an animal can be chosen for an event on a date. The same rule as the
 * server's (app/services/animal_status.py), so a form does not offer what the server would refuse: a deactivated
 * animal, or one sold or moved, dead or culled on or before the event's date. An earlier event can still be entered.
 * The server decides; this only keeps the choice honest.
 */
export interface StatusOf {
  active?: boolean;
  status?: string;
  status_date?: string | null;
}

export function goneOn(animal: StatusOf | undefined, onDate?: string | null): string | null {
  if (!animal) return null;
  if (animal.active === false) return "deactivated";
  const status = animal.status ?? "Active";
  if (status === "Active") return null;
  if (onDate && animal.status_date && onDate < animal.status_date) return null;
  return `${status.toLowerCase()}${animal.status_date ? ` ${animal.status_date}` : ""}`;
}
