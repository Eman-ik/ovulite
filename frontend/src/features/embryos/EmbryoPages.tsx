import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Beaker, HeartPulse, Snowflake } from "lucide-react";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { SampleEmbryo } from "@/components/common/SampleEmbryo";
import { DetailList, Panel } from "@/components/common/Panel";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { PregnancyBadge, StatusBadge } from "@/components/common/StatusBadge";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { useAllDonors, useAllEmbryos, useAllSires, useAllTransfers, useRecord } from "@/lib/resources";
import type { Embryo, EmbryoTimeline, ETTransferDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { embryoColumns } from "./embryoColumns";
import { EmbryoBankSummary } from "./EmbryoBankPage";
import { EmbryoDescription } from "./EmbryoDescription";
import { EmbryoFreeze } from "./EmbryoFreeze";
import { EmbryoRelease } from "./EmbryoRelease";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { etLabel } from "@/lib/etNumber";
import { invalidateQueries } from "@/lib/useApiQuery";
import { embryoName } from "@/lib/embryoNames";

/**
 * Embryos as individually recorded. Most embryo rows in this programme were
 * created from the transfer sheet: one per transfer, with the stage and grade
 * observed at transfer and no IVF batch. Those are labelled "recorded at
 * transfer", not presented as a lab inventory the data does not contain.
 */

type Source = "lab" | "transfer" | "unlinked";
const SOURCE_LABEL: Record<Source, string> = { lab: "Lab record", transfer: "Recorded at transfer", unlinked: "No batch or transfer" };

function sourceOf(e: Embryo, transfer: ETTransferDetail | undefined): Source {
  if (e.ivf_batch_id != null) return "lab";
  return transfer ? "transfer" : "unlinked";
}

function useEmbryoContext() {
  const donors = useAllDonors();
  const sires = useAllSires();
  const transfers = useAllTransfers();
  return useMemo(() => {
    const dm = new Map((donors.data ?? []).map((d) => [d.donor_id, d.tag_id]));
    const sm = new Map((sires.data ?? []).map((s) => [s.sire_id, s.name]));
    const byEmbryo = new Map<number, ETTransferDetail>();
    for (const t of transfers.data ?? []) if (t.embryo_id != null) byEmbryo.set(t.embryo_id, t);
    return { donorTag: (id: number) => dm.get(id), sireName: (id: number) => sm.get(id), byEmbryo, transfersLoading: transfers.loading && !transfers.data };
  }, [donors.data, sires.data, transfers.data, transfers.loading]);
}

export function EmbryosPage() {
  const q = useAllEmbryos();
  const ctx = useEmbryoContext();
  const [source, setSource] = useState<Source | "all">("all");
  const rows = useMemo(() => (q.data ?? []).map((e) => ({ e, t: ctx.byEmbryo.get(e.embryo_id) })), [q.data, ctx.byEmbryo]);
  const counts = useMemo(() => {
    const c = { all: rows.length, lab: 0, transfer: 0, unlinked: 0 };
    for (const r of rows) c[sourceOf(r.e, r.t)] += 1;
    return c;
  }, [rows]);
  const shown = source === "all" ? rows : rows.filter((r) => sourceOf(r.e, r.t) === source);
  const loading = (q.loading && !q.data) || ctx.transfersLoading;
  const frozen = rows.filter((r) => (r.e.fresh_or_frozen ?? "").toLowerCase() === "frozen").length;

  const base = embryoColumns({ donorTag: ctx.donorTag, sireName: ctx.sireName });
  const columns: Column<{ e: Embryo; t?: ETTransferDetail }>[] = [
    ...base.map((c) => ({ ...c, value: c.value ? (r: { e: Embryo }) => c.value!(r.e) : undefined, cell: c.cell ? (r: { e: Embryo }) => c.cell!(r.e) : undefined })),
    { key: "source", header: "Source", headerTitle: "Lab record: has an IVF batch. Recorded at transfer: details observed on the transfer sheet.", value: (r) => SOURCE_LABEL[sourceOf(r.e, r.t)] },
    { key: "transfer", header: "Transfer", value: (r) => r.t?.et_number ?? null, cell: (r) => (r.t ? <EntityLink to={paths.transfer(r.t.transfer_id)}>{etLabel(r.t)}</EntityLink> : null) },
    { key: "pc1", header: "PC1", value: (r) => r.t?.pc1_result ?? null, cell: (r) => (r.t ? <PregnancyBadge value={r.t.pc1_result} showRecorded={false} /> : null), hidden: true },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical & laboratory"
        title="Embryos"
        description="Embryos recorded one by one. Embryos created from the transfer sheet carry the stage and grade seen at transfer and are labelled as such; they are not a lab inventory."
        scope={{ farm: "Embryos carry no farm.", dates: "Embryos are listed regardless of the date range." }}
        actions={<SampleEmbryo index={0} />}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="Embryos recorded" value={loading ? undefined : rows.length} loading={loading} icon={Beaker} />
        <MetricCard label="Linked to a transfer" value={loading ? undefined : rows.filter((r) => r.t).length} loading={loading} icon={HeartPulse} />
        <MetricCard label="Frozen" value={loading ? undefined : frozen} loading={loading} icon={Snowflake} detail="As recorded in fresh / frozen" />
      </div>
      <Panel>
        <DataTable
          caption="Embryos"
          rows={loading ? undefined : shown}
          columns={columns}
          rowKey={(r) => r.e.embryo_id}
          rowHref={(r) => paths.embryo(r.e.embryo_id)}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          exportName="ovulite-embryos"
          searchPlaceholder="Search donor, sire, grade or cane"
          initialSort={{ key: "embryo", dir: "desc" }}
          toolbar={
            <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by source">
              {(["all", "lab", "transfer", "unlinked"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={source === k}
                  onClick={() => setSource(k)}
                  className={cn(
                    "h-9 rounded-xl border px-3 text-xs font-medium",
                    source === k ? "border-[#2E3645] bg-[#2E3645] text-[#EAF1F1]" : "border-[var(--border)] bg-white hover:bg-black/[0.03]"
                  )}
                >
                  {k === "all" ? "All" : SOURCE_LABEL[k]} {!loading && <span className="opacity-80">({counts[k].toLocaleString("en-GB")})</span>}
                </button>
              ))}
            </div>
          }
        />
      </Panel>
    </div>
  );
}

export function EmbryoDetailPage() {
  const { embryoId } = useParams();
  const navigate = useNavigate();
  const id = Number(embryoId);
  const valid = Number.isInteger(id) && id > 0;
  const embryo = useRecord<Embryo>(valid ? `embryo:${id}` : null, valid ? `/embryos/${id}` : null);
  const timeline = useRecord<EmbryoTimeline>(valid ? `embryo-timeline:${id}` : null, valid ? `/lab/embryos/${id}/timeline` : null);
  const ctx = useEmbryoContext();
  const { user } = useAuth();
  const labWrite = getPermissions(user?.role).canEnterLabData;

  if (!valid) return <ErrorState title="This is not an embryo address" />;
  if (embryo.error) return <ErrorState message={embryo.error} onRetry={embryo.reload} />;
  if (!embryo.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading embryo" /></div>;
  const e = embryo.data;
  const t = ctx.byEmbryo.get(e.embryo_id);
  const source = sourceOf(e, t);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow={`Embryo ${embryoName(e)}`}
        title={[e.stage != null && `Stage ${e.stage}`, e.grade != null && `Grade ${e.grade}`].filter(Boolean).join(" · ") || "Stage and grade not recorded"}
        description={source === "transfer" ? "Recorded from the transfer sheet: these are the details observed at transfer, not a lab inventory entry." : undefined}
        actions={<StatusBadge tone={source === "lab" ? "info" : "neutral"}>{SOURCE_LABEL[source]}</StatusBadge>}
      />
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Origin">
          <DetailList
            items={[
              { label: "Donor", value: e.donor_id ? <EntityLink mono to={paths.donor(e.donor_id)}>{ctx.donorTag(e.donor_id) ?? `Donor #${e.donor_id}`}</EntityLink> : null },
              { label: "Sire", value: e.sire_id ? <EntityLink to={paths.sire(e.sire_id)}>{ctx.sireName(e.sire_id) ?? `Sire #${e.sire_id}`}</EntityLink> : null },
              { label: "OPU session", value: e.opu_id ? <EntityLink to={paths.opu(e.opu_id)}>{e.opu_date ? `OPU of ${fmtDate(e.opu_date)}` : "Open the session"}</EntityLink> : null },
              { label: "OPU date", value: e.opu_date ? fmtDate(e.opu_date) : null },
              { label: "IVF batch", value: e.ivf_batch_id ? <EntityLink to={paths.ivfBatch(e.ivf_batch_id)}>Open the batch</EntityLink> : null },
              // SRS FR3.5 (migration 047): where it came from, as recorded; imported embryos have none.
              { label: "Origin", value: e.origin ? `${e.origin === "IVF" ? "Made here (IVF)" : e.origin === "MOET" ? "MOET (flushed)" : "Brought in"}${e.origin_note ? `: ${e.origin_note}` : ""}` : null },
            ]}
          />
        </Panel>
        <Panel title="Grading and storage">
          <DetailList
            items={[
              { label: "Stage", value: e.stage, hint: "IETS stage code 1–9" },
              { label: "Grade", value: e.grade, hint: "Quality grade 1 to 3: good, fair, poor" },
              { label: "AI-suggested grade", value: e.ai_grade, hint: "From the image model, if one was run. A suggestion, not the recorded grade." },
              { label: "Fresh or frozen", value: e.fresh_or_frozen },
              { label: "Frozen on", value: e.freezing_date ? fmtDate(e.freezing_date) : null },
              { label: "Cane", value: e.cane_number },
              { label: "Notes", value: e.notes },
            ]}
          />
        </Panel>
      </div>
      {(e.fresh_or_frozen === "Frozen" || e.storage_location_id) && <EmbryoBankSummary embryoId={e.embryo_id} canOpenBank />}
      <EmbryoFreeze embryo={e} canWrite={labWrite} onSaved={embryo.reload} />
      <EmbryoRelease embryo={e} canWrite={labWrite} onSaved={embryo.reload} />
      <EmbryoDescription embryoId={e.embryo_id} />
      <Panel title="Transfer" description="The transfer that used this embryo, when one is linked.">
        {t ? (
          <DetailList
            columns={3}
            items={[
              { label: "Transfer", value: <EntityLink to={paths.transfer(t.transfer_id)}>{etLabel(t)} · {fmtDate(t.et_date)}</EntityLink> },
              { label: "Recipient", value: <EntityLink mono to={t.recipient_id ? paths.recipient(t.recipient_id) : null}>{t.recipient_tag}</EntityLink> },
              { label: "First check", value: <PregnancyBadge value={t.pc1_result} /> },
            ]}
          />
        ) : (
          <p className="text-sm text-[#3F4758]">{ctx.transfersLoading ? "Loading…" : "No transfer is linked to this embryo."}</p>
        )}
      </Panel>
      <Panel title="Development observations" description={timeline.data?.note}>
        <DataTable
          caption="Embryo observations"
          rows={timeline.data?.observations}
          loading={timeline.loading}
          error={timeline.error}
          rowKey={(o) => o.observation_id}
          searchable={false}
          initialSort={{ key: "day", dir: "asc" }}
          emptyTitle="No development observations recorded"
          columns={[
            { key: "day", header: "Day", align: "right", value: (o) => o.day_number },
            { key: "date", header: "Date", value: (o) => o.observation_date, cell: (o) => fmtDate(o.observation_date) },
            { key: "stage", header: "Stage", value: (o) => o.stage_label ?? o.stage },
            { key: "grade", header: "Grade", align: "right", value: (o) => o.grade },
            { key: "cells", header: "Cells", align: "right", value: (o) => o.cell_count },
            { key: "arrested", header: "Arrested", value: (o) => (o.is_arrested == null ? null : o.is_arrested ? "Yes" : "No") },
            { key: "by", header: "Embryologist", value: (o) => o.embryologist_name },
            { key: "notes", header: "Notes", value: (o) => o.notes, hidden: true },
          ]}
        />
        {labWrite && <CorrectRecord name="observation" title="Correct an observation" url={(n) => `/lab/observations/${n}`} onDone={timeline.reload}
          items={(timeline.data?.observations ?? []).map((o) => ({ id: o.observation_id, label: `Day ${o.day_number} · ${fmtDate(o.observation_date)}`, version: o.version, values: o }))}
          fields={[{ key: "observation_date", label: "Date", kind: "date", required: true }, { key: "stage", label: "Stage (IETS 1 to 9)", kind: "number", min: "1", max: "9" },
            { key: "grade", label: "Grade (1 to 3)", kind: "number", min: "1", max: "3" }, { key: "cell_count", label: "Cells", kind: "number", min: "0", max: "500" },
            { key: "is_arrested", label: "Arrested", kind: "yesno" }, { key: "morphology", label: "Morphology" }, { key: "notes", label: "Notes" }]} />}
      </Panel>
      {labWrite && <CorrectRecord name="embryo" title="Void this embryo" url={(n) => `/embryos/${n}`} fields={[]} voidable="this embryo"
        items={[{ id: e.embryo_id, label: embryoName(e), values: {} }]} onDone={() => { invalidateQueries("list:embryos"); navigate("/embryos"); }} />}
    </div>
  );
}
