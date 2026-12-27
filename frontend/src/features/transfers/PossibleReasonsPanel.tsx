import { Link } from "react-router-dom";
import { Panel } from "@/components/common/Panel";
import { ErrorState } from "@/components/common/states";
import api from "@/lib/api";
import { RangeBar, RangeKey } from "@/components/common/ReasonRange";
import { groupLine, itemBadge, programmeNote, TECHNICIAN, verdictWords, type TransferReasons } from "@/lib/possibleReasons";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * "Possible reasons" on the page of a transfer that did not end in a pregnancy (DEC-205): what stands out in its
 * records against the programme, worked out by the server. Shown to veterinarians and administrators only; nothing for
 * a pregnancy, a transfer awaiting its result or one lost to follow-up. Never a cause.
 */
export function PossibleReasonsPanel({ transferId }: { transferId: number }) {
  const q = useApiQuery<TransferReasons>(`possible-reasons:${transferId}`,
    (signal) => api.get<TransferReasons>(`/possible-reasons/${transferId}`, { signal }).then((r) => r.data));
  if (q.error) {
    return (
      <Panel title="Possible reasons">
        <ErrorState message={q.error} onRetry={q.reload} />
      </Panel>
    );
  }
  const d = q.data;
  if (!d || d.kind === null || !d.base) return null;
  const kind = d.kind;
  const n = d.items.length;
  const lead = n === 0
    ? `Nothing in this transfer's records stands out${d.quiet ? `, as with ${d.quiet.count} of the ${d.quiet.of} transfers ${kind === "open" ? "not pregnant at the first check" : "lost after a pregnant first check"}` : ""}.`
    : `${n === 1 ? "One thing" : `${n} things`} in this transfer's records ${n === 1 ? "stands" : "stand"} out. None is known to be the cause.`;
  return (
    <Panel
      title="Possible reasons"
      info={"What this transfer's records have that the programme's other transfers mostly do not: a rule it breaks, or a group whose rate is clearly worse (its whole 95% range on the wrong side of the programme's rate, with 20 results or more). Each transfer is compared with every transfer recorded. It is never the cause, and nothing here is an estimate."}
    >
      <div data-possible-reasons={kind}>
        <p className="text-sm text-[#2E3645]">
          {kind === "lost" && d.lost_as && <span className="mr-1 font-medium">Pregnant at the first check; {d.lost_as.toLowerCase()}.</span>}
          {lead}
        </p>
        {n > 0 && (
          <ul className="mt-3 divide-y divide-[#EAF1F1]">
            {d.items.map((item, i) => {
              const badge = itemBadge(kind, item);
              return (
                <li key={`${item.key}-${i}`} className="grid gap-2 py-2.5 sm:grid-cols-[9rem_1fr]">
                  <div><span className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.className}`}>{badge.text}</span></div>
                  <div className="text-sm text-[#2E3645]">
                    {item.type === "rule" ? item.value : (
                      <>
                        <span className="font-medium">{item.label}: {item.value}</span>
                        {item.group && (
                          <>
                            <p className="text-[13px] text-[#3F4758]">{groupLine(kind, item.group, d.base, item.key === TECHNICIAN)}</p>
                            <RangeBar group={item.group} base={d.base} />
                          </>
                        )}
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {d.items.some((i) => i.type !== "rule") && <RangeKey />}
        {d.missing.length > 0 && (
          <p className="mt-3 rounded-xl bg-[#EAF1F1] px-3 py-2 text-sm text-[#2E3645]">
            <span className="font-semibold">Not recorded:</span> {d.missing.join(", ")}. What is not recorded cannot be checked.
          </p>
        )}
        <details className="mt-3">
          <summary className="cursor-pointer text-sm font-semibold text-[#2E3645]">Everything recorded on this transfer, against the programme</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <caption className="sr-only">Everything recorded on this transfer, against the programme</caption>
              <thead>
                <tr className="border-b border-[#C9D9E6] text-[#3F4758]">
                  <th className="px-2 py-1.5 font-semibold">Recorded</th>
                  <th className="px-2 py-1.5 font-semibold">This transfer</th>
                  <th className="px-2 py-1.5 font-semibold">{kind === "open" ? "Pregnant at the first check" : "Lost after a pregnant first check"}</th>
                  <th className="px-2 py-1.5 font-semibold">Against the programme</th>
                </tr>
              </thead>
              <tbody>
                {d.facts.map((f) => (
                  <tr key={f.key} className="border-b border-[#EAF1F1]">
                    <td className="px-2 py-1.5">{f.label}</td>
                    <td className="px-2 py-1.5">{f.value ?? <span className="italic text-[#3F4758]">not recorded</span>}</td>
                    <td className="px-2 py-1.5">{f.group ? <>{f.group.rate?.toFixed(1)}% <span className="text-[#3F4758]">({f.group.k} of {f.group.n})</span></> : ""}</td>
                    <td className={`px-2 py-1.5 ${f.group?.verdict === "worse" ? "font-semibold text-[#9d3730]" : ""}`}>{f.value ? verdictWords(kind, f.group, f.key === TECHNICIAN) : ""}</td>
                  </tr>
                ))}
                {d.grade !== null && (
                  <tr className="border-b border-[#EAF1F1]">
                    <td className="px-2 py-1.5">Embryo grade</td>
                    <td className="px-2 py-1.5">{d.grade}</td>
                    <td className="px-2 py-1.5 text-[#3F4758]" colSpan={2}>Not compared: the imported embryos all carry grade 1, the grade the old form chose.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </details>
        <p className="mt-3 border-t border-[#C9D9E6] pt-2 text-xs text-[#3F4758]">
          {programmeNote(kind, d.base)}{" "}
          <Link className="underline" to={`/pregnancy/not-pregnant${kind === "lost" ? "?kind=lost" : ""}`}>Every transfer {kind === "open" ? "not pregnant" : "lost"}</Link>
        </p>
      </div>
    </Panel>
  );
}
