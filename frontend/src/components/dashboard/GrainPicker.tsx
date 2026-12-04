/** Trend bucket size. "auto" follows the date range; the others drill down or roll up. */
export type Grain = "auto" | "day" | "week" | "month";
const OPTIONS: { value: Grain; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "day", label: "Day" },
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
];

export function GrainPicker({ grain, onChange }: { grain: Grain; onChange: (grain: Grain) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs dash-muted">
      <span className="font-medium">Drill level</span>
      {OPTIONS.map((g) => (
        <button
          key={g.value}
          type="button"
          onClick={() => onChange(g.value)}
          // The line under the picker was removed (CHANGES_WANTED #59, DEC-167); Day's limit is on its button.
          title={g.value === "day" ? "Day view covers a year or less" : undefined}
          aria-pressed={grain === g.value}
          className={`rounded-full px-3 py-1 font-semibold transition ${
            grain === g.value ? "bg-white shadow-sm dash-heading" : "bg-black/[0.045] dash-muted hover:bg-white/70"
          }`}
        >
          {g.label}
        </button>
      ))}
    </div>
  );
}
