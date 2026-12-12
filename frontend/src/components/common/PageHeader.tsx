import type { ReactNode } from "react";
import { Filter, Info } from "lucide-react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import { InfoTip } from "./InfoTip";

/**
 * How a screen treats the topbar's farm and date selection. `true` applies it;
 * a string explains why it does not (shown to the user, so write it for them); `false` means the page says so itself,
 * in an (i) beside what it uses instead (the worklist's server date, DEC-168).
 */
export interface ScopeSupport {
  farm?: true | string;
  dates?: true | string | false;
}

export function PageHeader({
  title,
  description,
  info,
  eyebrow,
  actions,
  scope,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  /** What the page is, in an (i) beside the title instead of a line under it (DEC-168). */
  info?: ReactNode;
  eyebrow?: ReactNode;
  actions?: ReactNode;
  scope?: ScopeSupport;
  className?: string;
}) {
  return (
    <header
      className={cn(
        "relative mb-5 flex flex-wrap items-end justify-between gap-3 overflow-hidden rounded-3xl border px-5 py-4",
        className
      )}
      style={{ borderColor: "transparent", background: "transparent" }}
    >
      {/* The title keeps at least 20rem (or the whole width): when the actions do not fit beside it, they go to a row of
          their own below it, never squeezing the title into a column (owner, 13 December). */}
      <div className="relative min-w-0 flex-[1_1_20rem]">
        {eyebrow && (
          <p className="mb-1 inline-flex items-center gap-2 rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#006D77]" style={{ background: "rgba(94, 234, 212, 0.24)" }}>
            <span aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ background: "var(--brand)" }} />
            {eyebrow}
          </p>
        )}
        <div className="flex items-center gap-1.5">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--foreground)] sm:text-[1.7rem]">{title}</h1>
          {info && <InfoTip label={`About ${typeof title === "string" ? title : "this page"}`}>{info}</InfoTip>}
        </div>
        {description && <div className="mt-1 max-w-3xl text-sm text-[#3F4758]">{description}</div>}
        {scope && <ScopeLine scope={scope} />}
      </div>
      {actions && <div className="relative flex max-w-full flex-wrap items-center gap-2">{actions}</div>}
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
    else if (scope.dates !== false) notes.push(scope.dates ?? "The date range does not apply here.");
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
