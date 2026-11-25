import { useMemo } from "react";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { GroupRateTable, type RateGroup } from "@/components/common/GroupRateTable";
import { MetricCard } from "@/components/common/MetricCard";
import { OutcomeByMonthChart } from "@/components/common/OutcomeByMonthChart";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { LoadingSkeleton } from "@/components/common/states";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useApiQuery } from "@/lib/useApiQuery";
import { paths } from "@/lib/entityPaths";
import { fmtFraction, fmtNumber, inDateRange } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllTransfers } from "@/lib/resources";
import type { ETTransferDetail } from "@/lib/types";
import { LabFunnelRows, type StageCount } from "@/components/common/LabFunnel";
import { BandsPanel, TechnicianFairUse, TechnicianProtocolPanel, TrendsPanel } from "./FairComparisons";

const SOURCE = "Counted on the server from the transfer records under the topbar filters.";

type CountedGroup = { key: string; results: Record<string, number> };
type Counts = { transfers: number; by_month: CountedGroup[]; by_fresh_or_frozen: CountedGroup[]; by_protocol: CountedGroup[]; by_grade: CountedGroup[];
  by_sire: CountedGroup[]; second_checks: { first: string; second: string; transfers: number }[] };
type LabCounts = { opu_sessions: number; ivf_batches: number; stages: StageCount[];
  donors: { donor_id: number; tag: string; sessions: number; pooled: number; with_count: number; oocytes: number }[] };

/** The counts behind a page: no record reaches the browser (DEC-146). */
function useCounts() {
  const { farm, dateFrom, dateTo } = useWorkspace();
  return useApiQuery<Counts>(`analytics/groups:${farm ?? ""}:${dateFrom ?? ""}:${dateTo ?? ""}`, (signal) =>
    api.get<Counts>("/analytics/groups", { params: { farm, date_from: dateFrom, date_to: dateTo }, signal }).then((r) => r.data), { staleMs: 60_000 });
}

/** Each recorded result as often as it was counted, for the tables and charts that read results. */
const results = (g: CountedGroup) => Object.entries(g.results).flatMap(([result, n]) => Array<string | null>(n).fill(result || null));
const groups = (list: CountedGroup[] | undefined): RateGroup[] => (list ?? []).map((g) => ({ key: g.key, label: g.key, results: results(g) }));

function useScoped({ ignoreFarm = false }: { ignoreFarm?: boolean } = {}) {
  const { farm: selectedFarm, dateFrom, dateTo } = useWorkspace();
  const farm = ignoreFarm ? undefined : selectedFarm;
  const q = useAllTransfers();
  const rows = useMemo(
    () => (q.data ?? []).filter((t) => (!farm || t.farm_location === farm) && inDateRange(t.et_date, dateFrom, dateTo)),
    [q.data, farm, dateFrom, dateTo]
  );
  return { rows, loading: q.loading && !q.data, error: q.error };
}

/** By client (migration 023): the client's id is the key, because two clients may share a name. */
function groupByClient(rows: ETTransferDetail[]): RateGroup[] {
  const m = new Map<string, { label: string; list: ETTransferDetail[] }>();
  for (const t of rows) {
    const k = t.client_id != null ? String(t.client_id) : "";
    const group = m.get(k) ?? { label: t.client_name ?? "Not recorded", list: [] };
    group.list.push(t);
    m.set(k, group);
  }
  return [...m.entries()].map(([k, g]) => ({
    key: k || "Not recorded",
    label: k ? g.label : "Not recorded",
    href: k ? paths.client(k) : null,
    results: g.list.map((t) => t.pc1_result),
  }));
}

function groupBy(rows: ETTransferDetail[], key: (t: ETTransferDetail) => string | null | undefined, href?: (k: string) => string | null): RateGroup[] {
  const m = new Map<string, ETTransferDetail[]>();
  for (const t of rows) {
    const k = key(t) || "Not recorded";
    const list = m.get(k) ?? [];
    list.push(t);
    m.set(k, list);
  }
  return [...m.entries()].map(([k, list]) => ({
    key: k,
    label: k,
    href: k === "Not recorded" ? null : href?.(k) ?? null,
    results: list.map((t) => t.pc1_result),
  }));
}

export function TransferAnalyticsPage() {
  const q = useCounts();
  const loading = q.loading && !q.data;
  const months = (q.data?.by_month ?? []).flatMap((g) => results(g).map((r) => ({ et_date: `${g.key}-01`, pc1_result: r }))).filter((t) => /^\d{4}-\d{2}/.test(t.et_date));
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Transfer analysis" description={SOURCE} scope={{ farm: true, dates: true }} />
      <Panel title="Transfers per month">{loading ? <LoadingSkeleton rows={4} /> : <OutcomeByMonthChart transfers={months} height={260} />}</Panel>
      <Panel title="Fresh or frozen">
        <GroupRateTable caption="PC1 pregnancy rate by fresh or frozen" groupHeader="Embryo" groups={groups(q.data?.by_fresh_or_frozen)} loading={loading} error={q.error} exportName="ovulite-rate-fresh-frozen" />
      </Panel>
      <Panel title="Protocol">
        <GroupRateTable caption="PC1 pregnancy rate by protocol" groupHeader="Protocol" groups={groups(q.data?.by_protocol)} loading={loading} error={q.error} exportName="ovulite-rate-protocol" />
      </Panel>
      <Panel title="Embryo grade">
        <GroupRateTable caption="PC1 pregnancy rate by embryo grade" groupHeader="Grade" groups={groups(q.data?.by_grade)} loading={loading} error={q.error} exportName="ovulite-rate-grade" />
      </Panel>
      <Panel title="Sire">
        <GroupRateTable caption="PC1 pregnancy rate by sire" groupHeader="Sire" groups={groups(q.data?.by_sire)} loading={loading} error={q.error} exportName="ovulite-rate-sire" />
      </Panel>
    </div>
  );
}

export function PregnancyAnalyticsPage() {
  const q = useCounts();
  const loading = q.loading && !q.data;
  const all = (q.data?.by_month ?? []).flatMap(results);
  const second = (q.data?.second_checks ?? []).map((r) => ({ k: `${r.first}→${r.second}`, pc1: readPregnancy(r.first || null).label, pc2: readPregnancy(r.second).label, n: r.transfers }));
  const withSecond = second.reduce((n, r) => n + r.n, 0);
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Pregnancy analysis" description={SOURCE} scope={{ farm: true, dates: true }} />
      <Panel title="First check (PC1)">{loading ? <LoadingSkeleton rows={2} /> : <PregnancySummary results={all} />}</Panel>
      <Panel title="Second check (PC2) against PC1" description={`PC2 is recorded on ${withSecond.toLocaleString("en-GB")} of ${(q.data?.transfers ?? 0).toLocaleString("en-GB")} transfers. Each row is how many transfers have that pair of results.`}>
        <DataTable
          caption="PC1 to PC2"
          rows={loading ? undefined : second}
          loading={loading}
          error={q.error}
          rowKey={(r) => r.k}
          searchable={false}
          initialSort={{ key: "n", dir: "desc" }}
          emptyTitle="No second checks recorded"
          columns={[
            { key: "pc1", header: "PC1 result", value: (r) => r.pc1 },
            { key: "pc2", header: "PC2 result", value: (r) => r.pc2 },
            { key: "n", header: "Transfers", align: "right", value: (r) => r.n },
          ]}
        />
      </Panel>
      <BandsPanel />
      <Panel title="By month of transfer">
        <GroupRateTable caption="PC1 pregnancy rate by month" groupHeader="Month" groups={groups(q.data?.by_month)} loading={loading} error={q.error} exportName="ovulite-rate-month" />
      </Panel>
    </div>
  );
}

export function FarmAnalyticsPage() {
  const { rows, loading, error } = useScoped({ ignoreFarm: true });
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Farm comparison" description={`${SOURCE} Farms are compared as recorded on each transfer.`} scope={{ farm: "Comparing farms needs every farm; the farm filter is not applied here.", dates: true }} />
      <Panel title="PC1 pregnancy rate by farm">
        <GroupRateTable caption="PC1 pregnancy rate by farm" groupHeader="Farm" groups={groupBy(rows, (t) => t.farm_location, (k) => paths.farmLocation(k))} loading={loading} error={error} exportName="ovulite-rate-farm" />
      </Panel>
      <Panel title="PC1 pregnancy rate by client">
        <GroupRateTable caption="PC1 pregnancy rate by client" groupHeader="Client" groups={groupByClient(rows)} loading={loading} error={error} exportName="ovulite-rate-client" />
      </Panel>
    </div>
  );
}

export function TechnicianAnalyticsPage() {
  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Analytics"
        title="Technicians"
        description="Each technician beside what their own cases predict, never ranked (SRS FR7.27). Outside the administrators, technicians are shown as codes."
        scope={{ farm: "The comparison uses every transfer with a result", dates: "The comparison uses every transfer with a result" }}
      />
      <TechnicianFairUse />
      <TechnicianProtocolPanel />
      <TrendsPanel />
    </div>
  );
}

export function LabAnalyticsPage() {
  const { user } = useAuth();
  const records = getPermissions(user?.role).canViewRecords;
  const { dateFrom, dateTo } = useWorkspace();
  const q = useApiQuery<LabCounts>(`analytics/laboratory:${dateFrom ?? ""}:${dateTo ?? ""}`, (signal) =>
    api.get<LabCounts>("/analytics/laboratory", { params: { date_from: dateFrom, date_to: dateTo }, signal }).then((r) => r.data), { staleMs: 60_000 });
  const loading = q.loading && !q.data;
  const blastocysts = q.data?.stages.find((s) => s.key === "blastocysts");
  const yieldRate = blastocysts && blastocysts.denominator ? blastocysts.numerator / blastocysts.denominator : null;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Laboratory analysis" description="OPU sessions and IVF batches as recorded, counted on the server. Totals are batch-level; rates pool only the batches that recorded both counts." scope={{ farm: "IVF batches carry no farm", dates: true }} />
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="OPU sessions" value={loading ? undefined : q.data?.opu_sessions} loading={loading} />
        <MetricCard label="IVF batches" value={loading ? undefined : q.data?.ivf_batches} loading={loading} />
        <MetricCard
          label="Embryo yield"
          value={loading ? undefined : yieldRate != null ? fmtFraction(yieldRate) : null}
          loading={loading}
          detail={loading ? undefined : `Blastocysts ÷ oocytes used, over ${blastocysts?.rate_batches ?? 0} of ${q.data?.ivf_batches ?? 0} batches recording both`}
          definition="Blastocysts ÷ oocytes used, pooled over batches that recorded both counts."
        />
      </div>
      <Panel title="Production stages">{loading ? <LoadingSkeleton rows={4} /> : <LabFunnelRows rows={q.data?.stages ?? []} batches={q.data?.ivf_batches ?? 0} />}</Panel>
      <Panel title="Donor production" description="Oocytes per session averages only the sessions that recorded a count. A pooled session (two donors' oocytes collected together) counts whole for each of its donors and is named: its total is never split.">
        <DataTable
          caption="Donor production"
          rows={loading ? undefined : q.data?.donors}
          loading={loading}
          error={q.error}
          rowKey={(d) => d.donor_id}
          rowHref={records ? (d) => paths.donor(d.donor_id) : undefined}
          exportName="ovulite-donor-production"
          initialSort={{ key: "sessions", dir: "desc" }}
          emptyTitle="No OPU sessions in range"
          columns={[
            { key: "donor", header: "Donor", value: (d) => d.tag, cell: (d) => (records ? <EntityLink mono to={paths.donor(d.donor_id)}>{d.tag}</EntityLink> : <span className="font-mono">{d.tag}</span>) },
            { key: "sessions", header: "Sessions", align: "right", value: (d) => d.sessions, cell: (d) => (d.pooled ? `${d.sessions} (${d.pooled} pooled)` : d.sessions) },
            { key: "oocytes", header: "Oocytes recovered", align: "right", value: (d) => (d.with_count ? d.oocytes : null) },
            { key: "mean", header: "Per session", align: "right", value: (d) => (d.with_count ? d.oocytes / d.with_count : null), cell: (d) => (d.with_count ? `${fmtNumber(d.oocytes / d.with_count, 1)} (${d.with_count} counted)` : null) },
          ]}
        />
      </Panel>
    </div>
  );
}
