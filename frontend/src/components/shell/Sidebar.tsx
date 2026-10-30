import { Link, useLocation } from "react-router-dom";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { canSee, findActiveItem, NAV_SECTIONS } from "@/app/navigation";
import type { PermissionSet } from "@/lib/roleRoutes";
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
  const active = findActiveItem(pathname);
  const sections = NAV_SECTIONS.map((s) => ({ ...s, items: s.items.filter((i) => canSee(permissions, i)) })).filter(
    (s) => s.items.length > 0
  );

  return (
    <div className="flex h-full flex-col">
      <Link
        to="/dashboard"
        onClick={onNavigate}
        className={cn("flex items-center gap-3 py-5", collapsed ? "justify-center px-2" : "px-5")}
        aria-label="OVULITE dashboard"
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
            {section.items.map((item) => {
              const isActive = active?.path === item.path;
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  onClick={onNavigate}
                  aria-current={isActive ? "page" : undefined}
                  title={collapsed ? `${item.label}${item.availability === "planned" ? " (planned)" : ""}` : undefined}
                  aria-label={collapsed ? item.label : undefined}
                  className={cn("nav-item", isActive && "nav-item-active", collapsed && "justify-center px-0")}
                >
                  <item.icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} aria-hidden />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                  {!collapsed && item.availability === "planned" && <span className="nav-planned">Planned</span>}
                </Link>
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
