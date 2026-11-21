import { Suspense, useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { X } from "lucide-react";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import { LoadingSkeleton } from "@/components/common/states";
import { canSee, findActiveItem, isTabActive } from "@/app/navigation";
import { permissionsOf } from "@/lib/roleRoutes";
import { useAuth } from "@/contexts/auth";
import { cn } from "@/lib/utils";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { SkippedRecordsBanner } from "./SkippedRecordsBanner";

const COLLAPSE_KEY = "ovulite_sidebar_collapsed";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

export default function AppShell() {
  const { user } = useAuth();
  const permissions = permissionsOf(user);  // SRS FR2.26: a data manager imports
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const active = findActiveItem(pathname);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      /* storage blocked: the preference just does not persist */
    }
  }, [collapsed]);

  // The drawer closes itself on navigation (Sidebar onNavigate).
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    document.title = active ? `${active.label} · OVULITE` : "OVULITE";
  }, [active]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMobileOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  const tabs = (active?.tabs ?? []).filter((t) => canSee(permissions, t));

  return (
    <div className="ov-app relative isolate flex min-h-screen text-[var(--foreground)]">
      <SilkBackdrop />
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium"
      >
        Skip to content
      </a>

      <aside
        className={cn(
          "ov-sidebar sticky top-0 hidden h-screen shrink-0 border-r border-black/10 transition-[width] duration-200 lg:block",
          collapsed ? "w-[76px]" : "w-[264px]"
        )}
      >
        <Sidebar permissions={permissions} collapsed={collapsed} onToggleCollapsed={() => setCollapsed((c) => !c)} />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 bg-[#1B2030]/50 backdrop-blur-sm lg:hidden" onClick={() => setMobileOpen(false)}>
          <aside
            className="ov-sidebar relative h-full w-[284px] max-w-[85vw]"
            onClick={(e) => e.stopPropagation()}
            aria-label="Menu"
          >
            <button
              type="button"
              className="absolute right-3 top-5 rounded-lg p-2 text-[var(--sidebar-muted)] hover:bg-[var(--sidebar-hover)]"
              onClick={() => setMobileOpen(false)}
              aria-label="Close menu"
            >
              <X className="h-5 w-5" aria-hidden />
            </button>
            <Sidebar permissions={permissions} collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar permissions={permissions} onOpenMenu={() => setMobileOpen(true)} />
        <SkippedRecordsBanner />

        {tabs.length > 1 && (
          <nav aria-label={`${active?.label} pages`} className="custom-scrollbar overflow-x-auto px-4 pt-4 lg:px-8">
            <div className="inline-flex gap-1 rounded-2xl border border-[var(--border)] bg-white/80 p-1 backdrop-blur">
              {tabs.map((t) => {
                const on = isTabActive(pathname, t, tabs);
                return (
                  <Link key={t.path} to={t.path} aria-current={on ? "page" : undefined} className={cn("module-tab", on && "module-tab-active")}>
                    {t.label}
                  </Link>
                );
              })}
            </div>
          </nav>
        )}

        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 pb-10 pt-5 outline-none lg:px-8">
          <Suspense fallback={<div className="dash-card"><LoadingSkeleton rows={8} label="Loading page" /></div>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
