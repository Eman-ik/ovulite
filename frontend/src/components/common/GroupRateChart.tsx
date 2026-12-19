import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ROLE, type Role } from "@/lib/chartPalette";

/** One group as GroupRateTable has worked it out: counts, 95% Wilson interval and verdict. */
export interface RateRow {
  key: string;
  label: string;
  href?: string | null;
  pregnant: number;
  resolved: number;
  noResult: number;
  ci: [number, number] | null;
  v: "positive" | "negative" | "volume" | null;
}

const WORD: Record<"positive" | "negative" | "volume", string> = {
  positive: "Clearly higher",
  negative: "Clearly lower",
  volume: "No clear difference",
};

/** Groups shown before "Show all": the largest by number of results. */
const FIRST = 12;

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(900);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(320, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

const pct = (x: number, dp = 0) => `${(x * 100).toFixed(dp)}%`;

/**
 * Each group's first-check pregnancy rate as a dot with its 95% interval, against the
 * programme rate (dashed). Coloured only by the verdict (DEC-107: colour is a verdict,
 * never a ranking), and the verdict is also written, so colour is never the only cue.
 * Rows keep the table's order: number of results, never rate.
 */
export function GroupRateChart({ rows, programme, groupHeader }: { rows: RateRow[]; programme: number | null; groupHeader: string }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [all, setAll] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const withResult = rows.filter((r) => r.resolved > 0).sort((a, b) => b.resolved - a.resolved);
  const shown = all ? withResult : withResult.slice(0, FIRST);
  if (!withResult.length) return null;

  const narrow = width < 640;
  const labelW = narrow ? 110 : Math.min(240, Math.round(width * 0.22));
  const valueW = narrow ? 120 : 250;
  const rowH = 30;
  const top = 26;
  const height = top + shown.length * rowH + 26;
  const x0 = labelW + 12;
  const x1 = width - valueW - 12;
  const x = (v: number) => x0 + v * (x1 - x0);
  const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1];
  const above = withResult.filter((r) => r.v === "positive").map((r) => r.label);
  const below = withResult.filter((r) => r.v === "negative").map((r) => r.label);
  const list = (names: string[]) => (names.length > 3 ? `${names.slice(0, 3).join(", ")} and ${names.length - 3} more` : names.join(", "));

  return (
    <div className="mb-3 rounded-xl border border-[#E3E9EF] bg-white px-3 pb-3 pt-2">
    <div ref={ref}>
      <p className="mb-2 text-sm text-[var(--foreground)]" data-chart-takeaway>
        {above.length || below.length ? (
          <>
            {above.length > 0 && (
              <>
                <strong>{list(above)}</strong> {above.length > 1 ? "sit" : "sits"} clearly above the programme rate
              </>
            )}
            {above.length > 0 && below.length > 0 && "; "}
            {below.length > 0 && (
              <>
                <strong>{list(below)}</strong> {below.length > 1 ? "sit" : "sits"} clearly below
              </>
            )}
            . Every other group's interval crosses the line: no clear difference.
          </>
        ) : (
          <>No group's interval sits wholly above or below the programme rate: no clear difference by this measure.</>
        )}
      </p>
      <svg width={width} height={height} role="img" aria-label={`Pregnancy rate (PC1) by ${groupHeader.toLowerCase()} with 95% intervals against the programme rate`} className="block overflow-visible">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={top - 6} y2={height - 24} stroke="#EDF1F5" />
            <text x={x(t)} y={height - 8} textAnchor="middle" fontSize={11.5} fill="#3F4758">
              {t * 100}%
            </text>
          </g>
        ))}
        {programme != null && (
          <g>
            <line x1={x(programme)} x2={x(programme)} y1={top - 12} y2={height - 24} stroke="#2E3645" strokeWidth={1.4} strokeDasharray="5 4" />
            <text x={x(programme)} y={top - 15} textAnchor="middle" fontSize={11.5} fontWeight={600} fill="#2E3645">
              Programme {pct(programme, 1)}
            </text>
          </g>
        )}
        {!narrow && (
          <text x={width} y={top - 15} textAnchor="end" fontSize={11.5} fontWeight={600} fill="#3F4758">
            Rate (95% interval) · results
          </text>
        )}
        {shown.map((r, i) => {
          const y = top + i * rowH + rowH / 2;
          const role: Role = r.v ?? "volume";
          const c = ROLE[role];
          const ink = role === "volume" ? "#5f8fc4" : c.stroke ?? c.ink;
          const few = r.resolved < 20;
          const p = r.pregnant / r.resolved;
          const label = r.label.length > (narrow ? 14 : 30) ? `${r.label.slice(0, narrow ? 13 : 29)}…` : r.label;
          return (
            <g key={r.key} onMouseEnter={() => setHover(r.key)} onMouseLeave={() => setHover(null)}>
              <rect x={0} y={y - rowH / 2} width={width} height={rowH} rx={6} fill={hover === r.key ? "#EEF3F8" : i % 2 ? "transparent" : "#F7F9FB"} />
              <title>
                {`${r.label}: ${pct(p, 1)} pregnant at the first check (${r.ci ? `${pct(r.ci[0], 1)} to ${pct(r.ci[1], 1)}` : "no interval"}), ${r.pregnant} of ${r.resolved} with a result${r.noResult ? `, ${r.noResult} awaiting` : ""}. ${r.v ? WORD[r.v] : ""}${few ? ". Fewer than 20 results: low evidence" : ""}`}
              </title>
              {r.href ? (
                <Link to={r.href}>
                  <text x={8} y={y + 4} fontSize={12.5} fill="#2E3645" textDecoration="underline">
                    {label}
                  </text>
                </Link>
              ) : (
                <text x={8} y={y + 4} fontSize={12.5} fill="#2E3645">
                  {label}
                </text>
              )}
              {r.ci && <line x1={x(r.ci[0])} x2={x(r.ci[1])} y1={y} y2={y} stroke={ink} strokeWidth={3} strokeLinecap="round" opacity={few ? 0.45 : 0.9} />}
              <circle cx={x(p)} cy={y} r={6} fill={few ? "#FFFFFF" : c.fill} stroke={ink} strokeWidth={2.2} />
              <text x={x1 + 16} y={y + 4} fontSize={12.5} fill="#2E3645">
                <tspan fontWeight={700}>{pct(p)}</tspan>
                {!narrow && r.ci && <tspan fill="#3F4758">{` (${pct(r.ci[0])}–${pct(r.ci[1])})`}</tspan>}
                <tspan fill="#3F4758">{` · ${r.resolved.toLocaleString("en-GB")}${few ? " · few" : ""}`}</tspan>
              </text>
            </g>
          );
        })}
      </svg>
      <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#3F4758]">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: ROLE.positive.fill, border: `2px solid ${ROLE.positive.ink}` }} /> Clearly higher
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: ROLE.negative.fill, border: `2px solid ${ROLE.negative.stroke}` }} /> Clearly lower
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: ROLE.volume.fill, border: "2px solid #5f8fc4" }} /> No clear difference
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-[#5f8fc4] bg-white" aria-hidden /> Fewer than 20 results
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block w-4 border-t-2 border-dashed border-[#2E3645]" /> Programme rate
        </span>
        {withResult.length > FIRST && (
          <button type="button" onClick={() => setAll((a) => !a)} className="ml-auto rounded-full border border-[#D5DDE6] bg-white px-3 py-1 text-xs font-medium text-[var(--foreground)] hover:bg-[#F1F4F8]">
            {all ? `Show the ${FIRST} largest` : `Show all ${withResult.length} groups`}
          </button>
        )}
      </div>
    </div>
    </div>
  );
}
