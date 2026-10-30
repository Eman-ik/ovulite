import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { roleProps } from "@/lib/chartPalette";
import { readPregnancy } from "@/lib/pregnancy";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const TICK = { fill: "#3F4758", fontSize: 11 };
const GRID = "rgba(46, 54, 69, 0.08)";

// Each series takes the chart role that already means it on the dashboard.
const SERIES = [
  { key: "pregnant", label: "Pregnant", role: "positive" },
  { key: "notPregnant", label: "Not pregnant", role: "negative" },
  { key: "review", label: "Needs review", role: "caution" },
  { key: "noResult", label: "No result yet", role: "pending" },
] as const;

type Row = { month: string; label: string; pregnant: number; notPregnant: number; review: number; noResult: number; total: number };

/**
 * Transfers per month, stacked by first-check outcome. Counts, not rates, so
 * a month with few transfers reads as small rather than as a bad month.
 * Losses are counted with "needs review" here; the record's own page shows them.
 */
export function OutcomeByMonthChart({
  transfers,
  height = 240,
}: {
  transfers: Array<{ et_date: string; pc1_result: string | null }>;
  height?: number;
}) {
  const data = useMemo<Row[]>(() => {
    const byMonth = new Map<string, Row>();
    for (const t of transfers) {
      const month = t.et_date?.slice(0, 7);
      if (!month) continue;
      let row = byMonth.get(month);
      if (!row) {
        const [y, m] = month.split("-");
        row = { month, label: `${MONTHS[Number(m) - 1]} ${y.slice(2)}`, pregnant: 0, notPregnant: 0, review: 0, noResult: 0, total: 0 };
        byMonth.set(month, row);
      }
      const s = readPregnancy(t.pc1_result).status;
      if (s === "pregnant") row.pregnant += 1;
      else if (s === "not_pregnant") row.notPregnant += 1;
      else if (s === "no_result") row.noResult += 1;
      else row.review += 1;
      row.total += 1;
    }
    return [...byMonth.values()].sort((a, b) => a.month.localeCompare(b.month));
  }, [transfers]);

  if (!data.length) return <p className="py-6 text-center text-sm text-[#3F4758]">No dated transfers to chart.</p>;

  return (
    <figure>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={{ stroke: GRID }} interval="preserveStartEnd" minTickGap={12} />
          <YAxis tick={TICK} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip
            cursor={{ fill: "rgba(46, 54, 69, 0.05)" }}
            formatter={(v, name) => [Number(v).toLocaleString("en-GB"), name]}
            labelFormatter={(_l, payload) => {
              const r = payload?.[0]?.payload as Row | undefined;
              return r ? `${r.label} · ${r.total} transfers` : "";
            }}
          />
          <Legend verticalAlign="bottom" iconSize={10} formatter={(v) => <span style={{ color: "#2E3645", fontSize: 12 }}>{v}</span>} />
          {SERIES.map((s, i) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.label}
              stackId="outcome"
              maxBarSize={24}
              {...roleProps(s.role)}
              radius={i === SERIES.length - 1 ? [4, 4, 0, 0] : 0}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
      <figcaption className="sr-only">
        Transfers per month by first pregnancy check result.{" "}
        {data.map((r) => `${r.label}: ${r.total} transfers, ${r.pregnant} pregnant, ${r.notPregnant} not pregnant, ${r.noResult} no result yet, ${r.review} needs review.`).join(" ")}
      </figcaption>
    </figure>
  );
}
