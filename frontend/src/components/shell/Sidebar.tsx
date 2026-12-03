import { Fragment } from "react";
import { Link, useLocation } from "react-router-dom";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { activeEntry, menuFor } from "@/app/navigation";
import { WAITING, useWaitingCounts } from "./waiting";
import { useAuth } from "@/contexts/auth";
import { normalizeRole, type PermissionSet } from "@/lib/roleRoutes";
import { cn } from "@/lib/utils";
import ovuliteMark from "@/assets/ovulite-mark.png";

export function Sidebar({
  permissions,
  collapsed,
  onToggleCollapsed,
  onNavigate,
}: {
  permissions: PermissionSet;
  collapsed: boolean;
  /** Omitted in the mobile drawer, which is never collapsed. */
  onToggleCollapsed?: () => void;
  onNavigate?: () => void;
}) {
  const { pathname } = useLocation();
  const { user } = useAuth();
  // Each role's own menu (FR1.17, FR7.11; FRONTEND_SPEC §3): only its work, in its words, never a page it cannot open.
  const sections = menuFor(normalizeRole(user?.role), permissions);
  const active = activeEntry(sections, pathname);
  const waiting = useWaitingCounts();
  // The count shown beside a sidebar label, for the entries that have one.
  const countFor = (path: string): number | undefined => {
    const w = Object.values(WAITING).find((x) => x.path === path);
    return w ? waiting[w.key] : undefined;
  };

  return (
    <div className="flex h-full flex-col">
      <Link
        to="/dashboard"
        onClick={onNavigate}
        className={cn("flex items-center gap-3 py-5", collapsed ? "justify-center px-2" : "px-5")}
        aria-label="OVULITE home"
      >
        <span className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-[#EAF1F1]">
          <img src={ovuliteMark} alt="" className="h-full w-full object-cover" />
        </span>
        {!collapsed && (
          <span className="min-w-0">
            <span className="block text-[15px] font-semibold leading-tight tracking-[0.08em] text-[var(--sidebar-text)]">
              OVULITE
            </span>
            <span className="block text-[10.5px] text-[var(--sidebar-muted)]">From Oocyte to Outcome</span>
          </span>
        )}
      </Link>

      <nav aria-label="Main" className="custom-scrollbar flex-1 space-y-4 overflow-y-auto px-3 pb-4">
        {sections.map((section) => (
          <div key={section.label} className="space-y-0.5">
            {collapsed ? (
              <div className="mx-2 mb-2 border-t border-[var(--sidebar-border)]" aria-hidden />
            ) : (
              <p className="nav-section-label mb-1.5">{section.label}</p>
            )}
            {section.entries.map((item, i) => {
              const isActive = active === item.path;
              const previousGroup = section.entries[i - 1]?.group;
              return (
                <Fragment key={item.path}>
                  {!collapsed && item.group && item.group !== previousGroup && (
                    <p className="nav-section-label mt-2">{item.group}</p>
                  )}
                  <Link
                    to={item.path}
                    onClick={onNavigate}
                    aria-current={isActive ? "page" : undefined}
                    title={collapsed ? item.label : undefined}
                    aria-label={collapsed ? item.label : undefined}
                    className={cn("nav-item", isActive && "nav-item-active", collapsed && "justify-center px-0")}
                  >
                    <item.icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} aria-hidden />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  {!collapsed && (countFor(item.path) ?? 0) > 0 && (
                    <span
                      className="ml-auto min-w-[1.5rem] rounded-full px-1.5 py-0.5 text-center text-[11px] font-semibold tabular-nums"
                      style={{ background: "var(--sidebar-active)", color: "var(--sidebar-active-text)" }}
                      aria-label={`${countFor(item.path)} waiting`}
                    >
                      {countFor(item.path)}
                    </span>
                  )}
                  </Link>
                </Fragment>
              );
            })}
          </div>
        ))}
      </nav>

      {onToggleCollapsed && (
        <div className="border-t border-[var(--sidebar-border)] p-3">
          <button
            type="button"
            onClick={onToggleCollapsed}
            className={cn("nav-item w-full", collapsed && "justify-center px-0")}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : undefined}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden />
            ) : (
              <>
                <PanelLeftClose className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden />
                <span>Collapse</span>
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}
