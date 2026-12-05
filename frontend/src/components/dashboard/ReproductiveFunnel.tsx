import type { DashboardFunnelResponse } from "@/lib/types";
import RoleKey from "@/components/dashboard/RoleKey";
import { ROLE, textOn, type Role } from "@/lib/chartPalette";

/** Stage order is oocytes, mature, cleaved, blastocysts, transferable, transfers,
 *  pregnancies, ongoing, live births. Counts before transfer are volume; the
 *  transfer stage is the transfer role; outcome stages are positive. */
const STAGE_ROLE: Record<string, Role> = {
  Transfers: "transfer", Pregnancies: "positive", "Ongoing Pregnancies": "positive", "Live Births": "positive",
};
const roleOf = (name: string): Role => STAGE_ROLE[name] ?? "volume";

/** A bar narrower than this (percent of its cohort) takes its number outside, so the number never straddles the edge. */
const INSIDE_LABEL_MIN_PCT = 18;

export default function ReproductiveFunnel({
  data,
  stageNames,
}: {
  data: DashboardFunnelResponse | null;
  stageNames?: string[];
}) {
  if (!data) return <div className="text-sm dash-muted">Loading funnel…</div>;

  const allStages = data.stages;
  const stages = stageNames ? allStages.filter((s) => stageNames.includes(s.name)) : allStages;
  const omitted = stageNames ? data.omitted_stages.filter((s) => stageNames.includes(s.name)) : data.omitted_stages;
  // Each cohort is scaled against its own first stage: the lab's cohort against its oocytes, the transfer cohort (from the
  // first cohort break on) against its transfers. Scaling the pregnancies against the oocytes would make them look tiny.
  const breakAt = stages.findIndex((s, i) => i > 0 && s.cohort_break);
  const baseFor = (i: number) => (breakAt > 0 && i >= breakAt ? stages[breakAt].value : stages[0]?.value ?? 0);
  const widthFor = (i: number, value: number) => {
    const base = baseFor(i);
    if (base <= 0) return value > 0 ? 100 : 0;
    return Math.min(100, (value / base) * 100);
  };

  // The steepest drop between consecutive stages, where the stages are comparable. Live births
  // are left out: most calvings are never recorded, so few births there is mostly missing data.
  const drops = stages
    .map((s, i) => ({ s, prev: stages[i - 1] }))
    .filter(({ s, prev }) => prev && !s.cohort_break && s.name !== "Live Births" && s.conversion_pct_from_previous != null && prev.value > 0);
  const steepest = drops.reduce<(typeof drops)[number] | null>(
    (best, d) => (best == null || (d.s.conversion_pct_from_previous ?? 100) < (best.s.conversion_pct_from_previous ?? 100) ? d : best),
    null,
  );
  // The counts behind the share: over the IVF batches that record both, when the server compared those (paired_*).
  const carried = (d: (typeof drops)[number]) =>
    d.s.paired_value != null && d.s.paired_previous != null
      ? `${d.s.paired_value.toLocaleString()} of ${d.s.paired_previous.toLocaleString()}, in the batches that record both`
      : `${d.s.value.toLocaleString()} of ${d.prev.value.toLocaleString()}`;
  const funnelTakeaway = steepest
    ? `The steepest drop is from ${steepest.prev.name} to ${steepest.s.name}: ${steepest.s.conversion_pct_from_previous}% carry on (${carried(steepest)}).`
    : "Not enough comparable stages to name a steepest drop.";

  return (
    <div className="space-y-2.5">
      <p className="rounded-xl bg-white/65 px-3 py-2 text-[13px] leading-snug dash-heading" role="note">
        <span className="mr-1.5 font-semibold">What it shows:</span>
        {funnelTakeaway}
      </p>
      <RoleKey
        items={[
          { role: "volume", label: "Counts before transfer" },
          { role: "transfer", label: "Transfers" },
          { role: "positive", label: "Pregnancy outcomes" },
        ]}
      />
      {stages.map((stage, i) => {
        const role = ROLE[roleOf(stage.name)];
        const widthPct = widthFor(i, stage.value);
        const zero = stage.value === 0;
        // A narrow bar cannot hold its number: the number sits just past its end. Zero is a hairline tick, not a bar.
        const labelInside = !zero && widthPct >= INSIDE_LABEL_MIN_PCT;
        return (
          <div key={stage.name} className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
            <div className="flex items-center justify-between sm:block sm:w-40 sm:shrink-0">
              <span className="text-[13px] font-medium dash-muted">{stage.name}</span>
              <span className="text-xs dash-muted sm:hidden">
                {i === 0 ? null : stage.cohort_break ? (
                  <span className="italic">new cohort</span>
                ) : stage.conversion_pct_from_previous !== null ? (
                  `${stage.conversion_pct_from_previous}%`
                ) : stage.cohort_note ? (
                  <span className="italic">recorded only</span>
                ) : (
                  <span className="italic">no data</span>
                )}
              </span>
            </div>

            <div className="relative h-9 min-w-0 flex-1 rounded-xl bg-black/[0.045]">
              {zero ? (
                <div aria-hidden className="absolute inset-y-1 left-0 w-0.5 rounded-full" style={{ background: role.fill }} />
              ) : (
                <div
                  className="flex h-9 items-center rounded-xl px-3 text-[13px] font-semibold transition-all"
                  style={{
                    width: `${widthPct}%`,
                    background: role.fill,
                    color: labelInside ? textOn(role.fill) : undefined,
                    boxShadow: role.stroke ? `inset 0 0 0 1.25px ${role.stroke}` : undefined,
                  }}
                >
                  {labelInside ? stage.value.toLocaleString() : null}
                </div>
              )}
              {!labelInside && (
                <span
                  className="absolute top-1/2 -translate-y-1/2 whitespace-nowrap pl-2 text-[13px] font-semibold dash-heading"
                  style={{ left: zero ? 0 : `${widthPct}%` }}
                >
                  {stage.value.toLocaleString()}
                </span>
              )}
            </div>

            <div className="hidden shrink-0 text-right text-xs dash-muted sm:block sm:w-32">
              {i === 0 ? (
                <span>&nbsp;</span>
              ) : stage.cohort_break ? (
                <span className="italic" title={stage.cohort_note ?? undefined}>
                  new cohort
                </span>
              ) : stage.conversion_pct_from_previous !== null ? (
                <span>{stage.conversion_pct_from_previous}% of prior</span>
              ) : stage.cohort_note ? (
                <span className="italic" title={stage.cohort_note}>recorded only</span>
              ) : (
                <span className="italic">no data</span>
              )}
            </div>
          </div>
        );
      })}

      {stages.filter((s) => !s.cohort_break && s.cohort_note).map((s) => (
        <p key={`note-${s.name}`} className="text-xs dash-muted">
          <span className="font-medium">{s.name}:</span> {s.cohort_note}
        </p>
      ))}

      {omitted.map((stage) => (
        <div key={stage.name} className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
          <div className="text-[13px] font-medium dash-muted sm:w-40 sm:shrink-0">{stage.name}</div>
          <div className="flex-1 rounded-xl border border-dashed border-[var(--border)] px-3 py-2 text-xs italic dash-muted">
            {stage.reason}
          </div>
        </div>
      ))}
    </div>
  );
}
