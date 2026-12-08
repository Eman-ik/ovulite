// The pregnancy checks due, as the bell reads them (DEC-170). Kept apart from BellChecks.tsx, which exports only a component.
/** One group of pregnancy checks due, as GET /notifications/checks gives it (DEC-170): the worklist's rows, grouped. */
export type CheckAlert = {
  key: string;
  kind: "first" | "recheck" | "second";
  state: "overdue" | "due" | "to schedule";
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  count: number;
  transfer_ids: number[];
  et_numbers: (number | null)[];
  link: string;
};
export type CheckAlerts = { as_of: string; alerts: CheckAlert[] };

/** Each transfer in a group is one item the bell can clear: a transfer that moves to another group (due to overdue) is new. */
export const checkKey = (group: CheckAlert, index: number) => `${group.key}:${group.transfer_ids[index]}`;
export const checkKeys = (groups: CheckAlert[]) => groups.flatMap((g) => g.transfer_ids.map((_, i) => checkKey(g, i)));
