import { readPregnancy } from "./pregnancy";

/**
 * When a first pregnancy check is due: SRS Appendix F's first-check window, the same as the worklist's
 * (backend/app/services/worklist.py) and the dashboard's "pregnancy checks due" count. No PC1 result and 25–60 days
 * since transfer is due; past 60 days with still no result is overdue. A transfer lost to follow-up takes no check
 * (FR4.20). A transfer with any recorded PC1 value, including one that needs review, is not "due" here; review cases
 * have their own list, and unresolved rechecks and second checks are on the worklist (Activity & Tasks).
 */
export const PC_DUE_WINDOW = { due: 25, overdue: 60 } as const;

export type DueState = "has_result" | "not_yet" | "due" | "overdue" | "undated" | "lost_to_follow_up";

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

export function checkDue(t: { et_date: string | null; pc1_result: string | null; follow_up_lost_on?: string | null;
  follow_up_lost_reason?: string | null }, today = new Date()): DueReading {
  const days = daysSince(t.et_date, today);
  if (readPregnancy(t.pc1_result).status !== "no_result") return { state: "has_result", label: "Checked", days };
  // DEC-186: a failed transfer (embryo not deposited) takes no check either, and says so.
  if (t.follow_up_lost_on) return { state: "lost_to_follow_up", days,
    label: t.follow_up_lost_reason === "Failed" ? "Transfer failed" : "Lost to follow-up" };
  if (days == null) return { state: "undated", label: "No transfer date", days };
  if (days > PC_DUE_WINDOW.overdue) return { state: "overdue", label: "Overdue", days };
  if (days >= PC_DUE_WINDOW.due) return { state: "due", label: "Due", days };
  return { state: "not_yet", label: `Due in ${PC_DUE_WINDOW.due - days} d`, days };
}
