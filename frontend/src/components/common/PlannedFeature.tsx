import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, CircleDashed, type LucideIcon } from "lucide-react";
import { PageHeader } from "./PageHeader";
import { AvailabilityBadge } from "./StatusBadge";

/**
 * The whole of a screen that has no backend yet. It says what the module will
 * do, what already exists that it would build on, and what is missing. It
 * never shows sample records, so nothing on it can be mistaken for real.
 */
export function PlannedFeature({
  title,
  icon: Icon,
  purpose,
  exists,
  missing,
  related,
}: {
  title: string;
  icon: LucideIcon;
  purpose: ReactNode;
  exists: ReactNode[];
  missing: ReactNode[];
  related?: Array<{ to: string; label: string }>;
}) {
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={title} eyebrow="Planned module" description={purpose} actions={<AvailabilityBadge availability="planned" />} />
      <div className="dash-card">
        <div className="flex items-start gap-4">
          <span className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#EEF3F6] text-[#3F4758] sm:flex">
            <Icon className="h-5 w-5" strokeWidth={1.75} aria-hidden />
          </span>
          <div className="min-w-0 flex-1 space-y-5">
            <p className="text-sm text-[var(--foreground)]">
              This screen is not connected to any data. Nothing here is simulated: there are no sample records and no
              buttons that pretend to save.
            </p>
            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.1em] text-[#3F4758]">Already available</h2>
                <ul className="space-y-2">
                  {exists.map((e, i) => (
                    <li key={i} className="flex gap-2 text-sm text-[var(--foreground)]">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#35748a]" aria-hidden />
                      <span>{e}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.1em] text-[#3F4758]">Needed before it can work</h2>
                <ul className="space-y-2">
                  {missing.map((m, i) => (
                    <li key={i} className="flex gap-2 text-sm text-[var(--foreground)]">
                      <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-[#3F4758]" aria-hidden />
                      <span>{m}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            {related && related.length > 0 && (
              <div className="flex flex-wrap gap-2 border-t border-[var(--border)] pt-4">
                {related.map((r) => (
                  <Link
                    key={r.to}
                    to={r.to}
                    className="rounded-xl border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-black/[0.03]"
                  >
                    {r.label}
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
