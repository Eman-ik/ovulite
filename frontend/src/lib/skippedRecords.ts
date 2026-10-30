import { useSyncExternalStore } from "react";

/**
 * Records a list endpoint refused to return (see fetchAllPagesIsolating).
 * The shell shows a banner while any are outstanding, so totals that leave
 * them out never look complete.
 */

export interface SkippedRecord {
  /** The nearest loaded ids either side, to find the row in the database. */
  afterId: number | null;
  beforeId: number | null;
}

export interface SkippedReport {
  /** How many rows the list holds that were not loaded. */
  count: number;
  /** The individually located ones (isolation may stop before finding all). */
  located: SkippedRecord[];
}

let state: Record<string, SkippedReport> = {};
const listeners = new Set<() => void>();

export function reportSkipped(list: string, report: SkippedReport) {
  if ((state[list]?.count ?? 0) === 0 && report.count === 0) return;
  state = { ...state, [list]: report };
  listeners.forEach((l) => l());
}

export function useSkippedRecords(): Record<string, SkippedReport> {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => state
  );
}

/** The loaded ids on either side of each refused row. */
export function neighbours<T>(items: T[], skippedAt: number[], id: (row: T) => number): SkippedRecord[] {
  return skippedAt.map((at) => ({
    afterId: at > 0 ? id(items[at - 1]) : null,
    beforeId: at < items.length ? id(items[at]) : null,
  }));
}
