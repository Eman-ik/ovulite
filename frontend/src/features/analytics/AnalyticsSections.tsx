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
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtFraction, fmtNumber, inDateRange } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { useAllIvfBatches, useAllOpuSessions, useAllTransfers } from "@/lib/resources";
import type { ETTransferDetail } from "@/lib/types";
import { LabFunnel } from "@/features/lab/IvfBatchPages";

const SOURCE = "Computed in this browser from individual transfer records under the topbar filters.";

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
  const { rows, loading, error } = useScoped();
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Transfer analysis" description={SOURCE} scope={{ farm: true, dates: true }} />
      <Panel title="Transfers per month">{loading ? <LoadingSkeleton rows={4} /> : <OutcomeByMonthChart transfers={rows} height={260} />}</Panel>
      <Panel title="Fresh or frozen">
        <GroupRateTable caption="PC1 pregnancy rate by fresh or frozen" groupHeader="Embryo" groups={groupBy(rows, (t) => t.fresh_or_frozen)} loading={loading} error={error} exportName="ovulite-rate-fresh-frozen" />
      </Panel>
      <Panel title="Protocol">
        <GroupRateTable caption="PC1 pregnancy rate by protocol" groupHeader="Protocol" groups={groupBy(rows, (t) => t.protocol_name)} loading={loading} error={error} exportName="ovulite-rate-protocol" />
      </Panel>
      <Panel title="Embryo grade">
        <GroupRateTable caption="PC1 pregnancy rate by embryo grade" groupHeader="Grade" groups={groupBy(rows, (t) => (t.embryo_grade != null ? `Grade ${t.embryo_grade}` : null))} loading={loading} error={error} />
      </Panel>
      <Panel title="Sire">
        <GroupRateTable caption="PC1 pregnancy rate by sire" groupHeader="Sire" groups={groupBy(rows, (t) => t.sire_name)} loading={loading} error={error} exportName="ovulite-rate-sire" />
      </Panel>
    </div>
  );
}

export function PregnancyAnalyticsPage() {
  const { rows, loading, error } = useScoped();
  const pc2 = useMemo(() => {
    const withPc2 = rows.filter((t) => t.pc2_result);
    const cross = new Map<string, number>();
    for (const t of withPc2) {
      const k = `${readPregnancy(t.pc1_result).label}→${readPregnancy(t.pc2_result).label}`;
      cross.set(k, (cross.get(k) ?? 0) + 1);
    }
    return { n: withPc2.length, rows: [...cross.entries()].map(([k, n]) => ({ k, pc1: k.split("→")[0], pc2: k.split("→")[1], n })) };
  }, [rows]);
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Pregnancy analysis" description={SOURCE} scope={{ farm: true, dates: true }} />
      <Panel title="First check (PC1)">{loading ? <LoadingSkeleton rows={2} /> : <PregnancySummary results={rows.map((t) => t.pc1_result)} />}</Panel>
      <Panel title="Second check (PC2) against PC1" description={`PC2 is recorded on ${pc2.n.toLocaleString("en-GB")} of ${rows.length.toLocaleString("en-GB")} transfers. Each row is how many moved from one first-check result to one second-check result. A positive first check is never rewritten by a later one.`}>
        <DataTable
          caption="PC1 to PC2"
          rows={loading ? undefined : pc2.rows}
          loading={loading}
          error={error}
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
      <Panel title="By month of transfer">
        <GroupRateTable caption="PC1 pregnancy rate by month" groupHeader="Month" groups={groupBy(rows, (t) => t.et_date?.slice(0, 7))} loading={loading} error={error} exportName="ovulite-rate-month" />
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
  const { rows, loading, error } = useScoped();
  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Analytics"
        title="Technician performance"
        description={`${SOURCE} Rates are shown with their denominator and interval and are never ranked by raw pregnancy count. Differences between technicians also reflect which recipients, embryos and farms each one worked with.`}
        scope={{ farm: true, dates: true }}
      />
      <Panel title="ET technician">
        <GroupRateTable caption="PC1 pregnancy rate by ET technician" groupHeader="Technician" groups={groupBy(rows, (t) => t.technician_name)} loading={loading} error={error} exportName="ovulite-rate-technician" />
      </Panel>
      <Panel title="Assistant">
        <GroupRateTable caption="PC1 pregnancy rate by assistant" groupHeader="Assistant" groups={groupBy(rows, (t) => t.assistant_name)} loading={loading} error={error} />
      </Panel>
    </div>
  );
}

export function LabAnalyticsPage() {
  const { dateFrom, dateTo } = useWorkspace();
  const opuQ = useAllOpuSessions();
  const ivfQ = useAllIvfBatches();
  const opu = useMemo(() => (opuQ.data ?? []).filter((o) => inDateRange(o.opu_date, dateFrom, dateTo)), [opuQ.data, dateFrom, dateTo]);
  const ivf = useMemo(() => (ivfQ.data ?? []).filter((b) => inDateRange(b.ivf_date ?? b.opu_date, dateFrom, dateTo)), [ivfQ.data, dateFrom, dateTo]);
  const donors = useMemo(() => {
    const m = new Map<number, { id: number; tag: string; sessions: number; pooled: number; withCount: number; oocytes: number }>();
    for (const o of opu) {
      // A pooled session counts whole for each of its donors, and is flagged (the owner's rule, DEC-94).
      const owners = o.donors?.length ? o.donors : o.donor_id != null ? [{ donor_id: o.donor_id, tag_id: o.donor_tag }] : [];
      for (const owner of owners) {
        const d = m.get(owner.donor_id)
          ?? { id: owner.donor_id, tag: owner.tag_id ?? `#${owner.donor_id}`, sessions: 0, pooled: 0, withCount: 0, oocytes: 0 };
        d.sessions += 1;
        if (o.pooled) d.pooled += 1;
        if (o.oocytes_recovered != null) {
          d.withCount += 1;
          d.oocytes += o.oocytes_recovered;
        }
        m.set(owner.donor_id, d);
      }
    }
    return [...m.values()];
  }, [opu]);
  const loading = (opuQ.loading && !opuQ.data) || (ivfQ.loading && !ivfQ.data);
  const both = ivf.filter((b) => b.blastocysts != null && b.oocytes_used);
  const yieldRate = both.length ? both.reduce((n, b) => n + (b.blastocysts ?? 0), 0) / both.reduce((n, b) => n + (b.oocytes_used ?? 0), 0) : null;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Laboratory analysis" description="OPU sessions and IVF batches as recorded. Totals are batch-level; rates pool only the batches that recorded both counts." scope={{ farm: "Lab records carry no reliable farm; open a farm to see its sessions.", dates: true }} />
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="OPU sessions" value={loading ? undefined : opu.length} loading={loading} />
        <MetricCard label="IVF batches" value={loading ? undefined : ivf.length} loading={loading} />
        <MetricCard
          label="Embryo yield"
          value={loading ? undefined : yieldRate != null ? fmtFraction(yieldRate) : null}
          loading={loading}
          detail={loading ? undefined : `Blastocysts ÷ oocytes used, over ${both.length} of ${ivf.length} batches recording both`}
          definition="Blastocysts ÷ oocytes used, pooled over batches that recorded both counts."
        />
      </div>
      <Panel title="Production stages">{loading ? <LoadingSkeleton rows={4} /> : <LabFunnel batches={ivf} />}</Panel>
      <Panel title="Donor production" description="Oocytes per session averages only the sessions that recorded a count. A pooled session (two donors' oocytes collected together) counts whole for each of its donors: its totals are never split.">
        <DataTable
          caption="Donor production"
          rows={loading ? undefined : donors}
          loading={loading}
          error={opuQ.error}
          rowKey={(d) => d.id}
          rowHref={(d) => paths.donor(d.id)}
          exportName="ovulite-donor-production"
          initialSort={{ key: "sessions", dir: "desc" }}
          emptyTitle="No OPU sessions in range"
          columns={[
            { key: "donor", header: "Donor", value: (d) => d.tag, cell: (d) => <EntityLink mono to={paths.donor(d.id)}>{d.tag}</EntityLink> },
            { key: "sessions", header: "Sessions", align: "right", value: (d) => d.sessions, cell: (d) => (d.pooled ? `${d.sessions} (${d.pooled} pooled)` : d.sessions) },
            { key: "oocytes", header: "Oocytes recovered", align: "right", value: (d) => (d.withCount ? d.oocytes : null) },
            { key: "mean", header: "Per session", align: "right", value: (d) => (d.withCount ? d.oocytes / d.withCount : null), cell: (d) => (d.withCount ? `${fmtNumber(d.oocytes / d.withCount, 1)} (${d.withCount} counted)` : null) },
          ]}
        />
      </Panel>
    </div>
  );
}
