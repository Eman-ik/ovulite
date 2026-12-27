import type { ReasonBase, ReasonGroup } from "@/lib/possibleReasons";

/** A group's rate (dark mark) and its 95% range (bar) against the programme's rate (dashed line). Words carry it too. */
export function RangeBar({ group, base }: { group: ReasonGroup; base: ReasonBase | null }) {
  if (group.rate === null || group.low === null || group.high === null) return null;
  const top = Math.max(60, group.high + 5, (base?.rate ?? 0) + 5);
  const x = (v: number) => `${Math.min(100, (v / top) * 100).toFixed(2)}%`;
  return (
    <div className="relative mt-1.5 h-2.5 max-w-md rounded-full bg-[var(--ov-bg-subtle,#EAF1F1)]" aria-hidden="true">
      <div className="absolute top-0.5 h-1.5 rounded-full bg-[#94A9BE]" style={{ left: x(group.low), width: `calc(${x(group.high)} - ${x(group.low)})` }} />
      <div className="absolute -top-0.5 h-3.5 w-[3px] rounded-sm bg-[#2E3645]" style={{ left: x(group.rate) }} />
      {base?.rate != null && <div className="absolute -top-1 h-[18px] border-l-2 border-dashed border-[#9d3730]" style={{ left: x(base.rate) }} />}
    </div>
  );
}

/** The key to RangeBar (every chart has one). */
export function RangeKey() {
  return (
    <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#3F4758]">
      <span className="inline-flex items-center gap-1"><span className="inline-block h-3 w-[3px] rounded-sm bg-[#2E3645]" /> the group's rate</span>
      <span className="inline-flex items-center gap-1"><span className="inline-block h-1.5 w-4 rounded-full bg-[#94A9BE]" /> its 95% range</span>
      <span className="inline-flex items-center gap-1"><span className="inline-block h-3 border-l-2 border-dashed border-[#9d3730]" /> the programme's rate</span>
    </p>
  );
}
