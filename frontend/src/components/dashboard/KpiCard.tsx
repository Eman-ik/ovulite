import type { ReactNode } from "react";
import { humanizeDates } from "@/lib/format";
import { floatDelay } from "@/lib/motion";
import { ACCENT_STYLE, DELTA_TONE_COLOR, deltaTone, type Accent, type Polarity } from "./kpiConfig";

export type KpiSparklinePoint = { bucket: string; value: number | null };
/** clear: false when the change is within chance (SRS FR7.8); the badge then keeps its arrow but no verdict colour. */
export type KpiDelta = { pct: number; direction: "up" | "down" | "flat"; suffix?: string; clear?: boolean };

interface KpiCardProps {
  title: string;
  value: ReactNode;
  subtitle?: string;
  comparisonLabel?: string;
  icon?: ReactNode;
  delta?: KpiDelta;
  sparkline?: KpiSparklinePoint[] | null;
  /** The card's accent: the icon tile only. */
  accent?: Accent;
  /** Whether higher is good for this metric; decides the colour of the delta. */
  polarity?: Polarity;
}

/** The weekly, daily or monthly name of a sparkline's buckets: 2026-W27, 2026-07-04 or 2026-07. */
function grainOf(bucket: string): "weekly" | "daily" | "monthly" {
  return bucket.includes("W") ? "weekly" : bucket.length === 10 ? "daily" : "monthly";
}

/** "weekly trend, last 14 weeks". Shown only with a line to explain. */
function sparklineLabel(points: KpiSparklinePoint[]): string {
  const grain = grainOf(points[0]?.bucket ?? "");
  const unit = grain === "daily" ? "days" : grain === "weekly" ? "weeks" : "months";
  return `${grain} trend, last ${points.length} ${unit}`;
}

/** A period with no result is a dotted bridge across the gap, with a small marker that says so on hover. */
export function Sparkline({ points, color }: { points: KpiSparklinePoint[]; color: string }) {
  const values = points.map((p) => p.value).filter((v): v is number => v !== null);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const w = 100;
  const h = 26;
  const step = w / (points.length - 1);
  const y = (v: number) => h - ((v - min) / range) * h;
  const x = (i: number) => i * step;

  // Solid runs of consecutive results, and dotted bridges between the last result before a gap and the next one.
  const solid: string[] = [];
  const bridges: string[] = [];
  let run: string[] = [];
  let lastAt: number | null = null;
  points.forEach((p, i) => {
    if (p.value === null) {
      if (run.length > 1) solid.push(run.join(" "));
      run = [];
      return;
    }
    const point = `${x(i)},${y(p.value).toFixed(1)}`;
    if (lastAt !== null && run.length === 0) {
      const prev = points[lastAt];
      if (prev.value !== null) bridges.push(`${x(lastAt)},${y(prev.value).toFixed(1)} ${x(i)},${y(p.value).toFixed(1)}`);
    }
    run.push(point);
    lastAt = i;
  });
  if (run.length > 1) solid.push(run.join(" "));

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="mt-3 h-6 w-full overflow-visible" preserveAspectRatio="none" role="img" aria-label={sparklineLabel(points)}>
      {bridges.map((seg, i) => (
        <polyline key={`b${i}`} points={seg} fill="none" style={{ stroke: color }} strokeWidth={1.5} strokeDasharray="2 3" strokeLinecap="round" />
      ))}
      {solid.map((seg, i) => (
        <polyline key={`s${i}`} points={seg} fill="none" style={{ stroke: color }} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
      ))}
      {points.map((p, i) =>
        p.value === null ? (
          <line key={`g${i}`} x1={x(i)} x2={x(i)} y1={h - 3} y2={h} style={{ stroke: color }} strokeWidth={1.5}>
            <title>No result in {p.bucket}</title>
          </line>
        ) : null,
      )}
    </svg>
  );
}

export default function KpiCard({
  title,
  value,
  subtitle,
  icon,
  delta,
  sparkline,
  comparisonLabel,
  accent = "blue",
  polarity = "neutral",
}: KpiCardProps) {
  const style = ACCENT_STYLE[accent];
  // A line needs at least two results; without them there is no trend to draw and no legend to write.
  const visible = sparkline ? sparkline.filter((p) => p.value !== null).length >= 2 : false;
  const tone = delta ? deltaTone(delta.direction, polarity, delta.clear) : null;

  return (
    <div className="dash-card ov-hover-lift ov-float ov-zoom !p-5" style={{ animationDelay: floatDelay(title) }}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex h-11 w-11 items-center justify-center rounded-2xl" style={{ background: style.tint, color: style.ink }}>
          {icon}
        </div>
        {delta && tone && (
          <span
            title={delta.clear === false ? "Not a clear difference: within what chance alone would give" : undefined}
            className="inline-flex items-center gap-0.5 rounded-full border px-2 py-1 text-[11px] font-semibold"
            style={{ color: DELTA_TONE_COLOR[tone], borderColor: DELTA_TONE_COLOR[tone] }}
          >
            {delta.direction === "up" ? "↑" : delta.direction === "down" ? "↓" : "→"}
            {Math.abs(delta.pct).toFixed(1)}
            {delta.suffix ?? "%"}
          </span>
        )}
      </div>

      <p className="mt-5 text-xs font-medium uppercase tracking-wide dash-muted">{title}</p>
      <h2 className="mt-1.5 text-[32px] font-semibold leading-none tabular-nums dash-heading">{value}</h2>
      <p className="mt-2 text-xs dash-muted">{humanizeDates(comparisonLabel ?? subtitle ?? "")}</p>
      {visible && sparkline && (
        <>
          <Sparkline points={sparkline} color={style.ink} />
          <p className="mt-1 flex items-center gap-1.5 text-[11px] dash-muted">
            <span aria-hidden className="inline-block h-0.5 w-4 rounded" style={{ background: style.ink }} />
            {sparklineLabel(sparkline)}
          </p>
        </>
      )}
    </div>
  );
}
