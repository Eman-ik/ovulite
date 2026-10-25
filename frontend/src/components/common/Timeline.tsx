import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Tone } from "./StatusBadge";

export interface TimelineItem {
  id: string;
  date: string | null;
  title: ReactNode;
  detail?: ReactNode;
  tone?: Tone;
  href?: string;
  /** e.g. a badge, shown at the right of the title. */
  aside?: ReactNode;
}

// Dots use each role's ink or outline step, not its pale fill, to stay above 3:1 on white.
const DOT: Record<Tone, string> = {
  positive: "bg-[#4f5aa8]",
  negative: "bg-[#9a5c9c]",
  pending: "border border-dashed border-[#7d86a8] bg-white",
  warning: "bg-[#7a5a12]",
  danger: "bg-[#9d3730]",
  info: "bg-[#35748a]",
  neutral: "bg-[#94A9BE]",
};

/**
 * Chronological events, oldest first by default. Undated events are listed
 * last and say so, rather than being given a date.
 */
export function Timeline({ items, newestFirst = false }: { items: TimelineItem[]; newestFirst?: boolean }) {
  const dated = items.filter((i) => i.date).sort((a, b) => (a.date! < b.date! ? -1 : a.date! > b.date! ? 1 : 0));
  if (newestFirst) dated.reverse();
  const ordered = [...dated, ...items.filter((i) => !i.date)];

  return (
    <ol className="relative space-y-4 border-l border-[rgba(46,54,69,0.14)] pl-5">
      {ordered.map((item) => (
        <li key={item.id} className="relative">
          <span
            aria-hidden
            className={cn("absolute -left-[26px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-white", DOT[item.tone ?? "neutral"])}
          />
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#3F4758]">
            {item.date ? fmtDate(item.date) : "Date not recorded"}
          </p>
          <div className="mt-0.5 flex flex-wrap items-center gap-2">
            {item.href ? (
              <Link to={item.href} className="text-sm font-semibold text-[var(--foreground)] underline-offset-4 hover:underline">
                {item.title}
              </Link>
            ) : (
              <p className="text-sm font-semibold text-[var(--foreground)]">{item.title}</p>
            )}
            {item.aside}
          </div>
          {item.detail && <div className="mt-0.5 text-sm text-[#3F4758]">{item.detail}</div>}
        </li>
      ))}
    </ol>
  );
}
