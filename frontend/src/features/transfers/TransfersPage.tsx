import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { DataTable } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { fetchAllPages } from "@/lib/api";
import { paths } from "@/lib/entityPaths";
import { inDateRange } from "@/lib/format";
import { readPregnancy, type PregnancyStatus } from "@/lib/pregnancy";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllClients, useAllDonors, useAllSires, useAllTransfers } from "@/lib/resources";
import { useApiQuery } from "@/lib/useApiQuery";
import { linkMaps, transferColumns, transferIssues } from "./transferColumns";

// Unresolved data-quality issues; see transferIssues(). The filter narrows the list, it never hides a record.
const ISSUES = [
  { key: "", label: "All records" },
  { key: "any", label: "Any unresolved issue" },
  { key: "entry_rules", label: "Breaks an entry rule" },
  { key: "open_questions", label: "Open questions" },
  { key: "timing", label: "Implausible timing" },
] as const;

const OUTCOMES: Array<{ key: PregnancyStatus | "all"; label: string }> = [
  { key: "all", label: "All results" },
  { key: "pregnant", label: "Pregnant" },
  { key: "not_pregnant", label: "Not pregnant" },
  { key: "no_result", label: "No result yet" },
  { key: "review", label: "Needs review" },
  { key: "lost", label: "Pregnancy lost" },
];

const selectCls = "h-9 rounded-xl border border-[var(--border)] bg-white px-2.5 text-xs text-[var(--foreground)]";

/** Every embryo transfer, one row per attempt, never de-duplicated by recipient or date. */
export default function TransfersPage() {
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;
  const { farm, dateFrom, dateTo } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const outcome = (params.get("outcome") ?? "all") as PregnancyStatus | "all";
  const ff = params.get("ff") ?? "";
  const tech = params.get("tech") ?? "";
  const issues = params.get("issues") ?? "";
  // SRS FR2.7 (Phase 4a): a case found by any of its names, on the server: the ET number, the recipient's tag now
  // or earlier, the donor (a pooled session's too), the sire, an embryo identifier, the farm or the client.
  const find = params.get("find") ?? "";
  const [findDraft, setFindDraft] = useState(find);
  // SRS FR2.8: the client, combined with the topbar's farm and dates and the filters below.
  const client = params.get("client") ?? "";
  const protocol = params.get("protocol") ?? "";
  const q = useAllTransfers();
  const clients = useAllClients();
  const found = useApiQuery<number[]>(find ? `transfers:find:${find}` : null, (signal) =>
    fetchAllPages<{ transfer_id: number }>("/transfers/", { search: find }, 100, 50, signal).then((items) => items.map((t) => t.transfer_id)));
  const foundIds = useMemo(() => (find && found.data ? new Set(found.data) : null), [find, found.data]);
  useEffect(() => {
    const term = findDraft.trim();
    if (term === find) return;
    const wait = setTimeout(() => setParams((p) => {
      const n = new URLSearchParams(p);
      if (term) n.set("find", term);
      else n.delete("find");
      return n;
    }, { replace: true }), 350);
    return () => clearTimeout(wait);
  }, [findDraft, find, setParams]);
  const donors = useAllDonors();
  const sires = useAllSires();
  const maps = useMemo(() => linkMaps(donors.data, sires.data), [donors.data, sires.data]);

  const inScope = useMemo(
    () => (q.data ?? []).filter((t) => (!farm || t.farm_location === farm) && inDateRange(t.et_date, dateFrom, dateTo)),
    [q.data, farm, dateFrom, dateTo]
  );
  const rows = useMemo(() => {
    const hasIssue = (t: (typeof inScope)[number]) => {
      const found = transferIssues(t);
      if (issues === "entry_rules") return found.rules.length > 0;
      if (issues === "open_questions") return found.questions > 0;
      if (issues === "timing") return found.timing.length > 0;
      return issues !== "any" || found.any;
    };
    return inScope.filter(
      (t) =>
        (outcome === "all" || readPregnancy(t.pc1_result).status === outcome) &&
        (!ff || (t.fresh_or_frozen ?? "") === ff) &&
        (!tech || (t.technician_name ?? "") === tech) &&
        (!client || String(t.client_id ?? "") === client) &&
        (!protocol || (t.protocol_name ?? "") === protocol) &&
        (!foundIds || foundIds.has(t.transfer_id)) &&
        hasIssue(t)
    );
  }, [inScope, outcome, ff, tech, client, protocol, foundIds, issues]);
  const protocols = useMemo(() => [...new Set(inScope.map((t) => t.protocol_name).filter(Boolean) as string[])].sort(), [inScope]);
  const clientsInScope = useMemo(() => {
    const used = new Set(inScope.map((t) => t.client_id).filter((id) => id != null));
    return (clients.data ?? []).filter((c) => used.has(c.client_id));
  }, [clients.data, inScope]);
  const withIssues = useMemo(() => inScope.filter((t) => transferIssues(t).any).length, [inScope]);
  const technicians = useMemo(() => [...new Set(inScope.map((t) => t.technician_name).filter(Boolean) as string[])].sort(), [inScope]);
  const freshFrozen = useMemo(() => [...new Set(inScope.map((t) => t.fresh_or_frozen).filter(Boolean) as string[])].sort(), [inScope]);
  const set = (key: string, value: string) =>
    setParams((p) => {
      const n = new URLSearchParams(p);
      if (!value || value === "all") n.delete(key);
      else n.set(key, value);
      return n;
    }, { replace: true });
  const loading = (q.loading && !q.data) || (Boolean(find) && found.loading && !found.data);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical"
        title="Embryo Transfers"
        description="One row per transfer. A recipient with several attempts has several rows; none are merged."
        scope={{ farm: true, dates: true }}
        actions={
          canWrite ? (
            <Link to="/transfers/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">
              <Plus className="h-4 w-4" aria-hidden /> New transfer
            </Link>
          ) : undefined
        }
      />
      <Panel>{loading ? <div className="h-16" /> : <PregnancySummary results={rows.map((t) => t.pc1_result)} label="First pregnancy check (PC1), rows below" />}</Panel>
      <Panel>
        <DataTable
          caption="Embryo transfers"
          rows={loading ? undefined : rows}
          columns={transferColumns(maps)}
          rowKey={(t) => t.transfer_id}
          rowHref={(t) => paths.transfer(t.transfer_id)}
          loading={loading}
          error={q.error ?? found.error}
          onRetry={q.reload}
          exportName="ovulite-transfers"
          searchPlaceholder="Narrow the rows shown…"
          initialSort={{ key: "et_date", dir: "desc" }}
          emptyTitle="No transfers in range"
          toolbar={
            <>
              <label>
                <span className="sr-only">Find a case</span>
                <input type="search" data-case-search value={findDraft} onChange={(e) => setFindDraft(e.target.value)}
                  placeholder="Find a case: ET, tag now or earlier, donor, sire, embryo ID, farm, client"
                  title="Searched on the server: the ET number, the recipient's tag now or earlier, the donor, the sire, an embryo identifier, the farm or the client"
                  className={`${selectCls} w-80`} />
              </label>
              {find && found.data && (
                <span className="text-xs text-[#3F4758]" data-case-found>{found.data.length} {found.data.length === 1 ? "case matches" : "cases match"} &ldquo;{find}&rdquo;</span>
              )}
              {clientsInScope.length > 0 && (
                <label>
                  <span className="sr-only">Client</span>
                  <select data-filter="client" className={selectCls} value={client} onChange={(e) => set("client", e.target.value)}>
                    <option value="">All clients</option>
                    {clientsInScope.map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
                  </select>
                </label>
              )}
              <label>
                <span className="sr-only">Result</span>
                <select data-filter="outcome" className={selectCls} value={outcome} onChange={(e) => set("outcome", e.target.value)}>
                  {OUTCOMES.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
                </select>
              </label>
              <label>
                <span className="sr-only">Protocol</span>
                <select data-filter="protocol" className={selectCls} value={protocol} onChange={(e) => set("protocol", e.target.value)}>
                  <option value="">All protocols</option>
                  {protocols.map((v) => <option key={v}>{v}</option>)}
                </select>
              </label>
              <label>
                <span className="sr-only">Fresh or frozen</span>
                <select className={selectCls} value={ff} onChange={(e) => set("ff", e.target.value)}>
                  <option value="">Fresh and frozen</option>
                  {freshFrozen.map((v) => <option key={v}>{v}</option>)}
                </select>
              </label>
              <label>
                <span className="sr-only">Technician</span>
                <select className={selectCls} value={tech} onChange={(e) => set("tech", e.target.value)}>
                  <option value="">All technicians</option>
                  {technicians.map((v) => <option key={v}>{v}</option>)}
                </select>
              </label>
              <label>
                <span className="sr-only">Data quality</span>
                <select data-filter="issues" className={selectCls} value={issues} onChange={(e) => set("issues", e.target.value)}>
                  {ISSUES.map((o) => (
                    <option key={o.key} value={o.key}>
                      {o.key === "any" ? `${o.label} (${withIssues})` : o.label}
                    </option>
                  ))}
                </select>
              </label>
            </>
          }
        />
      </Panel>
    </div>
  );
}
