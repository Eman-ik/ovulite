import { Info } from "lucide-react";
import { PREGNANCY_RATE_DEFINITION, tallyPregnancy, type PregnancyTally } from "@/lib/pregnancy";
import { cn } from "@/lib/utils";

/** Below this many resolved transfers a rate is withheld, as the API's donor summary does. */
export const MIN_RATE_N = 5;

/** "40.0% (4 of 10)"; "—" with "no data", or with "too few results", when it cannot be a rate (FR7.21). */
export function RateValue({ k, n, minN = MIN_RATE_N, className }: { k: number; n: number; minN?: number; className?: string }) {
  // SRS FR7.21: nothing to count is "—" with "no data"; a few results are named as too few, never a rate.
  if (n === 0) {
    return <span className={cn("text-[#3F4758]", className)} title="No transfer here has a result yet." data-no-data>— <span className="text-xs">(no data)</span></span>;
  }
  if (n < minN) {
    return (
      <span className={cn("text-[#3F4758]", className)} title={`A rate needs at least ${minN} resolved results; there ${n === 1 ? "is" : "are"} ${n}.`}>
        — <span className="text-xs">(too few results: {n} resolved)</span>
      </span>
    );
  }
  return (
    <span className={className}>
      {((k / n) * 100).toFixed(1)}%{" "}
      <span className="text-xs font-normal text-[#3F4758]">
        ({k.toLocaleString("en-GB")} of {n.toLocaleString("en-GB")})
      </span>
    </span>
  );
}

const SEGMENTS: Array<{ key: keyof PregnancyTally; label: string; className: string }> = [
  { key: "pregnant", label: "Pregnant", className: "bg-[#7e89ca]" },
  { key: "notPregnant", label: "Not pregnant", className: "bg-[#ffd9ff] border border-[#9a5c9c]" },
  { key: "noResult", label: "No result yet", className: "bg-[#fdfcf8] border border-dashed border-[#7d86a8]" },
  { key: "review", label: "Needs review", className: "bg-[#e8d3a0]" },
  { key: "lost", label: "Pregnancy lost", className: "bg-[#9d3730]" },
];

/**
 * Outcome counts for a set of transfers at their first pregnancy check, with
 * the rate and its denominator. "No result yet" and "Needs review" are shown
 * but are not counted as negatives.
 */
export function PregnancySummary({
  results,
  label = "First pregnancy check (PC1)",
}: {
  results: Array<string | null | undefined>;
  label?: string;
}) {
  const t = tallyPregnancy(results);
  const total = results.length;
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#3F4758]">{label}</p>
        <p className="text-sm text-[var(--foreground)]">
          Pregnancy rate <RateValue k={t.pregnant} n={t.resolved} className="font-semibold" />
          <span title={PREGNANCY_RATE_DEFINITION} className="ml-1 inline-block align-middle text-[#3F4758]">
            <Info className="h-3.5 w-3.5" aria-hidden />
            <span className="sr-only">{PREGNANCY_RATE_DEFINITION}</span>
          </span>
        </p>
      </div>
      {total > 0 && (
        <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-[#EEF3F6]" aria-hidden>
          {SEGMENTS.map((s) => {
            const v = t[s.key] as number;
            return v > 0 ? <div key={s.key} className={cn("h-full", s.className)} style={{ width: `${(v / total) * 100}%` }} /> : null;
          })}
        </div>
      )}
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#3F4758]">
        {SEGMENTS.map((s) => {
          const v = t[s.key] as number;
          if (!v && (s.key === "lost" || s.key === "review")) return null;
          return (
            <li key={s.key} className="inline-flex items-center gap-1.5">
              <span className={cn("inline-block h-2.5 w-2.5 rounded-sm", s.className)} aria-hidden />
              {s.label} <span className="font-semibold text-[var(--foreground)]">{v.toLocaleString("en-GB")}</span>
            </li>
          );
        })}
        <li>of {total.toLocaleString("en-GB")} transfers</li>
      </ul>
    </div>
  );
}
