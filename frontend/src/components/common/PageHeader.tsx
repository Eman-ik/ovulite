import type { ReactNode } from "react";
import { Filter, Info } from "lucide-react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * How a screen treats the topbar's farm and date selection. `true` applies it;
 * a string explains why it does not (shown to the user, so write it for them).
 */
export interface ScopeSupport {
  farm?: true | string;
  dates?: true | string;
}

export function PageHeader({
  title,
  description,
  eyebrow,
  actions,
  scope,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  eyebrow?: ReactNode;
  actions?: ReactNode;
  scope?: ScopeSupport;
  className?: string;
}) {
  return (
    <header
      className={cn(
        "relative mb-5 flex flex-col gap-3 overflow-hidden rounded-3xl border px-5 py-4 sm:flex-row sm:items-end sm:justify-between",
        className
      )}
      style={{
        borderColor: "var(--panel-border)",
        background:
          "radial-gradient(60% 120% at 100% 0%, rgba(94, 234, 212, 0.24), transparent 60%), radial-gradient(50% 110% at 0% 100%, rgba(15, 118, 110, 0.10), transparent 60%), rgba(255, 255, 255, 0.9)",
      }}
    >
      {/* A faint dot grid on the right, so the header carries a little texture without any data in it. */}
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 w-1/3 opacity-60"
        style={{
          backgroundImage: "radial-gradient(rgba(15, 118, 110, 0.22) 1px, transparent 1.2px)",
          backgroundSize: "18px 18px",
          maskImage: "linear-gradient(to left, black, transparent)",
          WebkitMaskImage: "linear-gradient(to left, black, transparent)",
        }}
      />
      <div className="relative min-w-0">
        {eyebrow && (
          <p className="mb-1 inline-flex items-center gap-2 rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#006D77]" style={{ background: "rgba(94, 234, 212, 0.24)" }}>
            <span aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ background: "var(--brand)" }} />
            {eyebrow}
          </p>
        )}
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--foreground)] sm:text-[1.7rem]">{title}</h1>
        {description && <div className="mt-1 max-w-3xl text-sm text-[#3F4758]">{description}</div>}
        {scope && <ScopeLine scope={scope} />}
      </div>
      {actions && <div className="relative flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** States which global filters this screen is applying, and which it cannot. */
function ScopeLine({ scope }: { scope: ScopeSupport }) {
  const { farm, dateFrom, dateTo } = useWorkspace();
  const applied: string[] = [];
  const notes: string[] = [];

  if (farm) {
    if (scope.farm === true) applied.push(`Farm: ${farm}`);
    else notes.push(scope.farm ?? "The farm filter does not apply here.");
  }
  if (dateFrom || dateTo) {
    const range = `${dateFrom ? fmtDate(dateFrom) : "start"} – ${dateTo ? fmtDate(dateTo) : "today"}`;
    if (scope.dates === true) applied.push(`Dates: ${range}`);
    else notes.push(scope.dates ?? "The date range does not apply here.");
  }
  if (!applied.length && !notes.length) return null;

  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#3F4758]">
      {applied.length > 0 && (
        <span className="inline-flex items-center gap-1.5">
          <Filter className="h-3.5 w-3.5" aria-hidden />
          {applied.join(" · ")}
        </span>
      )}
      {notes.map((n) => (
        <span key={n} className="inline-flex items-center gap-1.5">
          <Info className="h-3.5 w-3.5" aria-hidden />
          {n}
        </span>
      ))}
    </div>
  );
}
