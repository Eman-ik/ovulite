import { Suspense, useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import { X } from "lucide-react";
import { ZoomControl } from "./ZoomControl";
import { DEFAULT_ZOOM, nearestZoom } from "./zoomLevels";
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
const ZOOM_KEY = "ovulite_page_zoom";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

function readZoom(): number {
  try {
    const raw = localStorage.getItem(ZOOM_KEY);
    return raw === null ? DEFAULT_ZOOM : nearestZoom(Number(raw));
  } catch {
    return DEFAULT_ZOOM;
  }
}

/** The colour blobs that drift behind the white page. Decoration only: positions and sizes, never data. */
const BLOBS = [
  { cls: "bg-[#5EEAD4]/35", size: "h-[28rem] w-[28rem]", pos: "-left-40 top-[-8rem]", delay: "0s" },
  { cls: "bg-[#14B8A6]/20", size: "h-[24rem] w-[24rem]", pos: "right-[-6rem] top-[18%]", delay: "-7s" },
  { cls: "bg-[#99F6E4]/40", size: "h-[20rem] w-[20rem]", pos: "left-[30%] bottom-[-8rem]", delay: "-13s" },
  { cls: "bg-[#0F766E]/12", size: "h-[18rem] w-[18rem]", pos: "right-[20%] bottom-[10%]", delay: "-4s" },
];

export default function AppShell() {
  const { user } = useAuth();
  const permissions = permissionsOf(user);  // SRS FR2.26: a data manager imports
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [zoom, setZoom] = useState(readZoom);
  const reduceMotion = useReducedMotion();
  const active = findActiveItem(pathname);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      /* storage blocked: the preference just does not persist */
    }
  }, [collapsed]);

  useEffect(() => {
    try {
      localStorage.setItem(ZOOM_KEY, String(zoom));
    } catch {
      /* storage blocked: the zoom just does not persist */
    }
  }, [zoom]);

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
      {/* Drifting colour behind the white page, so it never reads as plain. Decoration only. */}
      <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
        {BLOBS.map((b, i) => (
          <span
            key={i}
            className={`ov-blob absolute ${b.size} ${b.pos} ${b.cls} rounded-full blur-3xl`}
            style={{ animationDelay: reduceMotion ? undefined : b.delay }}
          />
        ))}
      </div>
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

        {/* Zoom applies to the page content only: the sidebar and the topbar keep their size. */}
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 pb-10 pt-5 outline-none lg:px-8" style={{ zoom }}>
          <Suspense fallback={<div className="dash-card"><LoadingSkeleton rows={8} label="Loading page" /></div>}>
            {/* A page zooms in as it arrives. Keyed by the route, so every move between pages plays it again. */}
            <motion.div
              key={pathname}
              initial={reduceMotion ? false : { opacity: 0, scale: 0.97, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              transition={{ duration: 0.34, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <Outlet />
            </motion.div>
          </Suspense>
        </main>
        <ZoomControl zoom={zoom} onChange={setZoom} />
      </div>
    </div>
  );
}
