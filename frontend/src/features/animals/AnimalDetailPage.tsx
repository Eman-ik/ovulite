import { useMemo } from "react";
import { Navigate, useParams } from "react-router-dom";
import { Beaker, Dna, FlaskConical, HeartPulse } from "lucide-react";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { DataTable } from "@/components/common/DataTable";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { SectionTabs } from "@/components/common/SectionTabs";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Timeline, type TimelineItem } from "@/components/common/Timeline";
import { useAuth } from "@/contexts/auth";
import { parseAnimalId, paths } from "@/lib/entityPaths";
import { fmtDate, fmtNumber } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllDonors, useAllSires, useAllTransfers, useDonorSummary, useFilteredList, useRecord } from "@/lib/resources";
import type { Donor, Embryo, IVFBatch, OPUSession, Sire } from "@/lib/types";
import { embryoColumns } from "@/features/embryos/embryoColumns";
import { ivfColumns, opuColumns } from "@/features/lab/labColumns";
import { linkMaps, transferColumns } from "@/features/transfers/transferColumns";
import { etLabel } from "@/lib/etNumber";
import { AnimalStatusBadge, AnimalStatusPanel } from "./AnimalStatusPanel";
import { AnimalIdentity } from "./AnimalIdentity";

/** /animals/:animalId for donors and sires. A recipient's profile is /recipients/:id. */
export default function AnimalDetailPage() {
  const { animalId } = useParams();
  const ref = parseAnimalId(animalId);
  if (!ref) return <ErrorState title="This is not an animal address" message="Animal links look like /animals/donor-12 or /animals/sire-3." />;
  if (ref.kind === "recipient") return <Navigate to={paths.recipient(ref.id)} replace />;
  return ref.kind === "donor" ? <DonorProfile id={ref.id} /> : <SireProfile id={ref.id} />;
}

function useLinkMaps() {
  const donors = useAllDonors();
  const sires = useAllSires();
  const maps = useMemo(() => linkMaps(donors.data, sires.data), [donors.data, sires.data]);
  const donorTag = useMemo(() => {
    const m = new Map((donors.data ?? []).map((d) => [d.donor_id, d.tag_id]));
    return (id: number) => m.get(id);
  }, [donors.data]);
  const sireName = useMemo(() => {
    const m = new Map((sires.data ?? []).map((s) => [s.sire_id, s.name]));
    return (id: number) => m.get(id);
  }, [sires.data]);
  return { maps, donorTag, sireName };
}

/** OPU, IVF batches and embryos are lab records: a veterinarian's profile leaves them out (DEC-82). */
function useCanViewLab() {
  const { user } = useAuth();
  return getPermissions(user?.role).canViewLab;
}

/** Donors and sires are the laboratory's records: the roles that enter lab data record their status (FR2.27). */
function useCanEnterLab() {
  const { user } = useAuth();
  return getPermissions(user?.role).canEnterLabData;
}

function DonorProfile({ id }: { id: number }) {
  const donor = useRecord<Donor>(`donor:${id}`, `/donors/${id}`);
  const lab = useCanViewLab();
  const labWrite = useCanEnterLab();
  const { user } = useAuth();
  const etWrite = getPermissions(user?.role).canEnterETData;  // a recipient record is the ET team's
  const summary = useDonorSummary(lab ? id : null);
  const opu = useFilteredList<OPUSession>(lab ? `opu:donor:${id}` : null, "/opu-sessions/", { donor_id: id });
  const embryos = useFilteredList<Embryo>(lab ? `embryos:donor:${id}` : null, "/embryos/", { donor_id: id });
  const all = useAllTransfers();
  const { maps, sireName } = useLinkMaps();
  const tag = donor.data?.tag_id;
  // donor_tag on a transfer comes from its embryo's donor, and tags are unique per organisation.
  const transfers = useMemo(() => (tag ? (all.data ?? []).filter((t) => t.donor_tag === tag) : []), [all.data, tag]);

  const timeline = useMemo<TimelineItem[]>(
    () => [
      ...(opu.data ?? []).map((o) => ({
        id: `opu-${o.opu_id}`,
        date: o.opu_date,
        title: `OPU session #${o.opu_id}`,
        detail: `${o.oocytes_recovered ?? "Unrecorded"} oocytes recovered${o.farm_location ? ` · ${o.farm_location}` : ""}`,
        href: paths.opu(o.opu_id),
        tone: "info" as const,
      })),
      ...transfers.map((t) => ({
        id: `et-${t.transfer_id}`,
        date: t.et_date,
        title: `Embryo transferred to ${t.recipient_tag ?? "an unrecorded recipient"}`,
        detail: `${etLabel(t)} · first check: ${readPregnancy(t.pc1_result).label}`,
        href: paths.transfer(t.transfer_id),
        tone: "neutral" as const,
      })),
    ],
    [opu.data, transfers]
  );

  if (donor.error) return <ErrorState message={donor.error} onRetry={donor.reload} />;
  if (!donor.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading donor" /></div>;
  const d = donor.data;
  const s = summary.data;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Donor"
        title={<span className="font-mono">{d.tag_id}</span>}
        description={[d.breed, s?.age_years != null ? `${s.age_years.toFixed(1)} years` : null].filter(Boolean).join(" · ") || undefined}
        actions={<><StatusBadge tone="info">Donor</StatusBadge>{d.status && d.status !== "Active" && <AnimalStatusBadge status={d.status} />}</>}
      />
      {lab && (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="OPU sessions" value={s?.opu_sessions} loading={summary.loading} icon={Dna} />
        <MetricCard
          label="Oocytes per session"
          value={s?.mean_oocytes_per_session != null ? fmtNumber(s.mean_oocytes_per_session, 1) : s ? null : undefined}
          loading={summary.loading}
          icon={FlaskConical}
          detail={s ? `Mean over ${s.oocytes_recovered_sessions_with_data} session${s.oocytes_recovered_sessions_with_data === 1 ? "" : "s"} with a count` : undefined}
        />
        <MetricCard label="Embryos" value={s?.embryos} loading={summary.loading} icon={Beaker} />
        <MetricCard
          label="PC1 pregnancy rate"
          value={s?.pregnancy_rate_pct != null ? `${s.pregnancy_rate_pct.toFixed(1)}%` : s ? null : undefined}
          loading={summary.loading}
          icon={HeartPulse}
          detail={s ? `${s.pregnancies} of ${s.transfers_with_outcome} resolved transfers${s.transfers_with_outcome < 5 ? " · withheld below 5" : ""}` : undefined}
          definition="Pregnant ÷ (pregnant + not pregnant) at the first check, over transfers of this donor's embryos. Withheld below 5 resolved transfers."
        />
      </div>
      )}
      <SectionTabs
        label="Donor sections"
        tabs={[
          {
            key: "profile",
            label: "Profile",
            content: () => (
              <div className="grid gap-5 xl:grid-cols-2">
                <Panel title="Identity">
                  <DetailList
                    items={[
                      { label: "Tag", value: <span className="font-mono">{d.tag_id}</span> },
                      { label: "Breed", value: d.breed },
                      { label: "Age", value: s?.age_years != null ? `${s.age_years.toFixed(1)} years` : null },
                      { label: "Parity", value: s?.parity },
                      { label: "Reproductive status", value: s?.reproductive_status },
                      { label: "Birth weight EPD", value: d.birth_weight_epd },
                      { label: "Registered", value: fmtDate(d.created_at) },
                    ]}
                  />
                  {labWrite && <CorrectRecord name="donor" title="Correct or complete her details" method="put" url={(n) => `/donors/${n}`} onDone={donor.reload}
                    items={[{ id, label: d.tag_id, version: d.version, values: { ...d, active: d.active !== false } }]}
                    fields={[{ key: "tag_id", label: "Tag", required: true }, { key: "farm_location", label: "Farm", kind: "farm" }, { key: "breed", label: "Breed" },
                      { key: "birth_weight_epd", label: "Birth weight EPD", kind: "number", step: "0.01" }, { key: "notes", label: "Notes" }, { key: "active", label: "In use (offered on forms)", kind: "yesno", required: true }]} />}
                </Panel>
                <Panel title="Clinical notes">
                  <p className="whitespace-pre-wrap text-sm text-[var(--foreground)]">{d.notes || <span className="text-[#3F4758]">No notes recorded.</span>}</p>
                  {s?.note && <p className="mt-4 border-t border-[var(--border)] pt-3 text-xs text-[#3F4758]">{s.note}</p>}
                </Panel>
                <AnimalStatusPanel kind="donors" id={id} animal={d} canWrite={labWrite} onChanged={donor.reload} />
                <AnimalIdentity kind="donor" id={id} canLink={etWrite} />
              </div>
            ),
          },
          {
            key: "opu",
            label: "OPU history",
            count: opu.data?.length,
            content: () => (
              <Panel title="OPU sessions">
                <DataTable caption="OPU sessions for this donor" rows={opu.data} loading={opu.loading} error={opu.error} onRetry={opu.reload} columns={opuColumns(["donor"])} rowKey={(o) => o.opu_id} rowHref={(o) => paths.opu(o.opu_id)} initialSort={{ key: "date", dir: "desc" }} emptyTitle="No OPU sessions recorded" />
              </Panel>
            ),
          },
          {
            key: "embryos",
            label: "Embryos",
            count: embryos.data?.length,
            content: () => (
              <Panel title="Embryos from this donor">
                <DataTable caption="Embryos from this donor" rows={embryos.data} loading={embryos.loading} error={embryos.error} onRetry={embryos.reload} columns={embryoColumns({ sireName }, ["donor"])} rowKey={(e) => e.embryo_id} rowHref={(e) => paths.embryo(e.embryo_id)} exportName={`ovulite-embryos-donor-${d.tag_id}`} emptyTitle="No embryos recorded" />
              </Panel>
            ),
          },
          {
            key: "transfers",
            label: "Transfers",
            count: transfers.length,
            content: () => (
              <div className="space-y-5">
                <Panel>
                  <PregnancySummary results={transfers.map((t) => t.pc1_result)} />
                </Panel>
                <Panel title="Transfers of this donor's embryos">
                  <DataTable caption="Transfers of this donor's embryos" rows={all.data ? transfers : undefined} loading={all.loading} error={all.error} columns={transferColumns(maps, { hide: ["donor"] })} rowKey={(t) => t.transfer_id} rowHref={(t) => paths.transfer(t.transfer_id)} initialSort={{ key: "et_date", dir: "desc" }} emptyTitle="No transfers of this donor's embryos" />
                </Panel>
              </div>
            ),
          },
          {
            key: "timeline",
            label: "Timeline",
            content: () => (
              <Panel title="Reproductive timeline">
                {timeline.length ? <Timeline items={timeline} newestFirst /> : <p className="text-sm text-[#3F4758]">No dated events recorded.</p>}
              </Panel>
            ),
          },
        ].filter((tab) => lab || (tab.key !== "opu" && tab.key !== "embryos"))}
      />
    </div>
  );
}

function SireProfile({ id }: { id: number }) {
  const sire = useRecord<Sire>(`sire:${id}`, `/sires/${id}`);
  const labWrite = useCanEnterLab();
  const lab = useCanViewLab();
  const embryos = useFilteredList<Embryo>(lab ? `embryos:sire:${id}` : null, "/embryos/", { sire_id: id });
  const batches = useFilteredList<IVFBatch>(lab ? `ivf:sire:${id}` : null, "/ivf-batches/", { sire_id: id });
  const all = useAllTransfers();
  const { maps, donorTag } = useLinkMaps();
  const name = sire.data?.name;
  const transfers = useMemo(() => (name ? (all.data ?? []).filter((t) => t.sire_name === name) : []), [all.data, name]);

  if (sire.error) return <ErrorState message={sire.error} onRetry={sire.reload} />;
  if (!sire.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading sire" /></div>;
  const s = sire.data;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Sire" title={s.name} description={[s.breed, s.semen_type].filter(Boolean).join(" · ") || undefined} actions={<><StatusBadge tone="neutral">Sire</StatusBadge>{s.status && s.status !== "Active" && <AnimalStatusBadge status={s.status} />}</>} />
      <div className="grid gap-4 sm:grid-cols-3">
        {lab && <MetricCard label="IVF batches" value={batches.data?.length} loading={batches.loading} icon={FlaskConical} />}
        {lab && <MetricCard label="Embryos" value={embryos.data?.length} loading={embryos.loading} icon={Beaker} />}
        <MetricCard label="Transfers" value={all.data ? transfers.length : undefined} loading={all.loading} icon={HeartPulse} />
      </div>
      <SectionTabs
        label="Sire sections"
        tabs={[
          {
            key: "profile",
            label: "Profile",
            content: () => (
              <div className="grid gap-5 xl:grid-cols-2">
              <Panel title="Identity">
                <DetailList
                  items={[
                    { label: "Name", value: s.name },
                    { label: "Breed", value: s.breed },
                    { label: "Semen type", value: s.semen_type },
                    { label: "Birth weight EPD", value: s.birth_weight_epd },
                    { label: "Notes", value: s.notes },
                    { label: "Registered", value: fmtDate(s.created_at) },
                  ]}
                />
                {labWrite && <CorrectRecord name="sire" title="Correct or complete his details" method="put" url={(n) => `/sires/${n}`} onDone={sire.reload}
                  items={[{ id, label: s.name, version: s.version, values: { ...s, active: s.active !== false } }]}
                  fields={[{ key: "name", label: "Name", required: true }, { key: "breed", label: "Breed" },
                    { key: "semen_type", label: "Semen type", kind: "choice", options: ["Conventional", "Sexed", "Unknown"] }, { key: "semen_supplier", label: "Semen supplier", kind: "list", list: "semen_supplier" },
                    { key: "straw_batch", label: "Straw batch" }, { key: "birth_weight_epd", label: "Birth weight EPD", kind: "number", step: "0.01" }, { key: "notes", label: "Notes" }, { key: "active", label: "In use (offered on forms)", kind: "yesno", required: true }]} />}
              </Panel>
              <AnimalStatusPanel kind="sires" id={id} animal={s} canWrite={labWrite} onChanged={sire.reload} />
              </div>
            ),
          },
          {
            key: "batches",
            label: "IVF batches",
            count: batches.data?.length,
            content: () => (
              <Panel title="IVF batches with this sire">
                <DataTable caption="IVF batches with this sire" rows={batches.data} loading={batches.loading} error={batches.error} onRetry={batches.reload} columns={ivfColumns(["sire"])} rowKey={(b) => b.ivf_batch_id} rowHref={(b) => paths.ivfBatch(b.ivf_batch_id)} emptyTitle="No IVF batches recorded" />
              </Panel>
            ),
          },
          {
            key: "embryos",
            label: "Embryos",
            count: embryos.data?.length,
            content: () => (
              <Panel title="Embryos sired">
                <DataTable caption="Embryos sired" rows={embryos.data} loading={embryos.loading} error={embryos.error} onRetry={embryos.reload} columns={embryoColumns({ donorTag }, ["sire"])} rowKey={(e) => e.embryo_id} rowHref={(e) => paths.embryo(e.embryo_id)} exportName={`ovulite-embryos-sire-${s.name}`} emptyTitle="No embryos recorded" />
              </Panel>
            ),
          },
          {
            key: "transfers",
            label: "Transfers",
            count: transfers.length,
            content: () => (
              <div className="space-y-5">
                <Panel>
                  <PregnancySummary results={transfers.map((t) => t.pc1_result)} />
                </Panel>
                <Panel title="Transfers of embryos by this sire">
                  <DataTable caption="Transfers of embryos by this sire" rows={all.data ? transfers : undefined} loading={all.loading} error={all.error} columns={transferColumns(maps, { hide: ["sire"] })} rowKey={(t) => t.transfer_id} rowHref={(t) => paths.transfer(t.transfer_id)} initialSort={{ key: "et_date", dir: "desc" }} emptyTitle="No transfers recorded" />
                </Panel>
              </div>
            ),
          },
        ].filter((tab) => lab || (tab.key !== "batches" && tab.key !== "embryos"))}
      />
    </div>
  );
}
