import { Link } from "react-router-dom";
import { etLabel } from "@/lib/etNumber";
import { cn } from "@/lib/utils";
import { checkKey, type CheckAlert } from "./checkAlerts";

const TONE: Record<CheckAlert["severity"], { bar: string; text: string; chip: string }> = {
  critical: { bar: "border-l-[#9d3730]", text: "text-[#9d3730]", chip: "bg-[#9d3730] text-white" },
  warning: { bar: "border-l-[#7a5a12]", text: "text-[#7a5a12]", chip: "bg-[#7a5a12] text-white" },
  info: { bar: "border-l-[#35748a]", text: "text-[#35748a]", chip: "bg-[#35748a] text-white" },
};
const NAMED = 4;

/** The pregnancy checks not cleared yet, by group, most pressing first (owner, 8 December; DEC-170). */
export function BellChecks({ groups, cleared, onLeave }: { groups: CheckAlert[]; cleared: Set<string>; onLeave: () => void }) {
  const shown = groups
    .map((g) => ({ g, fresh: g.transfer_ids.map((_, i) => i).filter((i) => !cleared.has(checkKey(g, i))) }))
    .filter((x) => x.fresh.length > 0);
  if (!shown.length) return null;
  return (
    <div className="border-b border-[var(--border)] p-2" data-bell-checks>
      <p className="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-[#3F4758]">Pregnancy checks</p>
      {shown.map(({ g, fresh }) => {
        const tone = TONE[g.severity];
        const named = fresh.slice(0, NAMED).map((i) => etLabel({ et_number: g.et_numbers[i], transfer_id: g.transfer_ids[i] }));
        return (
          <div key={g.key} className={cn("mb-1.5 rounded-lg border-l-4 bg-white/60 px-3 py-2", tone.bar)} data-check-group={g.key}>
            <div className="flex items-start justify-between gap-3">
              <p className={cn("text-sm font-semibold", tone.text)}>{g.title}</p>
              <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums", tone.chip)}>
                {fresh.length} new
              </span>
            </div>
            <p className="text-xs text-[#3F4758]">{g.detail}</p>
            <p className="mt-0.5 text-xs text-[var(--foreground)]">
              {named.join(", ")}{fresh.length > NAMED ? ` and ${fresh.length - NAMED} more` : ""}
              {g.count > fresh.length ? ` (${g.count} in all on the worklist)` : ""}
            </p>
            <Link to={g.link} onClick={onLeave} className="mt-1 inline-block rounded-md bg-[#2E3645] px-2.5 py-1 text-xs font-semibold text-[#EAF1F1]">
              Open the worklist
            </Link>
          </div>
        );
      })}
    </div>
  );
}
