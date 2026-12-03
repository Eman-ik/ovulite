import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Info, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { floatDelay } from "@/lib/motion";
import { Skeleton } from "./states";

/**
 * One number with what it is out of. `value` null renders "—" with "no data", never 0 (SRS FR7.21).
 * `definition` is the formula and cohort, shown on hover and to screen readers.
 */
export function MetricCard({
  label,
  value,
  detail,
  definition,
  icon: Icon,
  to,
  loading,
  className,
}: {
  label: string;
  value: ReactNode | null | undefined;
  /** e.g. "136 of 476 with a result" — the denominator behind the number. */
  detail?: ReactNode;
  definition?: string;
  icon?: LucideIcon;
  /** Opens the records behind the number. */
  to?: string;
  loading?: boolean;
  className?: string;
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#3F4758]">{label}</p>
        <div className="flex items-center gap-1.5">
          {definition && (
            <span title={definition} className="text-[#3F4758]">
              <Info className="h-3.5 w-3.5" aria-hidden />
              <span className="sr-only">{definition}</span>
            </span>
          )}
          {Icon && (
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#EEF3F6] text-[#3F4758]">
              <Icon className="h-4 w-4" strokeWidth={1.75} aria-hidden />
            </span>
          )}
        </div>
      </div>
      {loading ? (
        <Skeleton className="mt-3 h-8 w-20" />
      ) : (
        <p className="mt-2 text-[1.65rem] font-semibold leading-tight tracking-tight text-[var(--foreground)]">
          {value === null || value === undefined ? (
            <span title="Nothing in the recorded data to count" data-no-data>
              —<span className="ml-2 text-sm font-medium text-[#3F4758]">no data</span>
            </span>
          ) : typeof value === "number" ? (
            value.toLocaleString("en-GB")
          ) : (
            value
          )}
        </p>
      )}
      {detail && !loading && <div className="mt-1 text-xs text-[#3F4758]">{detail}</div>}
      {to && (
        <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-[var(--foreground)]">
          View records <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
        </span>
      )}
    </>
  );

  // Every metric card floats gently and zooms a little on hover. The float uses `translate` and the zoom `scale`,
  // so the hover lift (transform) still composes with them.
  const cls = cn("dash-card block !p-4 ov-float ov-zoom", to && "ov-hover-lift", className);
  const style = { animationDelay: floatDelay(label) };
  return to ? (
    <Link to={to} className={cls} style={style}>
      {body}
    </Link>
  ) : (
    <div className={cls} style={style}>
      {body}
    </div>
  );
}
