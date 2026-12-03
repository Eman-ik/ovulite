import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Bell, CalendarRange, ChevronDown, KeyRound, LogOut, Menu, Moon, Settings, Sun, X } from "lucide-react";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import type { DashboardAlertsResponse, DashboardFilterOptions } from "@/lib/types";
import { getRoleDisplayName, type PermissionSet } from "@/lib/roleRoutes";
import { useAuth } from "@/contexts/auth";
import { useTheme } from "@/contexts/theme";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { datesReady } from "@/components/dashboard/dashboardFilters";
import { fmtDate, isoDaysAgo, todayIso } from "@/lib/format";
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
        <div className="order-last flex w-full flex-wrap items-center gap-2 md:order-none md:w-auto">
          {permissions.canViewRecords && <FarmSelector />}
          <DateRangeMenu />
        </div>
        <div className="ml-auto flex items-center gap-2">
          <NotificationsMenu permissions={permissions} />
          <UserMenu />
        </div>
      </div>
    </header>
  );
}

/* ── Farm selector ────────────────────────────────────────────────────────── */

function FarmSelector() {
  const { farm, setFarm } = useWorkspace();
  const { data } = useApiQuery<DashboardFilterOptions>(
    "dashboard/filters",
    (signal) => api.get<DashboardFilterOptions>("/dashboard/filters", { signal }).then((r) => r.data),
    { staleMs: 5 * 60_000 }
  );
  const farms = data?.farm_locations ?? [];
  return (
    <label className="relative">
      <span className="sr-only">Farm</span>
      <select
        value={farm ?? ""}
        onChange={(e) => setFarm(e.target.value || undefined)}
        className={cn(CONTROL, "max-w-[13rem] appearance-none pr-8", farm && "border-[#2E3645] font-medium")}
        title="Farm, as recorded on recipients, OPU sessions and transfers"
      >
        <option value="">All farms</option>
        {farms.map((f) => (
          <option key={f} value={f}>
            {f}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#3F4758]" aria-hidden />
    </label>
  );
}

/* ── Date range ───────────────────────────────────────────────────────────── */

const PRESETS: Array<{ label: string; from: () => string | undefined }> = [
  { label: "Last 30 days", from: () => isoDaysAgo(30) },
  { label: "Last 90 days", from: () => isoDaysAgo(90) },
  { label: "Last 12 months", from: () => isoDaysAgo(365) },
  { label: "This year", from: () => `${new Date().getFullYear()}-01-01` },
];

function DateRangeMenu() {
  const { dateFrom, dateTo, setDateRange } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [from, setFrom] = useState(dateFrom ?? "");
  const [to, setTo] = useState(dateTo ?? "");
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);

  const label =
    dateFrom || dateTo ? `${dateFrom ? fmtDate(dateFrom) : "Start"} – ${dateTo ? fmtDate(dateTo) : "Today"}` : "All dates";
  // Neither date or both, each from 2000 on, the first not after the second (datesReady): the server answers no half range.
  const invalid = !datesReady(from || undefined, to || undefined);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => {
          if (!open) {
            setFrom(dateFrom ?? "");
            setTo(dateTo ?? "");
          }
          setOpen(!open);
        }}
        aria-expanded={open}
        className={cn(CONTROL, (dateFrom || dateTo) && "border-[#2E3645] font-medium")}
      >
        <CalendarRange className="h-4 w-4 text-[#3F4758]" aria-hidden />
        <span className="whitespace-nowrap">{label}</span>
      </button>
      {(dateFrom || dateTo) && (
        <button
          type="button"
          onClick={() => setDateRange(undefined, undefined)}
          className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full border border-[var(--border)] bg-white text-[#3F4758] hover:text-[#2E3645]"
          aria-label="Clear date range"
        >
          <X className="h-3 w-3" aria-hidden />
        </button>
      )}
      {open && (
        <div className="dash-card-tight absolute left-0 top-[calc(100%+0.4rem)] z-40 w-72 space-y-3 md:left-auto md:right-0">
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setDateRange(p.from(), todayIso());
                  setOpen(false);
                }}
                className="rounded-lg border border-[var(--border)] px-2 py-1 text-xs text-[var(--foreground)] hover:bg-[#F4F7F9]"
              >
                {p.label}
              </button>
            ))}
            <button
              type="button"
              onClick={() => {
                setDateRange(undefined, undefined);
                setOpen(false);
              }}
              className="rounded-lg border border-[var(--border)] px-2 py-1 text-xs text-[var(--foreground)] hover:bg-[#F4F7F9]"
            >
              All dates
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-[#3F4758]">
              From
              <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="mt-1 h-9 w-full rounded-lg border border-[var(--border)] px-2 text-sm text-[var(--foreground)]" />
            </label>
            <label className="text-xs text-[#3F4758]">
              To
              <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="mt-1 h-9 w-full rounded-lg border border-[var(--border)] px-2 text-sm text-[var(--foreground)]" />
            </label>
          </div>
          {invalid && <p className="text-xs text-[#9d3730]">{from && to && from > to ? "The start date is after the end date." : "Choose both dates, from 2000 on, or neither."}</p>}
          <button
            type="button"
            disabled={invalid}
            onClick={() => {
              setDateRange(from || undefined, to || undefined);
              setOpen(false);
            }}
            className="h-9 w-full rounded-lg bg-[#2E3645] text-sm font-medium text-[#EAF1F1] disabled:opacity-50"
          >
            Apply
          </button>
        </div>
      )}
    </div>
  );
}

/* ── Notifications: the dashboard's live alerts ──────────────────────────── */

const SEVERITY_TONE: Record<string, string> = {
  critical: "text-[#9d3730]",
  warning: "text-[#7a5a12]",
  info: "text-[#35748a]",
};

function NotificationsMenu({ permissions }: { permissions: PermissionSet }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);
  const { data, error, loading } = useApiQuery<DashboardAlertsResponse>(
    "dashboard/alerts:global",
    (signal) => api.get<DashboardAlertsResponse>("/dashboard/alerts", { signal }).then((r) => r.data),
    { staleMs: 2 * 60_000 }
  );
  const alerts = data?.alerts ?? [];
  const urgent = alerts.filter((a) => a.severity !== "info").length;
  const waiting = useWaitingCounts();
  const waitingTotal = Object.values(WAITING).reduce((sum, x) => sum + (waiting[x.key] ?? 0), 0);
  const badge = urgent + waitingTotal;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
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
          {Object.values(WAITING).some((x) => (waiting[x.key] ?? 0) > 0) && (
            <div className="border-b border-[var(--border)] p-2">
              {Object.values(WAITING).filter((x) => (waiting[x.key] ?? 0) > 0).map((x) => (
                <Link key={x.key} to={x.path} onClick={() => setOpen(false)} className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm text-[var(--foreground)] hover:bg-[var(--neutral-bg)]">
                  <span>{x.label}</span>
                  <span className="min-w-[1.5rem] text-right font-semibold tabular-nums">{waiting[x.key]}</span>
                </Link>
              ))}
            </div>
          )}
          <div className="max-h-[26rem] overflow-y-auto p-2">
            {loading && <p className="px-2 py-3 text-sm text-[#3F4758]">Loading…</p>}
            {error && <p className="px-2 py-3 text-sm text-[#9d3730]">{error}</p>}
            {!loading && !error && alerts.length === 0 && <p className="px-2 py-3 text-sm text-[#3F4758]">No alerts right now.</p>}
            {alerts.map((a, i) => (
              <div key={`${a.metric_key}-${i}`} className="flex gap-2.5 rounded-lg px-2 py-2">
                <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", SEVERITY_TONE[a.severity])} aria-hidden />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[var(--foreground)]">
                    {a.title}
                  </p>
                  <p className="text-xs text-[#3F4758]">{a.detail}</p>
                  {a.link && a.metric_key !== "qc_alerts_open" && (
                    <Link to={a.link} onClick={() => setOpen(false)} className="mt-1 inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]">Answer it</Link>
                  )}
                </div>
              </div>
            ))}
            {permissions.canManageUsers && <BellQcAlerts onLeave={() => setOpen(false)} />}
          </div>
          {permissions.canViewRecords && <div className="border-t border-[var(--border)] px-4 py-2.5">
            <Link to="/activity" onClick={() => setOpen(false)} className="text-xs font-medium text-[var(--foreground)] underline underline-offset-4">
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
  const { theme, toggleTheme } = useTheme();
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
          <button type="button" onClick={toggleTheme} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-[var(--foreground)] hover:bg-[#F4F7F9]">
            {theme === "light" ? <Moon className="h-4 w-4 text-[#3F4758]" aria-hidden /> : <Sun className="h-4 w-4 text-[#3F4758]" aria-hidden />}
            {theme === "light" ? "Deeper background" : "Lighter background"}
          </button>
          <button type="button" onClick={logout} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-[var(--foreground)] hover:bg-[#F4F7F9]">
            <LogOut className="h-4 w-4 text-[#3F4758]" aria-hidden /> Log out
          </button>
        </div>
      )}
    </div>
  );
}
