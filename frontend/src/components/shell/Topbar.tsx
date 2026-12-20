import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertTriangle, Bell, ChevronDown, KeyRound, LogOut, Menu, Settings } from "lucide-react";
import api from "@/lib/api";
import { apiErrorDetail, useApiQuery } from "@/lib/useApiQuery";
import { useReloadOnSave } from "@/lib/useReloadOnSave";
import { viewAsRole } from "@/lib/viewAs";
import type { DashboardAlertsResponse } from "@/lib/types";
import { getRoleDisplayName, type PermissionSet } from "@/lib/roleRoutes";
import { useAuth } from "@/contexts/auth";
import { cn } from "@/lib/utils";
import { BellChecks, BellOrders, SeenButton } from "./BellChecks";
import { checkKeys, lateMessagesKey, orderKey, withLateness, type CheckAlerts, type OrderAlerts } from "./checkAlerts";
import { WAITING, useWaitingCounts } from "./waiting";
import { useDismiss } from "./useDismiss";

const CONTROL =
  "inline-flex h-10 items-center gap-2 rounded-xl border border-[var(--border)] bg-white px-3 text-sm text-[var(--foreground)] transition hover:bg-[#F4F7F9]";

export function Topbar({ permissions, onOpenMenu }: { permissions: PermissionSet; onOpenMenu: () => void }) {
  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-white/75 backdrop-blur-xl">
      <div className="flex flex-wrap items-center gap-2 px-4 py-2.5 lg:px-6">
        <button type="button" className={cn(CONTROL, "w-10 justify-center px-0 lg:hidden")} onClick={onOpenMenu} aria-label="Open menu">
          <Menu className="h-5 w-5" aria-hidden />
        </button>
        <div className="ml-auto flex items-center gap-2">
          <NotificationsMenu permissions={permissions} />
          <UserMenu />
        </div>
      </div>
    </header>
  );
}

/* ── Notifications: the dashboard's live alerts and the pregnancy checks due ─ */

const SEVERITY_TONE: Record<string, string> = {
  critical: "text-[#9d3730]",
  warning: "text-[#7a5a12]",
  info: "text-[#35748a]",
};

/* What the bell has cleared (owner, 8 December; DEC-170). An alert leaves when its work is done (the bell reads the records
   again after every save), when it is opened, or with "Seen" or "Clear notifications" (DEC-200); opening the bell does not
   clear it. Only something new (an alert, a count that rises, a check that falls due
   or becomes overdue) shows again. Kept on the server for each account (DEC-190, GET and PUT /notifications/seen), so it
   follows the person to another computer; this browser keeps a copy, and the only copy while viewing as another role. */
const CLEARED_PREFIX = "ovulite.bell.cleared.";
const CLEARED_EVENT = "ovulite-bell-cleared";
type ClearedBell = { alerts: string[]; waiting: Record<string, number>; checks: string[]; orders: string[] };
const alertKey = (a: DashboardAlertsResponse["alerts"][number]) => `${a.metric_key}|${a.detail}`;
// DEC-197: of what waits for an administrator the bell names only a client's new message, where an order begins; sign-ups,
// review flags and quality alerts wait on the home page, in the sidebar and on their own pages.
const BELL_WAITING = [WAITING.messages];
const WAITING_KEYS: string[] = BELL_WAITING.map((x) => x.key);

function parseCleared(raw: string): ClearedBell {
  try {
    const v = JSON.parse(raw || "null");
    if (v && Array.isArray(v.alerts) && v.waiting && typeof v.waiting === "object") {
      return { alerts: v.alerts, waiting: v.waiting, checks: Array.isArray(v.checks) ? v.checks : [], orders: Array.isArray(v.orders) ? v.orders : [] };
    }
  } catch { /* unreadable: nothing cleared yet */ }
  return { alerts: [], waiting: {}, checks: [], orders: [] };
}

function subscribeCleared(onChange: () => void): () => void {
  window.addEventListener(CLEARED_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CLEARED_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function writeCleared(key: string, next: ClearedBell): void {
  localStorage.setItem(key, JSON.stringify(next));
  window.dispatchEvent(new Event(CLEARED_EVENT));
}

function NotificationsMenu({ permissions }: { permissions: PermissionSet }) {
  const { user } = useAuth();
  const storeKey = `${CLEARED_PREFIX}${user?.user_id ?? "signed-out"}`;
  const [open, setOpen] = useState(false);
  const snapshot = useCallback(() => localStorage.getItem(storeKey) ?? "", [storeKey]);
  const raw = useSyncExternalStore(subscribeCleared, snapshot);
  const cleared = useMemo(() => parseCleared(raw), [raw]);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);
  // DEC-190: what was cleared is the account's, on the server; viewing as another role changes nothing there.
  const [keepError, setKeepError] = useState<string | null>(null);
  const save = useCallback((next: ClearedBell) => {
    writeCleared(storeKey, next);
    if (!user || viewAsRole()) return;
    api.put("/notifications/seen", next).then(() => setKeepError(null),
      (err) => setKeepError(apiErrorDetail(err) ?? "the server did not answer"));
  }, [storeKey, user]);
  useEffect(() => {
    if (!user || viewAsRole()) return;
    let live = true;
    api.get<ClearedBell>("/notifications/seen").then((r) => {
      if (!live) return;
      const kept = parseCleared(JSON.stringify(r.data));
      const here = parseCleared(localStorage.getItem(storeKey) ?? "");
      const empty = (c: ClearedBell) => !c.alerts.length && !c.checks.length && !c.orders.length && !Object.keys(c.waiting).length;
      // The account's marks win; marks made in this browser before they were kept on the server are carried there once.
      if (!empty(kept)) writeCleared(storeKey, kept);
      else if (!empty(here)) save(here);
    }, (err) => { if (live) setKeepError(apiErrorDetail(err) ?? "the server did not answer"); });
    return () => { live = false; };
  }, [user, storeKey, save]);
  // The administrator is told through the client's order only (the owner, 20 December; DEC-197).
  const oversees = permissions.canManageUsers;
  const { data, error, loading, reload: reloadAlerts } = useApiQuery<DashboardAlertsResponse>(
    oversees ? null : "dashboard/alerts:global",
    (signal) => api.get<DashboardAlertsResponse>("/dashboard/alerts", { signal }).then((r) => r.data),
    { staleMs: 2 * 60_000 }
  );
  // Pregnancy checks due: the veterinarian's work, so the veterinarian's bell (DEC-197).
  const checks = useApiQuery<CheckAlerts>(
    permissions.canEnterETData && !oversees ? "notifications/checks" : null,
    (signal) => api.get<CheckAlerts>("/notifications/checks", { signal }).then((r) => r.data),
    { staleMs: 2 * 60_000 }
  );
  // Client orders to start (DEC-173): the server sends only this person's (theirs, anyone's, or overdue for an administrator).
  const orders = useApiQuery<OrderAlerts>(
    permissions.canViewRecords ? "notifications/orders" : null,
    (signal) => api.get<OrderAlerts>("/notifications/orders", { signal }).then((r) => r.data),
    { staleMs: 2 * 60_000 }
  );
  const { reload: reloadChecks } = checks;
  const { reload: reloadOrders } = orders;
  useReloadOnSave(useCallback(() => { reloadAlerts(); reloadChecks(); reloadOrders(); }, [reloadAlerts, reloadChecks, reloadOrders]));
  const orderAlerts = useMemo(() => withLateness(orders.data), [orders.data]);
  const alerts = useMemo(() => data?.alerts ?? [], [data]);
  const checkGroups = useMemo(() => checks.data?.alerts ?? [], [checks.data]);
  const waiting = useWaitingCounts();
  const clearedAlerts = new Set(cleared.alerts);
  const clearedChecks = useMemo(() => new Set(cleared.checks), [cleared]);
  const clearedOrders = useMemo(() => new Set(cleared.orders), [cleared]);
  const shownAlerts = alerts.filter((a) => !clearedAlerts.has(alertKey(a)));
  // A count that falls below what was cleared (a message answered) lowers the mark, so a later arrival shows again.
  useEffect(() => {
    // Only a count that has loaded can fall: an absent one has not arrived yet, and must not reset the mark.
    const lower = WAITING_KEYS.filter((k) => typeof waiting[k] === "number" && waiting[k] < (cleared.waiting[k] ?? 0));
    if (!lower.length) return;
    const next: ClearedBell = { ...cleared, waiting: { ...cleared.waiting } };
    for (const k of lower) next.waiting[k] = waiting[k] ?? 0;
    save(next);
  }, [waiting, cleared, save]);
  const unseenWaiting = (key: string) => Math.max(0, (waiting[key] ?? 0) - (cleared.waiting[key] ?? 0));
  // The red number counts what needs someone (owner, 8 December): the second checks to schedule, which have no deadline,
  // are listed but never counted.
  const waitingTotal = WAITING_KEYS.reduce((sum, k) => sum + unseenWaiting(k), 0);
  const freshChecks = checkKeys(checkGroups.filter((g) => g.severity !== "info")).filter((k) => !clearedChecks.has(k)).length;
  // DEC-202: messages waiting too long count as one item; its mark is kept with the alerts'.
  const late = oversees ? orders.data?.late_messages ?? null : null;
  const lateKey = late ? lateMessagesKey(late) : "";
  const lateShown = !!late && !clearedAlerts.has(lateKey);
  const urgent = shownAlerts.filter((a) => a.severity !== "info").length;
  // Every order still to start that is this person's counts: it is work handed to them.
  // The administrator's are counted by order, as they are shown.
  const freshSteps = orderAlerts.filter((o) => !clearedOrders.has(orderKey(o)));
  const freshOrders = oversees ? new Set(freshSteps.map((o) => o.order_id)).size : freshSteps.length;
  const badge = urgent + waitingTotal + freshChecks + freshOrders + (lateShown ? 1 : 0);
  const anything = badge > 0 || shownAlerts.length > 0 || WAITING_KEYS.some((k) => unseenWaiting(k) > 0)
    || checkKeys(checkGroups).some((k) => !clearedChecks.has(k)) || freshOrders > 0;
  // Everything listed now is cleared; it comes back only when something new arrives.
  const clearAll = () =>
    save({
      alerts: [...alerts.map(alertKey), ...(lateKey ? [lateKey] : [])],
      waiting: Object.fromEntries(WAITING_KEYS.filter((k) => typeof waiting[k] === "number").map((k) => [k, waiting[k] as number])),
      checks: checkKeys(checkGroups),
      orders: orderAlerts.map(orderKey),
    });
  // One item seen (DEC-190). Marks of items no longer listed are dropped, so the account's marks stay small.
  const seen = (part: "alerts" | "checks" | "orders", keys: string[]) => {
    const listed = { alerts: alerts.map(alertKey), checks: checkKeys(checkGroups), orders: orderAlerts.map(orderKey) }[part];
    const loaded = { alerts: !!data, checks: !!checks.data, orders: !!orders.data }[part];
    const kept = loaded ? cleared[part].filter((k) => listed.includes(k)) : cleared[part];
    save({ ...cleared, [part]: [...new Set([...kept, ...keys])] });
  };
  const opened = (part: "alerts" | "checks" | "orders") => (keys: string[]) => { seen(part, keys); close(); };
  // An order's page, opened from anywhere, has read what the bell says of it (DEC-200).
  const onOrder = Number(/^\/orders\/(\d+)$/.exec(useLocation().pathname)?.[1]) || null;
  const unread = onOrder ? freshSteps.filter((o) => o.order_id === onOrder).map(orderKey).join("\n") : "";
  useEffect(() => {
    if (unread) save({ ...cleared, orders: [...new Set([...cleared.orders, ...unread.split("\n")])] });
  }, [unread, cleared, save]);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={badge ? `Alerts: ${badge} new, not cleared` : "Alerts"}
        data-bell={badge > 0 ? "new" : "quiet"}
        className={cn(
          CONTROL,
          "relative justify-center",
          badge > 0 ? "border-[#9d3730] bg-[#9d3730] px-3 font-semibold text-white hover:bg-[#86302a]" : "w-10 px-0"
        )}
      >
        {badge > 0 && (
          <span aria-hidden className="pointer-events-none absolute -inset-1 rounded-[14px] ring-2 ring-[#9d3730]/50 motion-safe:animate-pulse" />
        )}
        <Bell className="h-[18px] w-[18px]" strokeWidth={badge > 0 ? 2.25 : 1.75} fill={badge > 0 ? "currentColor" : "none"} aria-hidden />
        {badge > 0 && (
          <span className="tabular-nums">
            {badge > 99 ? "99+" : badge}
            <span className="hidden sm:inline"> new</span>
          </span>
        )}
      </button>
      {open && (
        <div className="dash-card-tight absolute right-0 top-[calc(100%+0.4rem)] z-40 flex max-h-[calc(100dvh-5rem)] w-[min(24rem,calc(100vw-2rem))] flex-col !p-0 max-sm:fixed max-sm:inset-x-4 max-sm:top-16 max-sm:w-auto">
          <div className="flex shrink-0 items-start justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
            <div>
              <p className="text-sm font-semibold text-[var(--foreground)]">Alerts</p>
              <p className="text-xs text-[#3F4758]">Work done leaves by itself. One you open or mark seen leaves too, on any computer.</p>
            </div>
            <button
              type="button"
              onClick={clearAll}
              disabled={!anything}
              data-bell-clear
              className="shrink-0 rounded-lg border border-[#9d3730] px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[#9d3730] hover:text-white disabled:cursor-default disabled:border-[var(--border)] disabled:text-[#3F4758] disabled:hover:bg-transparent"
            >
              Clear notifications
            </button>
          </div>
          {/* Below the heading the menu scrolls, so the Clear button stays in sight however much is listed. */}
          <div className="min-h-0 flex-1 overflow-y-auto" data-bell-list>
          {WAITING_KEYS.some((k) => unseenWaiting(k) > 0) && (
            <div className="border-b border-[var(--border)] p-2">
              {BELL_WAITING.filter((x) => unseenWaiting(x.key) > 0).map((x) => (
                <Link key={x.key} to={x.path} onClick={() => { save({ ...cleared, waiting: { ...cleared.waiting, [x.key]: waiting[x.key] ?? 0 } }); close(); }} className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm text-[var(--foreground)] hover:bg-[var(--neutral-bg)]">
                  <span>{x.label}</span>
                  <span className="min-w-[1.5rem] text-right font-semibold tabular-nums">{unseenWaiting(x.key)}</span>
                </Link>
              ))}
            </div>
          )}
          {late && lateShown && (
            <div className="border-b border-[var(--border)] p-2" data-bell-late-messages>
              <div className="rounded-lg border-l-4 border-l-[#9d3730] bg-white/60 px-3 py-2">
                <p className="text-sm font-semibold text-[#9d3730]">{late.count === 1 ? "1 message" : `${late.count} messages`} waiting too long</p>
                <p className="text-xs text-[#3F4758]">Not answered, or contacted with nothing decided. The longest has waited {late.days} days.</p>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <Link to="/messages" onClick={() => opened("alerts")([lateKey])} className="inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]">Open Messages</Link>
                  <SeenButton onClick={() => seen("alerts", [lateKey])} what="Messages waiting too long" />
                </div>
              </div>
            </div>
          )}
          {checks.error && <p className="border-b border-[var(--border)] px-4 py-2 text-xs text-[#9d3730]">{checks.error}</p>}
          {orders.error && <p className="border-b border-[var(--border)] px-4 py-2 text-xs text-[#9d3730]">{orders.error}</p>}
          {keepError && (
            <p className="border-b border-[var(--border)] px-4 py-2 text-xs text-[#9d3730]" data-bell-keep-error>
              What you clear is kept in this browser only: {keepError}
            </p>
          )}
          <BellOrders oversees={oversees} orders={orderAlerts} cleared={clearedOrders} onOpen={opened("orders")}
            onSeen={(keys) => seen("orders", keys)} />
          <BellChecks groups={checkGroups} cleared={clearedChecks} onOpen={opened("checks")} onSeen={(keys) => seen("checks", keys)} />
          <div className="p-2">
            {loading && <p className="px-2 py-3 text-sm text-[#3F4758]">Loading…</p>}
            {error && <p className="px-2 py-3 text-sm text-[#9d3730]">{error}</p>}
            {!loading && !error && !anything && (
              <p className="px-2 py-3 text-sm text-[#3F4758]">Nothing new. What you cleared comes back only when something new arrives.</p>
            )}
            {shownAlerts.map((a, i) => (
              <div key={`${a.metric_key}-${i}`} className="flex gap-2.5 rounded-lg px-2 py-2">
                <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", SEVERITY_TONE[a.severity])} aria-hidden />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[var(--foreground)]">
                    {a.title}
                  </p>
                  <p className="text-xs text-[#3F4758]">{a.detail}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    {a.link && a.metric_key !== "qc_alerts_open" && (
                      <Link to={a.link} onClick={() => opened("alerts")([alertKey(a)])} className="inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]">Answer it</Link>
                    )}
                    <SeenButton onClick={() => seen("alerts", [alertKey(a)])} what={a.title} />
                  </div>
                </div>
              </div>
            ))}
          </div>
          </div>
          {permissions.canViewRecords && <div className="shrink-0 border-t border-[var(--border)] px-4 py-2.5">
            <Link to="/activity" onClick={close} className="text-xs font-medium text-[var(--foreground)] underline underline-offset-4">
              Open activity & tasks
            </Link>
          </div>}
        </div>
      )}
    </div>
  );
}

/* ── User menu ────────────────────────────────────────────────────────────── */

function initials(name: string): string {
  const parts = name.trim().split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
}

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);
  const name = user?.full_name || user?.username || "Signed in";

  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className={cn(CONTROL, "pl-1.5")} aria-label="Account menu">
        {/* Initials, not a third-party avatar service: the username stays on this server. */}
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#2E3645] text-[11px] font-semibold text-[#EAF1F1]">
          {initials(name)}
        </span>
        <span className="hidden max-w-[9rem] truncate text-sm font-medium lg:block">{name}</span>
        <ChevronDown className="hidden h-4 w-4 text-[#3F4758] lg:block" aria-hidden />
      </button>
      {open && (
        <div className="dash-card-tight absolute right-0 top-[calc(100%+0.4rem)] z-40 w-64 !p-1.5">
          <div className="px-3 py-2">
            <p className="truncate text-sm font-semibold text-[var(--foreground)]">{name}</p>
            <p className="truncate text-xs text-[#3F4758]">{getRoleDisplayName(user?.role)}</p>
            {user?.email && <p className="truncate text-xs text-[#3F4758]">{user.email}</p>}
          </div>
          <div className="my-1 border-t border-[var(--border)]" />
          <Link to="/settings" onClick={() => setOpen(false)} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-[var(--foreground)] hover:bg-[#F4F7F9]">
            <Settings className="h-4 w-4 text-[#3F4758]" aria-hidden /> Settings
          </Link>
          <Link to="/change-password" onClick={() => setOpen(false)} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-[var(--foreground)] hover:bg-[#F4F7F9]">
            <KeyRound className="h-4 w-4 text-[#3F4758]" aria-hidden /> Change password
          </Link>
          <button type="button" onClick={logout} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-[var(--foreground)] hover:bg-[#F4F7F9]">
            <LogOut className="h-4 w-4 text-[#3F4758]" aria-hidden /> Log out
          </button>
        </div>
      )}
    </div>
  );
}
