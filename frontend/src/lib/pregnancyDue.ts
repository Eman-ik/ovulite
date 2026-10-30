import { readPregnancy } from "./pregnancy";

/**
 * When a first pregnancy check is due. Mirrors the dashboard's
 * "pregnancy checks due" count (backend/app/api/dashboard.py): no PC1 result
 * and 30–60 days since transfer is due; past 60 days with still no result is
 * overdue. A transfer with any recorded PC1 value, including one that needs
 * review, is not "due" here; review cases have their own list.
 */
export const PC_DUE_WINDOW = { due: 30, overdue: 60 } as const;

export type DueState = "has_result" | "not_yet" | "due" | "overdue" | "undated";

export interface DueReading {
  state: DueState;
  label: string;
  days: number | null;
}

const MS_PER_DAY = 86_400_000;

export function daysSince(isoDate: string | null | undefined, today = new Date()): number | null {
  if (!isoDate) return null;
  const [y, m, d] = isoDate.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return null;
  const then = Date.UTC(y, m - 1, d);
  const now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((now - then) / MS_PER_DAY);
}

export function checkDue(t: { et_date: string | null; pc1_result: string | null }, today = new Date()): DueReading {
  const days = daysSince(t.et_date, today);
  if (readPregnancy(t.pc1_result).status !== "no_result") return { state: "has_result", label: "Checked", days };
  if (days == null) return { state: "undated", label: "No transfer date", days };
  if (days > PC_DUE_WINDOW.overdue) return { state: "overdue", label: "Overdue", days };
  if (days >= PC_DUE_WINDOW.due) return { state: "due", label: "Due", days };
  return { state: "not_yet", label: `Due in ${PC_DUE_WINDOW.due - days} d`, days };
}
