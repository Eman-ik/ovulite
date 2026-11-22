import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ROLE } from "@/lib/chartPalette";

/**
 * The programme's results for outsiders (SRS FR7.30–FR7.33, USE-14; DEC-107 step 4). Every figure comes from
 * /public/results or /viewer/results, computed on the server from the records; nothing here is invented or estimated.
 * Every rate shows its counts, and a group too small to show says so instead of showing a number.
 */

export interface FirstCheck {
  transfers: number;
  with_result: number;
  pregnant: number | null;
  awaiting: number;
  lost_to_follow_up: number;
  rate_pct: number | null;
  hidden: boolean;
}

export interface Group {
  group: string;
  first_check: FirstCheck;
}

export interface OutsiderResults {
  as_of: string;
  data_through: string | null;
  period: { from_month: string; to_month: string } | null;
  transfers_total: number;
  farms_served: number;
  first_check: FirstCheck;
  monthly: { month: string; first_check: FirstCheck; incomplete: boolean }[];
  fresh_or_frozen: Group[];
  min_group: number;
  definitions: Record<string, string>;
  // The viewer's page only (FR7.31).
  breeds?: string[];
  retained?: { pairs: number; still_pregnant: number | null; rate_pct: number | null; hidden: boolean;
    not_pregnant_under_review: number | null } | null;
  losses_recorded?: number;
  by_breed?: Group[];
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthLabel = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;
const pct = (v: number | null) => (v == null ? "—" : `${v.toFixed(1)}%`);
const fmt = (n: number) => n.toLocaleString("en-US");

const glass = "rounded-3xl border border-white/70 bg-white/70 p-5 shadow-[0_18px_40px_-24px_rgba(46,54,69,0.45)]";

function Tile({ label, value, detail, id }: { label: string; value: string; detail?: string; id?: string }) {
  return (
    <div className={glass} data-figure={id}>
      <p className="text-xs font-semibold uppercase tracking-wide text-[#3F4758]">{label}</p>
      <p className="mt-1 text-3xl font-semibold text-[#2E3645]">{value}</p>
      {detail && <p className="mt-1 text-sm text-[#3F4758]">{detail}</p>}
    </div>
  );
}

function rateDetail(fc: FirstCheck, minGroup: number): string {
  if (fc.hidden) return `${fmt(fc.with_result)} checked: fewer than ${minGroup}, so not shown`;
  const parts = [`${fmt(fc.pregnant ?? 0)} pregnant of ${fmt(fc.with_result)} checked`];
  if (fc.awaiting) parts.push(`${fmt(fc.awaiting)} awaiting a check`);
  if (fc.lost_to_follow_up) parts.push(`${fmt(fc.lost_to_follow_up)} could not be checked`);
  return parts.join(" · ");
}

function GroupTable({ title, groups, minGroup, label }: { title: string; groups: Group[]; minGroup: number; label: string }) {
  if (groups.length === 0) return null;
  return (
    <div className={glass} aria-label={title}>
      <h3 className="text-base font-semibold text-[#2E3645]">{title}</h3>
      <table className="mt-2 w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-[#3F4758]">
            <th className="py-1 pr-3 font-semibold">{label}</th>
            <th className="py-1 pr-3 font-semibold">First-check pregnancy rate</th>
            <th className="py-1 font-semibold">Counts</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.group} className="border-t border-black/5">
              <td className="py-1.5 pr-3 font-medium text-[#2E3645]">{g.group}</td>
              <td className="py-1.5 pr-3 font-semibold text-[#2E3645]">{g.first_check.hidden ? "Not shown" : pct(g.first_check.rate_pct)}</td>
              <td className="py-1.5 text-[#3F4758]">{rateDetail(g.first_check, minGroup)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ResultsPanel({ data, viewer = false }: { data: OutsiderResults; viewer?: boolean }) {
  const fc = data.first_check;
  const chart = data.monthly.map((m) => ({
    label: monthLabel(m.month) + (m.incomplete ? " *" : ""),
    transfers: m.first_check.transfers,
    rate: m.first_check.hidden ? null : m.first_check.rate_pct,
  }));
  const anyIncomplete = data.monthly.some((m) => m.incomplete);
  const retained = data.retained;

  return (
    <div className="space-y-5" aria-label="Programme results">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile id="transfers" label="Transfers performed" value={fmt(data.transfers_total)}
          detail={data.period ? `Shown by month from ${monthLabel(data.period.from_month)} to ${monthLabel(data.period.to_month)}` : undefined} />
        <Tile id="first-check" label="First-check pregnancy rate" value={fc.hidden ? "Not shown" : pct(fc.rate_pct)}
          detail={rateDetail(fc, data.min_group)} />
        {viewer && retained ? (
          <Tile id="retained" label="Retained rate: still pregnant at the second check" value={retained.hidden ? "Not shown" : pct(retained.rate_pct)}
            detail={retained.hidden ? `${fmt(retained.pairs)} cows checked twice: fewer than ${data.min_group}`
              : `${fmt(retained.still_pregnant ?? 0)} of ${fmt(retained.pairs)} cows pregnant at the first check`
                + (retained.not_pregnant_under_review ? `; ${fmt(retained.not_pregnant_under_review)} of those not pregnant are open questions with the vet team` : "")} />
        ) : (
          <Tile id="farms" label="Farms served" value={fmt(data.farms_served)} />
        )}
        {viewer ? (
          <Tile id="losses" label="Pregnancy losses recorded" value={fmt(data.losses_recorded ?? 0)}
            detail={`Farms served: ${fmt(data.farms_served)}`} />
        ) : (
          <Tile id="records-to" label="Records up to" value={data.data_through ?? "—"}
            detail="The date of the latest transfer recorded" />
        )}
      </div>

      {chart.length > 0 && (
        <div className={glass}>
          <h3 className="text-base font-semibold text-[#2E3645]">Month by month</h3>
          <p className="text-sm text-[#3F4758]">
            Bars: transfers performed. Line: the first-check pregnancy rate, where the month has at least {data.min_group} checked transfers.
          </p>
          <div className="mt-3 h-72" aria-label="Monthly trend">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#2E3645" strokeOpacity={0.08} vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#3F4758" }} />
                <YAxis yAxisId="left" tick={{ fontSize: 11, fill: "#3F4758" }} allowDecimals={false} />
                <YAxis yAxisId="right" orientation="right" domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: "#3F4758" }} />
                <Tooltip formatter={(value, name) => (name === "First-check pregnancy rate" ? (value == null ? "not shown" : `${value}%`) : value)} />
                {/* Dark legend text: the bars' pale fill as text was unreadable on white. */}
                <Legend wrapperStyle={{ fontSize: 12 }} formatter={(value) => <span style={{ color: "#2E3645" }}>{value}</span>} />
                <Bar yAxisId="left" dataKey="transfers" name="Transfers performed" fill={ROLE.transfer.fill}
                  stroke={ROLE.transfer.stroke} radius={[6, 6, 0, 0]} />
                <Line yAxisId="right" dataKey="rate" name="First-check pregnancy rate" stroke={ROLE.positive.ink}
                  strokeWidth={2} dot={{ r: 3 }} connectNulls={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          {anyIncomplete && <p className="mt-2 text-xs text-[#3F4758]">* {data.definitions.incomplete}</p>}
        </div>
      )}

      <div className={`grid gap-4 ${viewer ? "lg:grid-cols-2" : ""}`}>
        <GroupTable title="Fresh and frozen embryos" groups={data.fresh_or_frozen} minGroup={data.min_group} label="Embryo" />
        {viewer && <GroupTable title="By recipient breed" groups={data.by_breed ?? []} minGroup={data.min_group} label="Breed" />}
      </div>

      <div className={glass} aria-label="What these figures mean">
        <h3 className="text-base font-semibold text-[#2E3645]">What these figures mean</h3>
        <dl className="mt-2 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          {Object.entries(data.definitions)
            .filter(([key]) => viewer || !["retained_rate", "losses_recorded"].includes(key))
            .map(([key, text]) => (
              <div key={key}>
                <dt className="font-semibold text-[#2E3645]">{TERMS[key] ?? key}</dt>
                <dd className="text-[#3F4758]">{text}</dd>
              </div>
            ))}
        </dl>
        <p className="mt-3 text-xs text-[#3F4758]">
          Computed from the programme's own records{data.data_through ? `, which run to ${data.data_through}` : ""}; as of{" "}
          {new Date(data.as_of).toLocaleString()}. Totals only: no animal, farm, client or staff member is shown.
        </p>
      </div>
    </div>
  );
}

const TERMS: Record<string, string> = {
  transfers: "Transfers performed",
  first_check_rate: "First-check pregnancy rate",
  awaiting: "Awaiting a check",
  lost_to_follow_up: "Could not be checked",
  retained_rate: "Still pregnant at the second check",
  losses_recorded: "Pregnancy losses recorded",
  farms_served: "Farms served",
  hidden: "Not shown",
  incomplete: "Months marked *",
};
