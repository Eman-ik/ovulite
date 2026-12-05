import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Bell, ChevronDown, KeyRound, LogOut, Menu, Settings } from "lucide-react";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import type { DashboardAlertsResponse } from "@/lib/types";
import { getRoleDisplayName, type PermissionSet } from "@/lib/roleRoutes";
import { useAuth } from "@/contexts/auth";
import { cn } from "@/lib/utils";
import { BellQcAlerts } from "./BellQcAlerts";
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

/* ── Notifications: the dashboard's live alerts ──────────────────────────── */

const SEVERITY_TONE: Record<string, string> = {
  critical: "text-[#9d3730]",
  warning: "text-[#7a5a12]",
  info: "text-[#35748a]",
};

/* What the bell has shown: opening it marks what is listed as seen, so only something new (or a count that rises) shows
   again (owner, 3 December: "disappear until something new arrives"). Kept in this browser only. */
const SEEN_KEY = "ovulite.bell.seen";
const SEEN_EVENT = "ovulite-bell-seen";
type SeenBell = { alerts: string[]; waiting: Record<string, number> };
const alertKey = (a: DashboardAlertsResponse["alerts"][number]) => `${a.metric_key}|${a.detail}`;
const WAITING_KEYS = Object.values(WAITING).map((x) => x.key);

function parseSeen(raw: string): SeenBell {
  try {
    const v = JSON.parse(raw || "null");
    if (v && Array.isArray(v.alerts) && v.waiting && typeof v.waiting === "object") return v as SeenBell;
  } catch { /* unreadable: nothing seen yet */ }
  return { alerts: [], waiting: {} };
}

function rawSeen(): string {
  return localStorage.getItem(SEEN_KEY) ?? "";
}

function subscribeSeen(onChange: () => void): () => void {
  window.addEventListener(SEEN_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(SEEN_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function writeSeen(next: SeenBell): void {
  localStorage.setItem(SEEN_KEY, JSON.stringify(next));
  window.dispatchEvent(new Event(SEEN_EVENT));
}

function NotificationsMenu({ permissions }: { permissions: PermissionSet }) {
  const [open, setOpen] = useState(false);
  const raw = useSyncExternalStore(subscribeSeen, rawSeen);
  const seen = useMemo(() => parseSeen(raw), [raw]);
  // What had been seen when the menu opened. The open menu lists against it, so what was new stays readable while the
  // menu is open, although opening marks it seen at once and the badge clears (DEF-05, Chapter 5 Phase 8).
  const [openedOn, setOpenedOn] = useState<SeenBell | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => {
    setOpen(false);
    setOpenedOn(null);
  }, []);
  const toggle = () => {
    if (open) return close();
    setOpenedOn(seen);
    setOpen(true);
  };
  useDismiss(ref, open, close);
  const { data, error, loading } = useApiQuery<DashboardAlertsResponse>(
    "dashboard/alerts:global",
    (signal) => api.get<DashboardAlertsResponse>("/dashboard/alerts", { signal }).then((r) => r.data),
    { staleMs: 2 * 60_000 }
  );
  const alerts = useMemo(() => data?.alerts ?? [], [data]);
  const waiting = useWaitingCounts();
  // The list is read against what had been seen when the menu opened; the badge against what is seen now.
  const listedAgainst = open && openedOn ? openedOn : seen;
  const listedSeen = new Set(listedAgainst.alerts);
  const shownAlerts = alerts.filter((a) => !listedSeen.has(alertKey(a)));
  const seenNow = new Set(seen.alerts);
  // While the menu is open, everything it lists is seen, including counts or alerts that load after the click.
  useEffect(() => {
    if (!open) return;
    const next: SeenBell = {
      alerts: alerts.map(alertKey),
      waiting: Object.fromEntries(WAITING_KEYS.filter((k) => typeof waiting[k] === "number").map((k) => [k, waiting[k] as number])),
    };
    if (JSON.stringify(next) !== JSON.stringify(seen)) writeSeen(next);
  }, [open, alerts, waiting, seen]);
  // A count that falls below what was seen (a message answered) lowers the seen mark, so a later arrival shows again.
  useEffect(() => {
    // Only a count that has loaded can fall: an absent one has not arrived yet, and must not reset the seen mark.
    const lower = WAITING_KEYS.filter((k) => typeof waiting[k] === "number" && waiting[k] < (seen.waiting[k] ?? 0));
    if (!lower.length) return;
    const next: SeenBell = { ...seen, waiting: { ...seen.waiting } };
    for (const k of lower) next.waiting[k] = waiting[k] ?? 0;
    writeSeen(next);
  }, [waiting, seen]);
  const unseenWaiting = (key: string, against: SeenBell = listedAgainst) => Math.max(0, (waiting[key] ?? 0) - (against.waiting[key] ?? 0));
  const waitingTotal = WAITING_KEYS.reduce((sum, k) => sum + unseenWaiting(k, seen), 0);
  const urgent = alerts.filter((a) => !seenNow.has(alertKey(a)) && a.severity !== "info").length;
  const badge = urgent + waitingTotal;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-label={badge ? `Alerts and waiting work, ${badge} to look at` : "Alerts"}
        className={cn(CONTROL, "relative w-10 justify-center px-0")}
      >
        <Bell className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden />
        {badge > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#9d3730] px-1 text-[10px] font-semibold text-white">
            {badge}
          </span>
        )}
      </button>
      {open && (
        <div className="dash-card-tight absolute right-0 top-[calc(100%+0.4rem)] z-40 w-[min(22rem,calc(100vw-2rem))] !p-0">
          <div className="border-b border-[var(--border)] px-4 py-3">
            <p className="text-sm font-semibold text-[var(--foreground)]">Alerts</p>
            <p className="text-xs text-[#3F4758]">Computed from current records. Press Answer it to open the page that deals with it.</p>
          </div>
          {WAITING_KEYS.some((k) => unseenWaiting(k) > 0) && (
            <div className="border-b border-[var(--border)] p-2">
              {Object.values(WAITING).filter((x) => unseenWaiting(x.key) > 0).map((x) => (
                <Link key={x.key} to={x.path} onClick={close} className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm text-[var(--foreground)] hover:bg-[var(--neutral-bg)]">
                  <span>{x.label}</span>
                  <span className="min-w-[1.5rem] text-right font-semibold tabular-nums">{unseenWaiting(x.key)}</span>
                </Link>
              ))}
            </div>
          )}
          <div className="max-h-[26rem] overflow-y-auto p-2">
            {loading && <p className="px-2 py-3 text-sm text-[#3F4758]">Loading…</p>}
            {error && <p className="px-2 py-3 text-sm text-[#9d3730]">{error}</p>}
            {!loading && !error && alerts.length === 0 && <p className="px-2 py-3 text-sm text-[#3F4758]">No alerts right now.</p>}
            {!loading && !error && alerts.length > 0 && shownAlerts.length === 0 && <p className="px-2 py-3 text-sm text-[#3F4758]">Nothing new since you last looked.</p>}
            {shownAlerts.map((a, i) => (
              <div key={`${a.metric_key}-${i}`} className="flex gap-2.5 rounded-lg px-2 py-2">
                <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", SEVERITY_TONE[a.severity])} aria-hidden />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[var(--foreground)]">
                    {a.title}
                  </p>
                  <p className="text-xs text-[#3F4758]">{a.detail}</p>
                  {a.link && a.metric_key !== "qc_alerts_open" && (
                    <Link to={a.link} onClick={close} className="mt-1 inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]">Answer it</Link>
                  )}
                </div>
              </div>
            ))}
            {permissions.canManageUsers && <BellQcAlerts onLeave={close} />}
          </div>
          {permissions.canViewRecords && <div className="border-t border-[var(--border)] px-4 py-2.5">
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
