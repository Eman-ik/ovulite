import { useMemo } from "react";
import { useParams } from "react-router-dom";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { LabFunnelRows, STAGE_KEYS } from "@/components/common/LabFunnel";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtFraction, inDateRange } from "@/lib/format";
import { orderLineHref, useAllDonors, useAllEmbryos, useAllIvfBatches, useRecord, type OrderLinked } from "@/lib/resources";
import type { IVFBatch } from "@/lib/types";
import { embryoColumns } from "@/features/embryos/embryoColumns";
import { ivfColumns } from "./labColumns";
import { RecordFreshEmbryos } from "./RecordFreshEmbryos";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";

/**
 * Stage totals for a set of batches. Each stage's rate against oocytes used is
 * pooled only over batches that recorded both counts, and says how many did,
 * so a stage recorded in 3 batches is never divided by oocytes from 40.
 */
export function LabFunnel({ batches }: { batches: IVFBatch[] }) {
  const rows = STAGE_KEYS.map((key) => {
    const withBoth = batches.filter((b) => b[key] != null && b.oocytes_used != null && b.oocytes_used > 0);
    return {
      key,
      recorded_in: batches.filter((b) => b[key] != null).length,
      total: batches.reduce((n, b) => n + (b[key] ?? 0), 0),
      numerator: withBoth.reduce((n, b) => n + (b[key] ?? 0), 0),
      denominator: withBoth.reduce((n, b) => n + (b.oocytes_used ?? 0), 0),
      rate_batches: withBoth.length,
    };
  });
  return <LabFunnelRows rows={rows} batches={batches.length} />;
}

export function IvfBatchesPage() {
  const { dateFrom, dateTo } = useWorkspace();
  const q = useAllIvfBatches();
  const rows = useMemo(() => (q.data ?? []).filter((b) => inDateRange(b.ivf_date ?? b.opu_date, dateFrom, dateTo)), [q.data, dateFrom, dateTo]);
  const loading = q.loading && !q.data;
  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="IVF laboratory"
        title="IVF Batches"
        description="One row per fertilisation batch, linked to the OPU session its oocytes came from."
        scope={{ farm: "Batches carry no farm; open a farm to see batches from its OPU sessions.", dates: true }}
      />
      <Panel title="Production" description="Across the batches listed below.">
        {loading ? <LoadingSkeleton rows={4} /> : <LabFunnel batches={rows} />}
      </Panel>
      <Panel>
        <DataTable
          caption="IVF batches"
          rows={loading ? undefined : rows}
          columns={ivfColumns()}
          rowKey={(b) => b.ivf_batch_id}
          rowHref={(b) => paths.ivfBatch(b.ivf_batch_id)}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          exportName="ovulite-ivf-batches"
          initialSort={{ key: "date", dir: "desc" }}
          emptyTitle="No IVF batches recorded"
        />
      </Panel>
    </div>
  );
}

export function IvfBatchDetailPage() {
  const { batchId } = useParams();
  const id = Number(batchId);
  const valid = Number.isInteger(id) && id > 0;
  const batch = useRecord<IVFBatch>(valid ? `ivf:${id}` : null, valid ? `/ivf-batches/${id}` : null);
  const embryos = useAllEmbryos();
  const donors = useAllDonors();
  const { user } = useAuth();
  // Recording embryos is lab work (DEC-82): the roles the API lets write lab records (LAB_WRITE_ROLES).
  const canRecord = getPermissions(user?.role).canEnterLabData;
  const fromBatch = useMemo(() => (embryos.data ?? []).filter((e) => e.ivf_batch_id === id), [embryos.data, id]);
  const donorTag = useMemo(() => {
    const m = new Map((donors.data ?? []).map((d) => [d.donor_id, d.tag_id]));
    return (did: number) => m.get(did);
  }, [donors.data]);

  if (!valid) return <ErrorState title="This is not a batch address" />;
  if (batch.error) return <ErrorState message={batch.error} onRetry={batch.reload} />;
  if (!batch.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading batch" /></div>;
  const b = batch.data;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="IVF batch" title={b.ivf_date ? fmtDate(b.ivf_date) : "IVF date not recorded"} description={[b.opu_donor_tag && `Donor ${b.opu_donor_tag}`, b.sire_name && `Sire ${b.sire_name}`].filter(Boolean).join(" × ") || undefined} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Oocytes used" value={b.oocytes_used} />
        <MetricCard label="Cleaved" value={b.cleaved_embryos} detail={b.cleavage_rate != null ? `${fmtFraction(b.cleavage_rate)} of oocytes used` : undefined} />
        <MetricCard label="Blastocysts" value={b.blastocysts} detail={b.blastocyst_rate != null ? `${fmtFraction(b.blastocyst_rate)} of oocytes used` : undefined} />
        <MetricCard label="Embryos recorded individually" value={embryos.loading && !embryos.data ? undefined : fromBatch.length} loading={embryos.loading && !embryos.data} detail="Linked to this batch" />
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Batch">
          <DetailList
            items={[
              { label: "From OPU session", value: <EntityLink to={paths.opu(b.opu_id)}>{b.opu_date ? `OPU of ${fmtDate(b.opu_date)}` : "Open the session"}</EntityLink> },
              { label: "Donor", value: b.opu_donor_tag },
              { label: "Sire", value: b.sire_id ? <EntityLink to={paths.sire(b.sire_id)}>{b.sire_name ?? `Sire #${b.sire_id}`}</EntityLink> : null },
              // SRS FR3.3, DR-7 (migration 047): what the straw was, as recorded.
              { label: "Semen", value: b.semen_type ? `${b.semen_type}${b.sorted_sex ? ` · ${b.sorted_sex === "Not sorted" ? "not sorted" : `sorted to ${b.sorted_sex.toLowerCase()}`}` : ""}` : null },
              { label: "Client order", value: orderLineHref(b as OrderLinked) ? <EntityLink to={orderLineHref(b as OrderLinked)!}>{(b as OrderLinked).order_label}</EntityLink> : null },
              { label: "Embryologist", value: b.embryologist_name },
              { label: "Culture media", value: b.culture_media },
              { label: "Mature oocytes", value: b.mature_oocytes },
              { label: "Degenerated", value: b.degenerated_embryos },
              { label: "Notes", value: b.notes },
            ]}
          />
        </Panel>
        <Panel title="Stages">
          <LabFunnel batches={[b]} />
        </Panel>
      </div>
      {canRecord && <RecordFreshEmbryos batch={b} onSaved={embryos.reload} />}
      <Panel title="Embryos from this batch" description="Only embryos recorded individually with this batch id. The batch's blastocyst count is a total and is not turned into rows.">
        <DataTable caption="Embryos from this batch" rows={embryos.data ? fromBatch : undefined} loading={embryos.loading} error={embryos.error} columns={embryoColumns({ donorTag, sireName: (id) => (id === b.sire_id ? b.sire_name ?? undefined : undefined) }, ["batch"])} rowKey={(e) => e.embryo_id} rowHref={(e) => paths.embryo(e.embryo_id)} emptyTitle="No individually recorded embryos link to this batch" />
      </Panel>
    </div>
  );
}
