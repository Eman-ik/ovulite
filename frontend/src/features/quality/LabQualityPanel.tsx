import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * SRS FR8.1 (Phase 6): the laboratory's own rates, from its records: OPU recovery, maturation, cleavage and blastocyst
 * rates, overall and by operator, culture medium and month (`GET /qc/lab`). A group is called higher or lower only when
 * its whole 95% interval lies above or below the laboratory's rate; under the minimum it is "too few cases"; a rate no
 * record allows says so, never 0. Every verdict is a word, not a colour (USE-6).
 */
interface Group { name: string; records: number; numerator: number; denominator: number; rate: number; verdict: string; interval?: [number, number] }
interface Measure {
  measure: string; label: string; of: string; records: number; records_counted: number; records_missing_a_number: number;
  rate: number | null; interval: [number, number] | null; note?: string;
  groups: Record<string, { title: string; groups: Group[] }>;
}
interface LabQuality { minimum: number; measures: Measure[]; note: string }

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

export function LabQualityPanel() {
  const lab = useApiQuery<LabQuality>("qc:lab", (signal) => api.get<LabQuality>("/qc/lab", { signal }).then((r) => r.data));
  if (lab.loading && !lab.data) return <p className="text-sm text-[#3F4758]">Loading the laboratory's rates…</p>;
  if (lab.error || !lab.data) return <p role="alert" className="text-sm text-[#9d3730]">{lab.error ?? "The laboratory's rates could not be read."}</p>;
  return (
    <section className="space-y-4" aria-label="Laboratory performance" data-qc="laboratory">
      <div>
        <h2 className="text-lg font-semibold text-[#2E3645]">Laboratory performance</h2>
        <p className="text-sm text-[#3F4758]">{lab.data.note} Minimum per group: {lab.data.minimum} records.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {lab.data.measures.map((m) => (
          <div key={m.measure} className="dash-card space-y-2 p-4 text-sm" data-measure={m.measure}>
            <p className="font-semibold text-[#2E3645]">{m.label}</p>
            <p className="text-xs text-[#3F4758]">{m.of}</p>
            {m.rate == null ? (
              <p className="text-[#3F4758]">— (no data). {m.note}</p>
            ) : (
              <>
                <p className="text-[#2E3645]">
                  <span className="text-xl font-semibold">{pct(m.rate)}</span>{" "}
                  (95% {m.interval ? `${pct(m.interval[0])}–${pct(m.interval[1])}` : ""}), {m.records_counted} of {m.records} records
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
    </section>
  );
}
