import api from "@/lib/api";
import { ROLE } from "@/lib/chartPalette";
import { monthWords } from "@/lib/qcWords";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * SRS FR8.1 (Phase 6): the laboratory's own rates, from its records: OPU recovery, maturation, cleavage and blastocyst
 * rates, overall and by operator, culture medium and month (`GET /qc/lab`), each in a plain sentence with its months
 * (owner, 25 November, DEC-149). A group is called higher or lower only when its whole 95% interval lies above or below the
 * laboratory's rate; under the minimum it is "too few cases"; a rate no record allows says so, never 0. Every verdict is a
 * word, not a colour (USE-6).
 */
interface Group { name: string; records: number; numerator: number; denominator: number; rate: number; verdict: string; interval?: [number, number] }
interface Measure {
  measure: string; label: string; of: string; records: number; records_counted: number; records_missing_a_number: number;
  rate: number | null; interval: [number, number] | null; note?: string;
  groups: Record<string, { title: string; groups: Group[] }>;
}
interface LabQuality { minimum: number; measures: Measure[]; note: string }

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const SENTENCE: Record<string, (n: string) => string> = {
  opu_recovery: (n) => `Of 100 follicles aspirated, ${n} gave an oocyte.`,
  maturation: (n) => `Of 100 oocytes put to maturation, ${n} matured.`,
  cleavage: (n) => `Of 100 oocytes put to fertilization, ${n} divided.`,
  blastocyst: (n) => `Of 100 oocytes put to fertilization, ${n} became blastocysts.`,
};
const VERDICT: Record<string, string> = { "no clear difference": "as usual", higher: "higher than usual", lower: "lower than usual" };

const bar = (verdict: string) => {
  const r = ROLE[verdict === "higher" ? "positive" : verdict === "lower" ? "negative" : verdict === "no clear difference" ? "volume" : "pending"];
  return { background: r.fill, border: `1px ${r.dash ? "dashed" : "solid"} ${r.stroke ?? r.fill}` };
};

/** Each month's rate as a bar, in order, coloured by its verdict; the words are in its title and under the chart. */
function Months({ groups }: { groups: Group[] }) {
  const months = groups.filter((g) => /^\d{4}-\d{2}$/.test(g.name)).sort((a, b) => a.name.localeCompare(b.name)).slice(-12);
  if (months.length < 2) return null;
  const top = Math.max(...months.map((m) => m.rate));
  return (
    <div>
      <div className="flex h-20 items-end gap-1" role="img" aria-label={months.map((m) => `${monthWords(m.name)} ${pct(m.rate)}, ${VERDICT[m.verdict] ?? m.verdict}`).join("; ")}>
        {months.map((m) => (
          <div key={m.name} className="flex-1 rounded-t" title={`${monthWords(m.name)}: ${pct(m.rate)}, ${VERDICT[m.verdict] ?? m.verdict} (${m.records} records)`}
            style={{ height: `${Math.max(6, (m.rate / top) * 100)}%`, ...bar(m.verdict) }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[11px] text-[#3F4758]"><span>{monthWords(months[0].name)}</span><span>{monthWords(months[months.length - 1].name)}</span></div>
    </div>
  );
}

function latest(m: Measure): string | null {
  const judged = (m.groups.period?.groups ?? []).filter((g) => VERDICT[g.verdict]).sort((a, b) => b.name.localeCompare(a.name))[0];
  return judged ? `${monthWords(judged.name)}: ${pct(judged.rate)}, ${VERDICT[judged.verdict]}` : null;
}

export function LabQualityPanel() {
  const lab = useApiQuery<LabQuality>("qc:lab", (signal) => api.get<LabQuality>("/qc/lab", { signal }).then((r) => r.data));
  if (lab.loading && !lab.data) return <p className="text-sm text-[#3F4758]">Loading the laboratory's rates…</p>;
  if (lab.error || !lab.data) return <p role="alert" className="text-sm text-[#9d3730]">{lab.error ?? "The laboratory's rates could not be read."}</p>;
  return (
    <section className="space-y-3" aria-label="Laboratory performance" data-qc="laboratory">
      <div>
        <h2 className="text-lg font-semibold text-[#2E3645]">The laboratory in four numbers</h2>
        <p className="text-sm text-[#3F4758]">Each beside its own months. A month is called higher or lower only when the difference is clear; a month with few records is not judged.</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {lab.data.measures.map((m) => (
          <div key={m.measure} className="dash-card space-y-2 p-4 text-sm" data-measure={m.measure}>
            <p className="font-semibold text-[#2E3645]">{m.label}</p>
            {m.rate == null ? (
              <p className="text-[#3F4758]">— (no data). {m.note}</p>
            ) : (
              <>
                <p className="text-3xl font-semibold text-[#2E3645]">{pct(m.rate)}</p>
                <p className="text-[#3F4758]">{SENTENCE[m.measure]?.((m.rate * 100).toFixed(0)) ?? m.of}</p>
                {latest(m) && <p className="font-medium text-[#2E3645]" data-latest>{latest(m)}</p>}
                <Months groups={m.groups.period?.groups ?? []} />
                <p className="text-xs text-[#3F4758]">
                  {m.records_counted} of {m.records} records{m.interval ? `; 95% ${pct(m.interval[0])} to ${pct(m.interval[1])}` : ""}
                  {m.records_missing_a_number ? `; ${m.records_missing_a_number} lack a number and are left out` : ""}
                </p>
                {Object.entries(m.groups).map(([key, grouping]) => (
                  <details key={key} className="text-xs">
                    <summary className="cursor-pointer text-[#3F4758]">By {grouping.title.toLowerCase()}</summary>
                    <table className="mt-1 w-full">
                      <tbody>
                        {grouping.groups.map((g) => (
                          <tr key={g.name} className="border-t border-[var(--border)]">
                            <td className="py-1 pr-2 text-[#2E3645]">{g.name}</td>
                            <td className="py-1 pr-2 text-right text-[#3F4758]">{g.records} records</td>
                            <td className="py-1 pr-2 text-right text-[#2E3645]">{pct(g.rate)}</td>
                            <td className="py-1 text-right font-medium text-[#2E3645]" data-verdict={g.verdict}>{g.verdict}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </details>
                ))}
              </>
            )}
          </div>
        ))}
      </div>
      <p className="text-xs text-[#3F4758]">
        Bars: <i className="inline-block h-2.5 w-2.5 align-middle" style={bar("no clear difference")} /> as usual{" "}
        <i className="ml-2 inline-block h-2.5 w-2.5 align-middle" style={bar("higher")} /> higher <i className="ml-2 inline-block h-2.5 w-2.5 align-middle" style={bar("lower")} /> lower{" "}
        <i className="ml-2 inline-block h-2.5 w-2.5 align-middle" style={bar("too few cases")} /> too few to judge. {lab.data.note} Minimum per group: {lab.data.minimum} records.
      </p>
    </section>
  );
}
