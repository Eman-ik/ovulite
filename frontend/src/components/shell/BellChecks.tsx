import { Link } from "react-router-dom";
import { stepAction } from "@/lib/orderSteps";
import { etLabel } from "@/lib/etNumber";
import { cn } from "@/lib/utils";
import { fmtDate } from "@/lib/format";
import { paths } from "@/lib/entityPaths";
import { checkKey, orderKey, type CheckAlert, type OrderAlert } from "./checkAlerts";

const TONE: Record<CheckAlert["severity"], { bar: string; text: string; chip: string }> = {
  critical: { bar: "border-l-[#9d3730]", text: "text-[#9d3730]", chip: "bg-[#9d3730] text-white" },
  warning: { bar: "border-l-[#7a5a12]", text: "text-[#7a5a12]", chip: "bg-[#7a5a12] text-white" },
  info: { bar: "border-l-[#35748a]", text: "text-[#35748a]", chip: "bg-[#35748a] text-white" },
};
const NAMED = 4;
const ACTION = "inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]";

/** Marks one item seen (DEC-190): it leaves the bell until something about it changes, as Clear notifications does for all. */
export function SeenButton({ onClick, what }: { onClick: () => void; what: string }) {
  return (
    <button type="button" onClick={onClick} aria-label={`Seen: ${what}`} data-bell-seen
      className="rounded-md border border-[var(--border)] bg-white px-2 py-0.5 text-xs font-medium text-[var(--foreground)] hover:bg-[#F4F7F9]">
      Seen
    </button>
  );
}

/** The pregnancy checks not cleared yet, by group, most pressing first (owner, 8 December; DEC-170). */
export function BellChecks({ groups, cleared, onOpen, onSeen }: {
  groups: CheckAlert[]; cleared: Set<string>; onOpen: (keys: string[]) => void; onSeen: (keys: string[]) => void;
}) {
  const shown = groups
    .map((g) => ({ g, fresh: g.transfer_ids.map((_, i) => i).filter((i) => !cleared.has(checkKey(g, i))) }))
    .filter((x) => x.fresh.length > 0);
  if (!shown.length) return null;
  return (
    <div className="border-b border-[var(--border)] p-2" data-bell-checks>
      <p className="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-[#3F4758]">
        {shown.some(({ g }) => g.kind === "plan") ? "Planned transfers and pregnancy checks" : "Pregnancy checks"}
      </p>
      {shown.map(({ g, fresh }) => {
        const tone = TONE[g.severity];
        const named = fresh.slice(0, NAMED).map((i) => (g.labels && g.labels[i])
          ?? etLabel({ et_number: g.et_numbers[i], transfer_id: g.transfer_ids[i] }));
        return (
          <div key={g.key} className={cn("mb-1.5 rounded-lg border-l-4 bg-white/60 px-3 py-2", tone.bar)} data-check-group={g.key}>
            <div className="flex items-start justify-between gap-3">
              <p className={cn("text-sm font-semibold", tone.text)}>{g.title}</p>
              <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums", tone.chip)}>
                {fresh.length} new
              </span>
            </div>
            <p className="text-xs text-[#3F4758]">{g.detail}</p>
            {g.orders && g.orders.length > 0 && (
              <p className="text-xs text-[#3F4758]" data-check-orders>For {g.orders.length === 1 ? "order" : "orders"} {g.orders.join(", ")}</p>
            )}
            <p className="mt-0.5 text-xs text-[var(--foreground)]">
              {named.join(", ")}{fresh.length > NAMED ? ` and ${fresh.length - NAMED} more` : ""}
              {g.count > fresh.length ? ` (${g.count} in all on the worklist)` : ""}
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <Link to={g.link} onClick={() => onOpen(fresh.map((i) => checkKey(g, i)))} className={ACTION}>Open the worklist</Link>
              <SeenButton onClick={() => onSeen(fresh.map((i) => checkKey(g, i)))} what={g.title} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

const ORDER_TONE: Record<OrderAlert["state"], keyof typeof TONE> = { overdue: "critical", today: "warning", due: "warning", upcoming: "info" };
const ORDER_WHEN: Record<OrderAlert["state"], string> = { overdue: "overdue since", today: "today,", due: "due", upcoming: "on" };
const ORDER_RANK: Record<OrderAlert["state"], number> = { overdue: 0, today: 1, due: 2, upcoming: 3 };
/** A step overdue for longer than this is folded away under its own heading (DEC-190): still there, not in the way. */
export const OLD_OVERDUE_DAYS = 14;

const pressing = (a: OrderAlert, b: OrderAlert) => ORDER_RANK[a.state] - ORDER_RANK[b.state] || (a.due_on ?? "9").localeCompare(b.due_on ?? "9");

/** The steps by order, each order's most pressing step first, and the orders by their most pressing step. */
function byOrder(steps: OrderAlert[]): OrderAlert[][] {
  const groups = new Map<number, OrderAlert[]>();
  for (const step of [...steps].sort(pressing)) groups.set(step.order_id, [...(groups.get(step.order_id) ?? []), step]);
  return [...groups.values()];
}

/** The client orders' work that is this person's, not cleared yet, one card per order (owner, 10 December; DEC-173, DEC-174,
 *  DEC-190). Steps overdue for more than two weeks are folded under their own heading. An administrator's card says whose
 *  order it is and what it waits for, and opens the order or the client (the owner, 20 December; DEC-197). */
export function BellOrders({ oversees, orders, cleared, onOpen, onSeen }: {
  oversees: boolean; orders: OrderAlert[]; cleared: Set<string>; onOpen: (keys: string[]) => void; onSeen: (keys: string[]) => void;
}) {
  const shown = orders.filter((o) => !cleared.has(orderKey(o)));
  if (!shown.length) return null;
  const old = (o: OrderAlert) => (o.late_days ?? 0) > OLD_OVERDUE_DAYS;
  const recent = shown.filter((o) => !old(o));
  const older = shown.filter(old);
  const card = (steps: OrderAlert[]) => <OrderCard key={steps[0].order_id} oversees={oversees} steps={steps} onOpen={onOpen} onSeen={onSeen} />;
  return (
    <div className="border-b border-[var(--border)] p-2" data-bell-orders>
      <p className="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-[#3F4758]">Client orders</p>
      {byOrder(recent).map(card)}
      {older.length > 0 && (
        <details className="mt-1 rounded-lg px-2 py-1" data-bell-older>
          <summary className="cursor-pointer text-xs font-semibold text-[#9d3730]">
            Overdue for more than {OLD_OVERDUE_DAYS} days ({older.length === 1 ? "1 step" : `${older.length} steps`})
          </summary>
          <div className="mt-1.5">{byOrder(older).map(card)}</div>
        </details>
      )}
    </div>
  );
}

function OrderCard({ oversees, steps, onOpen, onSeen }: { oversees: boolean; steps: OrderAlert[]; onOpen: (keys: string[]) => void; onSeen: (keys: string[]) => void }) {
  const first = steps[0];
  const tone = TONE[ORDER_TONE[first.state]];
  const name = first.code ?? `Order ${first.order_id}`;
  return (
    <div className={cn("mb-1.5 rounded-lg border-l-4 bg-white/60 px-3 py-2", tone.bar)} data-bell-order={first.order_id}>
      <div className="flex items-start justify-between gap-3">
        <p className={cn("text-sm font-semibold", tone.text)}>{name}</p>
        <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums", tone.chip)}>
          {steps.length === 1 ? "1 step" : `${steps.length} steps`}
        </span>
      </div>
      <p className="text-xs text-[#3F4758]">{first.client_name ?? "Client not recorded"}</p>
      <ul className="mt-1 space-y-1.5">
        {steps.map((o) => {
          const when = o.late_days ? `${o.late_days === 1 ? "1 day" : `${o.late_days} days`} late, since ${fmtDate(o.due_on!)}`
            : o.due_on ? `${ORDER_WHEN[o.state]} ${fmtDate(o.due_on)}` : ORDER_WHEN[o.state];
          return (
            <li key={o.key} className="border-t border-[var(--border)] pt-1.5 first:border-t-0 first:pt-0" data-bell-step={o.key} data-bell-step-state={o.state}>
              <p className="text-sm text-[var(--foreground)]">
                <span className="font-medium">{o.title}</span> <span className="text-xs text-[#3F4758]">({o.why})</span>
              </p>
              {/* How the work is done is for the person who does it; an administrator reads whose it is and since when. */}
              <p className="text-xs text-[#3F4758]">{oversees && !o.key.startsWith("check:") ? when : `${o.detail} (${when})`}</p>
              {!oversees && <div className="mt-1 flex flex-wrap items-center gap-2">
                <Link to={o.link} onClick={() => onOpen([orderKey(o)])} className={ACTION}>
                  {stepAction(o.key.split(":")[0], o.link, o.title.startsWith("Insemination") ? "Insemination" : "OPU")}
                </Link>
                <SeenButton onClick={() => onSeen([orderKey(o)])} what={`${name}, ${o.title}`} />
              </div>}
            </li>
          );
        })}
      </ul>
      {oversees && (
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <Link to={paths.order(first.order_id)} onClick={() => onOpen(steps.map(orderKey))} className={ACTION}>Open the order</Link>
          {first.client_id != null && (
            <Link to={paths.client(first.client_id)} onClick={() => onOpen(steps.map(orderKey))} className="text-xs font-medium underline underline-offset-4">The client's page</Link>
          )}
          <SeenButton onClick={() => onSeen(steps.map(orderKey))} what={name} />
        </div>
      )}
    </div>
  );
}
