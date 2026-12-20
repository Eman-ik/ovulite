// The pregnancy checks due, as the bell reads them (DEC-170). Kept apart from BellChecks.tsx, which exports only a component.
/** One group of pregnancy checks due, as GET /notifications/checks gives it (DEC-170): the worklist's rows, grouped. */
export type CheckAlert = {
  key: string;
  kind: "first" | "recheck" | "second" | "plan";
  state: "overdue" | "due" | "to schedule";
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  count: number;
  transfer_ids: number[];
  et_numbers: (number | null)[];
  /** DEC-186: a "plan" group names its planned transfers here (transfer_ids then holds the plans' keys). */
  labels?: string[];
  /** DEC-175: the client orders these checks serve, by code. */
  orders?: string[];
  link: string;
};
export type CheckAlerts = { as_of: string; alerts: CheckAlert[] };

/** Each transfer in a group is one item the bell can clear: a transfer that moves to another group (due to overdue) is new. */
export const checkKey = (group: CheckAlert, index: number) => `${group.key}:${group.transfer_ids[index]}`;
export const checkKeys = (groups: CheckAlert[]) => groups.flatMap((g) => g.transfer_ids.map((_, i) => checkKey(g, i)));

/** A client order's work that rings this person's bell: an order to start (DEC-173), then each next step, IVM and IVF,
 *  embryos, transfer (DEC-174). Theirs, their team's, or overdue for an administrator. */
export type OrderAlert = {
  key: string;
  order_id: number;
  code: string | null;
  client_id?: number | null;
  client_name: string | null;
  title: string;
  detail: string;
  due_on: string | null;
  state: "overdue" | "today" | "due" | "upcoming";
  why: string;
  link: string;
};
export type OrderAlerts = { as_of: string; alerts: OrderAlert[] };

/** A step shows again when its day, its state or whose it is changes (a plan moved, a day that passes). */
export const orderKey = (a: OrderAlert) => `order:${a.key}:${a.due_on ?? ""}:${a.state}:${a.why}`;
