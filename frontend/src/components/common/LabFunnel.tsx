import { fmtFraction } from "@/lib/format";

export const STAGE_KEYS = ["oocytes_used", "mature_oocytes", "cleaved_embryos", "blastocysts"] as const;
const LABELS: Record<string, string> = { oocytes_used: "Oocytes used", mature_oocytes: "Mature", cleaved_embryos: "Cleaved", blastocysts: "Blastocysts" };

/** One production stage over a set of IVF batches. The rate pools only the batches that recorded both counts. */
export type StageCount = { key: string; recorded_in: number; total: number; numerator: number; denominator: number; rate_batches: number };

export function LabFunnelRows({ rows, batches }: { rows: StageCount[]; batches: number }) {
  const max = Math.max(1, ...rows.map((r) => r.total));
  return (
    <div className="space-y-3">
      {rows.map((r) => (
        <div key={r.key} className="grid grid-cols-[7.5rem_1fr_auto] items-center gap-3 text-sm">
          <span className="text-[var(--foreground)]">{LABELS[r.key] ?? r.key}</span>
          <div className="h-3 overflow-hidden rounded-full bg-[#EEF3F6]" aria-hidden>
            {r.recorded_in > 0 && <div className="h-full rounded-full bg-[#5f8fc4]" style={{ width: `${(r.total / max) * 100}%` }} />}
          </div>
          <span className="whitespace-nowrap text-right text-xs text-[#3F4758]">
            {r.recorded_in ? (
              <>
                <span className="font-semibold text-[var(--foreground)]">{r.total.toLocaleString("en-GB")}</span> · in {r.recorded_in} of {batches.toLocaleString("en-GB")}
                {r.key !== "oocytes_used" && r.denominator > 0 && ` · ${fmtFraction(r.numerator / r.denominator)} of oocytes used (${r.rate_batches} batches)`}
              </>
            ) : (
              "Not recorded in any batch"
            )}
          </span>
        </div>
      ))}
      <p className="text-xs text-[#3F4758]">Batch totals, not individual embryos. Stages with nothing recorded are shown as such, not as zero.</p>
    </div>
  );
}
