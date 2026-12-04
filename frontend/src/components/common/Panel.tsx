import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { InfoTip } from "./InfoTip";

/** A titled card section. The glass `.dash-card` surface keeps text readable over the backdrop. */
export function Panel({
  title,
  description,
  info,
  actions,
  children,
  className,
  bodyClassName,
}: {
  title?: ReactNode;
  description?: ReactNode;
  /** What the section is, in an (i) beside the title instead of a line under it (DEC-168). */
  info?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={cn("dash-card !p-0", className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5">
          <div className="min-w-0">
            {title && (
              <div className="flex items-center gap-1">
                <h2 className="text-[15px] font-semibold text-[var(--foreground)]">{title}</h2>
                {info && <InfoTip label={`About ${typeof title === "string" ? title : "this section"}`}>{info}</InfoTip>}
              </div>
            )}
            {description && <div className="mt-0.5 text-xs text-[#3F4758]">{description}</div>}
          </div>
          {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cn("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

/** Label / value pairs for a record's detail view. A missing value says so. */
export function DetailList({
  items,
  columns = 2,
}: {
  items: Array<{ label: string; value: ReactNode; hint?: string }>;
  columns?: 1 | 2 | 3;
}) {
  return (
    <dl
      className={cn(
        "grid gap-x-6 gap-y-3",
        columns === 1 && "grid-cols-1",
        columns === 2 && "grid-cols-1 sm:grid-cols-2",
        columns === 3 && "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"
      )}
    >
      {items.map((it) => (
        <div key={it.label} className="min-w-0">
          <dt className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#3F4758]" title={it.hint}>
            {it.label}
          </dt>
          <dd className="mt-0.5 break-words text-sm text-[var(--foreground)]">
            {it.value === null || it.value === undefined || it.value === "" ? (
              <span className="text-[#3F4758]" title="Not recorded">
                Not recorded
              </span>
            ) : (
              it.value
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
