import { useMemo } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Dna, FlaskConical, Plus, TestTubes } from "lucide-react";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { SectionTabs } from "@/components/common/SectionTabs";
import { TimingFlags } from "@/components/common/TimingFlags";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtFraction, inDateRange } from "@/lib/format";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { getPermissions } from "@/lib/roleRoutes";
import { orderLineHref, useAllOpuSessions, useFilteredList, useRecord, type OrderLinked } from "@/lib/resources";
import api from "@/lib/api";
import { invalidateQueries, useApiQuery } from "@/lib/useApiQuery";
import type { IVFBatch, LabBoardResponse, OocyteGradeSummary, OPUSession } from "@/lib/types";
import { ivfColumns, opuColumns } from "@/features/lab/labColumns";

const newButton = (
  <Link to="/opu/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">
    <Plus className="h-4 w-4" aria-hidden /> New OPU session
  </Link>
);

/** Sums a count over sessions that recorded it, and says how many did. */
function recorded(rows: OPUSession[], key: "total_follicles" | "oocytes_recovered" | "viable_oocytes") {
  const with_ = rows.filter((r) => r[key] != null);
  return { sum: with_.reduce((n, r) => n + (r[key] ?? 0), 0), n: with_.length };
}

export function OpuListPage() {
  const { user } = useAuth();
  // DEC-178: the veterinarian records the OPU; the laboratory's board is the laboratory's.
  const canWrite = getPermissions(user?.role).canRecordOPU;
  const lab = getPermissions(user?.role).canViewLab;
  const { farm, dateFrom, dateTo } = useWorkspace();
  const q = useAllOpuSessions();
  const rows = useMemo(
    () => (q.data ?? []).filter((o) => (!farm || o.farm_location === farm) && inDateRange(o.opu_date, dateFrom, dateTo)),
    [q.data, farm, dateFrom, dateTo]
  );
  const recovered = recorded(rows, "oocytes_recovered");
  const both = rows.filter((r) => r.total_follicles != null && r.oocytes_recovered != null);
  const recoveryRate = both.length ? both.reduce((n, r) => n + r.oocytes_recovered!, 0) / both.reduce((n, r) => n + r.total_follicles!, 0) : null;
  const loading = q.loading && !q.data;
  // Today's sessions, donors and oocytes, as the laboratory's board counts them on the server's date. They moved here
  // from the laboratory's home (CHANGES_WANTED #38, DEC-167).
  const board = useApiQuery<LabBoardResponse>(lab ? "lab:board" : null, (signal) => api.get<LabBoardResponse>("/lab/board", { signal }).then((r) => r.data));
  const today = ["opu_sessions_today", "donors_today", "oocytes_today"].map((key) => board.data?.counts.find((c) => c.key === key));

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical & laboratory"
        title="OPU Sessions"
        description="One row per ovum pick-up session. Oocyte numbers are session totals; they are never split into individual oocyte records."
        scope={{ farm: true, dates: true }}
        actions={canWrite ? newButton : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-3" data-opu-today>
        {today.map((c, i) => (
          <MetricCard
            key={i}
            label={["OPU sessions today", "Donors aspirated today", "Oocytes collected today"][i]}
            value={board.loading && !board.data ? undefined : c ? c.count : null}
            loading={board.loading && !board.data}
            icon={[Dna, Dna, TestTubes][i]}
            detail={board.data ? `On ${fmtDate(board.data.as_of)}` : board.error ? "Could not be loaded" : undefined}
            definition={c?.basis}
          />
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="Sessions" value={loading ? undefined : rows.length} loading={loading} icon={Dna} />
        <MetricCard
          label="Oocytes recovered"
          value={loading ? undefined : recovered.n ? recovered.sum : null}
          loading={loading}
          icon={TestTubes}
          detail={loading ? undefined : `Recorded in ${recovered.n} of ${rows.length} sessions`}
        />
        <MetricCard
          label="Recovery rate"
          value={loading ? undefined : recoveryRate != null ? fmtFraction(recoveryRate) : null}
          loading={loading}
          icon={FlaskConical}
          detail={loading ? undefined : `Over the ${both.length} sessions that recorded both follicles and oocytes`}
          definition="Oocytes recovered ÷ follicles aspirated, pooled over sessions that recorded both counts."
        />
      </div>
      <Panel>
        <DataTable
          caption="OPU sessions"
          rows={loading ? undefined : rows}
          columns={opuColumns()}
          rowKey={(o) => o.opu_id}
          rowHref={(o) => paths.opu(o.opu_id)}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          exportName="ovulite-opu-sessions"
          initialSort={{ key: "date", dir: "desc" }}
          searchPlaceholder="Search donor, farm or operator"
          emptyTitle="No OPU sessions recorded"
          emptyDescription={canWrite ? "Record a session with New OPU session." : undefined}
        />
      </Panel>
    </div>
  );
}

export function OpuDetailPage() {
  const { opuId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const id = Number(opuId);
  const valid = Number.isInteger(id) && id > 0;
  // DEC-178: the veterinarian and the administrator correct the session; the oocytes' processing and the IVF batches
  // are the laboratory's, read only by those who read the laboratory.
  const lab = getPermissions(user?.role).canViewLab;
  const canCorrect = getPermissions(user?.role).canRecordOPU;
  const opu = useRecord<OPUSession>(valid ? `opu:${id}` : null, valid ? `/opu-sessions/${id}` : null);
  const processing = useRecord<OocyteGradeSummary>(valid && lab ? `opu-processing:${id}` : null, valid && lab ? `/lab/opu-sessions/${id}/processing` : null);
  const batches = useFilteredList<IVFBatch>(valid && lab ? `ivf:opu:${id}` : null, "/ivf-batches/", { opu_id: id });
  const donorId = opu.data?.donor_id ?? null;
  const donorSessions = useFilteredList<OPUSession>(donorId ? `opu:donor:${donorId}` : null, "/opu-sessions/", { donor_id: donorId });

  if (!valid) return <ErrorState title="This is not an OPU session address" />;
  if (opu.error) return <ErrorState message={opu.error} onRetry={opu.reload} />;
  if (!opu.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading OPU session" /></div>;
  const o = opu.data;
  const p = processing.data;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="OPU session"
        title={
          <>
            {fmtDate(o.opu_date)} · <span className="font-mono">{o.donor_tag ?? `Donor #${o.donor_id}`}</span>
          </>
        }
        description={[o.farm_location, o.technician_name && `Operator ${o.technician_name}`].filter(Boolean).join(" · ") || undefined}
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Follicles aspirated" value={o.total_follicles} />
        <MetricCard label="Oocytes recovered" value={o.oocytes_recovered} detail={o.recovery_rate != null ? `${fmtFraction(o.recovery_rate)} of follicles` : undefined} />
        <MetricCard label="Viable oocytes" value={o.viable_oocytes} />
        {lab && <MetricCard label="IVF batches" value={batches.data?.length} loading={batches.loading} icon={FlaskConical} />}
      </div>
      {canCorrect && (
        <CorrectRecord name="OPU session" title="Correct the session (its day may change)" method="put" url={(n) => `/opu-sessions/${n}`}
          onDone={(voided) => { if (voided) { invalidateQueries("list:list:opu"); navigate("/opu"); } else opu.reload(); }} voidable="the OPU session"
          items={[{ id: o.opu_id, label: `OPU of ${fmtDate(o.opu_date)}`, version: o.version, values: o }]}
          fields={[{ key: "opu_date", label: "OPU day", kind: "date", required: true }, { key: "farm_location", label: "Farm", kind: "farm" },
            { key: "total_follicles", label: "Follicles aspirated", kind: "number" }, { key: "oocytes_recovered", label: "Oocytes recovered", kind: "number" },
            { key: "viable_oocytes", label: "Viable oocytes", kind: "number" }, { key: "notes", label: "Notes" }]} />
      )}
      <SectionTabs
        label="OPU session sections"
        tabs={[
          {
            key: "collection",
            label: "Collection",
            content: () => (
              <Panel title="Session">
                <DetailList
                  items={[
                    {
                      label: o.pooled ? "Donors (pooled)" : "Donor",
                      value: o.pooled
                        ? <span className="flex flex-wrap gap-x-2">{(o.donors ?? []).map((d) => (
                            <span key={d.donor_id}>
                              <EntityLink mono to={paths.donor(d.donor_id)}>{d.tag_id ?? `Donor #${d.donor_id}`}</EntityLink>
                              {d.order_label && <span className="text-xs text-[#3F4758]"> (for {d.order_label})</span>}
                            </span>
                          ))}</span>
                        : o.donor_id != null ? <EntityLink mono to={paths.donor(o.donor_id)}>{o.donor_tag ?? `Donor #${o.donor_id}`}</EntityLink> : null,
                    },
                    { label: "Date", value: fmtDate(o.opu_date) },
                    { label: "Operator", value: o.technician_name },
                    { label: "Farm", value: o.farm_location ? <FarmClientLink to={paths.farmLocation(o.farm_location)}>{o.farm_location}</FarmClientLink> : null },
                    { label: "Client order", value: orderLineHref(o as OrderLinked) ? <EntityLink to={orderLineHref(o as OrderLinked)!}>{(o as OrderLinked).order_label}</EntityLink> : null },
                    { label: "Follicles aspirated", value: o.total_follicles },
                    { label: "Oocytes recovered", value: o.oocytes_recovered },
                    { label: "Viable oocytes", value: o.viable_oocytes },
                    { label: "Notes", value: o.notes },
                  ]}
                />
              </Panel>
            ),
          },
          ...(!lab ? [] : [{
            key: "oocytes",
            label: "Oocytes & IVM",
            count: p?.ivm_batches.length,
            content: () => (
              <div className="space-y-5">
                <Panel title="Oocyte grades" description="A partial tally is allowed; ungraded oocytes are shown, not assumed.">
                  {processing.error ? (
                    <ErrorState compact message={processing.error} onRetry={processing.reload} />
                  ) : !p ? (
                    <LoadingSkeleton rows={2} />
                  ) : (
                    <DetailList
                      columns={3}
                      items={[
                        { label: "Grade A", value: p.grade_a_oocytes },
                        { label: "Grade B", value: p.grade_b_oocytes },
                        { label: "Grade C", value: p.grade_c_oocytes },
                        { label: "Degenerated", value: p.degenerated_oocytes },
                        { label: "Graded", value: p.graded_total },
                        { label: "Not graded", value: p.ungraded },
                      ]}
                    />
                  )}
                </Panel>
                <Panel title="IVM batches">
                  <DataTable
                    caption="IVM batches"
                    rows={p?.ivm_batches}
                    loading={processing.loading}
                    rowKey={(b) => b.ivm_batch_id}
                    searchable={false}
                    emptyTitle="No IVM batch recorded for this session"
                    columns={[
                      { key: "date", header: "IVM date", value: (b) => b.ivm_date, cell: (b) => fmtDate(b.ivm_date) },
                      { key: "medium", header: "Medium", value: (b) => [b.medium, b.medium_lot && `lot ${b.medium_lot}`].filter(Boolean).join(" · ") || null },
                      { key: "in", header: "Oocytes in", align: "right", value: (b) => b.oocytes_in },
                      { key: "out", header: "Mature out", align: "right", value: (b) => b.mature_oocytes_out },
                      // SRS FR3.14: an incubation outside its usual range is shown with its flag, never refused.
                      { key: "hours", header: "Hours", value: (b) => b.incubation_hours, className: "whitespace-normal",
                        cell: (b) => (<>{b.incubation_hours ?? "—"}<TimingFlags flags={b.timing_flags} className="mt-1 max-w-xs" /></>) },
                      { key: "rate", header: "Maturation", align: "right", value: (b) => b.maturation_rate_pct, cell: (b) => (b.maturation_rate_pct != null ? `${b.maturation_rate_pct.toFixed(1)}%` : null) },
                      { key: "by", header: "Embryologist", value: (b) => b.embryologist_name },
                    ]}
                  />
                </Panel>
              </div>
            ),
          },
          {
            key: "batches",
            label: "IVF batches",
            count: batches.data?.length,
            content: () => (
              <Panel title="IVF batches from this session">
                <DataTable caption="IVF batches from this session" rows={batches.data} loading={batches.loading} error={batches.error} onRetry={batches.reload} columns={ivfColumns(["opu"])} rowKey={(b) => b.ivf_batch_id} rowHref={(b) => paths.ivfBatch(b.ivf_batch_id)} emptyTitle="No IVF batch made from this session" />
              </Panel>
            ),
          }]),
          {
            key: "donor",
            label: "Donor's sessions",
            count: donorSessions.data?.length,
            content: () => (
              <Panel title={`Every OPU session of ${o.donor_tag ?? "this donor"}`}>
                <DataTable caption="Donor's OPU sessions" rows={donorSessions.data} loading={donorSessions.loading} columns={opuColumns(["donor"])} rowKey={(s) => s.opu_id} rowHref={(s) => paths.opu(s.opu_id)} initialSort={{ key: "date", dir: "desc" }} />
              </Panel>
            ),
          },
        ]}
      />
    </div>
  );
}
