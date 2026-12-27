import { useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import Working from "@/components/common/Working";
import api from "@/lib/api";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { inputCls } from "@/lib/forms";
import { itemBadge, programmeNote, type ReasonKind, type ReasonsList } from "@/lib/possibleReasons";
import { useApiQuery } from "@/lib/useApiQuery";

type Row = ReasonsList["transfers"][number];

/**
 * Every transfer that did not end in a pregnancy, with what stands out on each (DEC-205): the list behind the
 * "Possible reasons" panel of a transfer's page. Veterinarians and administrators; the technician's group is the
 * administrators' only (the server leaves it out for anyone else).
 */
export default function NotPregnantPage() {
  const [search, setSearch] = useSearchParams();
  const kind: ReasonKind = search.get("kind") === "lost" ? "lost" : "open";
  const standsOut = search.get("stands_out") ?? "";
  const farm = search.get("farm") ?? "";
  const params = new URLSearchParams({ kind, ...(standsOut ? { stands_out: standsOut } : {}), ...(farm ? { farm } : {}) });
  const q = useApiQuery<ReasonsList>(`possible-reasons:list:${params}`,
    (signal) => api.get<ReasonsList>(`/possible-reasons/?${params}`, { signal }).then((r) => r.data));
  const d = q.data;

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(search);
    if (value) next.set(key, value); else next.delete(key);
    if (key === "kind") next.delete("stands_out");
    setSearch(next, { replace: true });
  };

  const columns: Column<Row>[] = [
    { key: "et", header: "Transfer", value: (r) => r.et_label },
    { key: "date", header: "Day", value: (r) => r.et_date, cell: (r) => fmtDate(r.et_date) },
    { key: "farm", header: "Farm", value: (r) => r.farm },
    { key: "recipient", header: "Recipient", value: (r) => r.recipient },
    { key: "embryo", header: "Embryo", value: (r) => r.embryo },
    ...(kind === "lost" ? [{ key: "lost", header: "How it ended", value: (r: Row) => r.lost_as }] : []),
    {
      key: "stands_out", header: "What stands out",
      value: (r) => r.items.map((i) => (i.type === "rule" ? `Rule: ${i.value}` : `${i.label}: ${i.value}`)).join("; ") || "Nothing",
      cell: (r) => r.items.length === 0 ? <span className="text-[#3F4758]">Nothing</span> : (
        <span className="flex flex-wrap gap-1">
          {r.items.map((i, n) => {
            const badge = itemBadge(kind, i);
            return (
              <span key={n} title={i.type === "rule" ? i.value ?? undefined : undefined}
                className={`inline-block rounded-full border px-2 py-0.5 text-xs font-semibold ${badge.className}`}>
                {i.type === "rule" ? "Rule" : `${i.label}: ${i.value}`}
              </span>
            );
          })}
        </span>
      ),
    },
    { key: "missing", header: "Not recorded", value: (r) => r.missing.join(", ") || "None" },
  ];

  return (
    <div>
      <PageHeader
        title="Transfers that did not end in a pregnancy"
        info="Each transfer not pregnant at the first check, or pregnant then lost, with what stands out in its records: a rule it breaks, or a group whose rate is clearly worse than the programme's. The same as the Possible reasons panel on each transfer's page. It never says why a transfer failed."
        scope={{ farm: "The farm here is the list's own filter below.", dates: "Every transfer recorded is listed, whatever the date range." }}
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="text-sm text-[#2E3645]">
          <span className="mb-1 block font-medium">Show</span>
          <select className={inputCls} value={kind} onChange={(e) => set("kind", e.target.value)}>
            <option value="open">Not pregnant at the first check</option>
            <option value="lost">Pregnant at the first check, lost later</option>
          </select>
        </label>
        <label className="text-sm text-[#2E3645]">
          <span className="mb-1 block font-medium">What stands out</span>
          <select className={inputCls} value={standsOut} onChange={(e) => set("stands_out", e.target.value)}>
            <option value="">Everything</option>
            <option value="none">Nothing stands out</option>
            {d && d.rules > 0 && <option value="rule">A rule broken</option>}
            {d?.worse.map((g) => <option key={`${g.key}:${g.value}`} value={`${g.key}:${g.value}`}>{g.label}: {g.value}</option>)}
          </select>
        </label>
        <label className="text-sm text-[#2E3645]">
          <span className="mb-1 block font-medium">Farm</span>
          <select className={inputCls} value={farm} onChange={(e) => set("farm", e.target.value)}>
            <option value="">Every farm</option>
            {d?.farms.map((f) => <option key={f}>{f}</option>)}
          </select>
        </label>
      </div>

      {q.error && <ErrorState message={q.error} onRetry={q.reload} />}
      {q.loading && !d && <Working label="Comparing every transfer with the programme" />}
      {!q.error && !d && !q.loading && <LoadingSkeleton />}
      {d && (
        <>
          <p className="mb-3 text-sm text-[#2E3645]" data-reasons-summary>
            {d.total} transfers {kind === "open" ? "not pregnant at the first check" : "pregnant at the first check and lost later"}; in {d.quiet} of them nothing stands out.
          </p>
          <Panel
            title={kind === "open" ? "Groups with a clearly lower rate" : "Groups with clearly more losses"}
            info="A group is listed when its whole 95% range is on the wrong side of the programme's rate and it has 20 results or more. Choosing one lists its transfers below. A group here is worth a look, never a finding: groups overlap, and none of this says why."
            className="mb-4"
          >
            {d.worse.length === 0 ? <p className="text-sm text-[#3F4758]">No group is clearly worse.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <caption className="sr-only">Groups clearly worse than the programme</caption>
                  <thead>
                    <tr className="border-b border-[#C9D9E6] text-[#3F4758]">
                      <th className="px-2 py-1.5 font-semibold">Group</th>
                      <th className="px-2 py-1.5 font-semibold">Transfers here</th>
                      <th className="px-2 py-1.5 font-semibold">{kind === "open" ? "Pregnant at the first check" : "Lost after a pregnant first check"} (95% range)</th>
                      <th className="px-2 py-1.5 font-semibold">Programme</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.worse.map((g) => (
                      <tr key={`${g.key}:${g.value}`} className="border-b border-[#EAF1F1]">
                        <td className="px-2 py-1.5">
                          <button type="button" className="text-left underline" onClick={() => set("stands_out", `${g.key}:${g.value}`)}>
                            {g.label}: {g.value}
                          </button>
                          {g.review && <span className="ml-2 inline-block rounded-full border border-[#e2c98f] bg-[#fbf1dc] px-2 py-0.5 text-xs font-semibold text-[#7a5a12]">Worth reviewing</span>}
                        </td>
                        <td className="px-2 py-1.5">{g.transfers}</td>
                        <td className="px-2 py-1.5">{g.group.rate?.toFixed(1)}% <span className="text-[#3F4758]">({g.group.k} of {g.group.n}; {g.group.low?.toFixed(1)}% to {g.group.high?.toFixed(1)}%)</span></td>
                        <td className="px-2 py-1.5">{d.base.rate?.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="mt-3 text-xs text-[#3F4758]">{programmeNote(kind, d.base)}</p>
          </Panel>
          <DataTable
            caption="Transfers that did not end in a pregnancy"
            rows={d.transfers}
            columns={columns}
            rowKey={(r) => r.transfer_id}
            rowHref={(r) => paths.transfer(r.transfer_id)}
            initialSort={{ key: "date", dir: "asc" }}
            emptyTitle="No transfer here"
            exportName={kind === "open" ? "not-pregnant-transfers" : "lost-pregnancies"}
          />
        </>
      )}
    </div>
  );
}
