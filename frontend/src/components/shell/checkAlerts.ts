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
  /** Days past its day, for an overdue step (worked out here from the answer's day, DEC-200). */
  late_days?: number;
};
export type OrderAlerts = { as_of: string; alerts: OrderAlert[]; late_messages?: LateMessages | null };
/** DEC-202: visitors' messages waiting too long; named again when one more waits and after each further week. */
export type LateMessages = { count: number; days: number };

/** Each overdue step with the days it is late. */
export const withLateness = (answer: OrderAlerts | undefined): OrderAlert[] => (answer?.alerts ?? []).map((a) =>
  a.state === "overdue" && a.due_on ? { ...a, late_days: Math.round((Date.parse(answer!.as_of) - Date.parse(a.due_on)) / 86_400_000) } : a);

/** Work opened but still not done is named again after each further week of delay (the owner, 20 December; DEC-200). */
export const REMIND_EVERY_DAYS = 7;

export const lateMessagesKey = (late: LateMessages) => `late-messages:${late.count}:${Math.floor(late.days / REMIND_EVERY_DAYS)}`;

/** A step shows again when its day, its state or whose it is changes (a plan moved, a day that passes), when another check of
 *  the order falls overdue, and after each further week of delay. */
export const orderKey = (a: OrderAlert) => {
  const weeks = Math.floor((a.late_days ?? 0) / REMIND_EVERY_DAYS);
  return `order:${a.key}:${a.due_on ?? ""}:${a.state}:${a.why}${a.key.startsWith("check:") ? `:${a.detail.length}:${a.detail.slice(0, 300)}` : ""}${weeks > 0 ? `:week ${weeks}` : ""}`;
};
