import { useMemo } from "react";
import { useParams } from "react-router-dom";
import { CalendarHeart, ClipboardCheck, HeartPulse, Stethoscope } from "lucide-react";
import api from "@/lib/api";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { SectionTabs } from "@/components/common/SectionTabs";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { PregnancyBadge, StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { Timeline, type TimelineItem } from "@/components/common/Timeline";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { useAllDonors, useAllSires, useAllTransfers, useEnrollments, useRecord } from "@/lib/resources";
import type { EnrollmentSchedule, PaginatedResponse, PregnancyCheck, Recipient, RecipientEvaluation } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";
import { linkMaps, transferColumns } from "@/features/transfers/transferColumns";
import { buildCheckRows, checkColumns, type CheckRow } from "@/features/pregnancy/checks";
import { etLabel } from "@/lib/etNumber";
import { etLabelFor, useEtNumbers } from "@/lib/etNumber";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { AnimalStatusBadge, AnimalStatusPanel } from "@/features/animals/AnimalStatusPanel";
import { AnimalIdentity } from "@/features/animals/AnimalIdentity";
import { RecordEvaluation } from "./RecordEvaluation";

/** A treatment given, as logged (SRS FR4.11). */
interface TreatmentGiven { log_id: number; version?: number | null; step_name: string | null; step_date: string | null; drug_name: string | null; dosage: string | null; notes: string | null }
const QUALITY = ["Good", "Fair", "Poor"];
const ELIGIBILITY_TONE: Record<string, Tone> = { Excellent: "positive", Acceptable: "info", "Not Recommended": "warning" };

export default function RecipientDetailPage() {
  const { recipientId } = useParams();
  // ET numbers for records that carry only transfer_id; never show the id itself as the ET number.
  const etNumbers = useEtNumbers();
  const id = Number(recipientId);
  const valid = Number.isInteger(id) && id > 0;
  const recipient = useRecord<Recipient>(valid ? `recipient:${id}` : null, valid ? `/recipients/${id}` : null);
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;  // the roles that record transfers record her status
  const evaluations = useRecord<RecipientEvaluation[]>(valid ? `evaluations:${id}` : null, valid ? `/vet/recipients/${id}/evaluations` : null);
  const given = useApiQuery<TreatmentGiven[]>(valid && canWrite ? `treatments-given:${id}` : null, (signal) =>
    api.get<PaginatedResponse<TreatmentGiven>>("/protocol-logs/", { params: { recipient_id: id, page_size: 100 }, signal }).then((res) => res.data.items));
  const active = useEnrollments("Active");
  const completed = useEnrollments("Completed");
  const withdrawn = useEnrollments("Withdrawn");
  const all = useAllTransfers();
  const donors = useAllDonors();
  const sires = useAllSires();
  const maps = useMemo(() => linkMaps(donors.data, sires.data), [donors.data, sires.data]);

  // Every attempt is its own row: several transfers to one recipient are valid and never merged.
  const transfers = useMemo(() => (all.data ?? []).filter((t) => t.recipient_id === id), [all.data, id]);
  const enrolments = useMemo<EnrollmentSchedule[]>(
    () => [...(active.data ?? []), ...(completed.data ?? []), ...(withdrawn.data ?? [])].filter((e) => e.recipient_id === id),
    [active.data, completed.data, withdrawn.data, id]
  );

  const transferIds = transfers.map((t) => t.transfer_id).join(",");
  const extraChecks = useApiQuery<Record<number, PregnancyCheck[]>>(
    transferIds ? `checks:recipient:${id}:${transferIds}` : null,
    async (signal) => {
      const entries = await Promise.all(
        transfers.map((t) =>
          api.get<PregnancyCheck[]>(`/vet/transfers/${t.transfer_id}/pregnancy-checks`, { signal }).then((r) => [t.transfer_id, r.data] as const)
        )
      );
      return Object.fromEntries(entries);
    }
  );

  const checks = useMemo<CheckRow[]>(() => transfers.flatMap((t) => buildCheckRows(t, extraChecks.data?.[t.transfer_id])), [transfers, extraChecks.data]);

  const timeline = useMemo<TimelineItem[]>(() => {
    const items: TimelineItem[] = [];
    for (const e of evaluations.data ?? [])
      items.push({ id: `ev-${e.evaluation_id}`, date: e.evaluation_date, title: "Recipient evaluation", detail: [e.eligibility, e.cl_present ? `CL ${e.cl_side ?? ""} ${e.cl_diameter_mm ?? ""} mm`.trim() : null].filter(Boolean).join(" · ") || undefined, tone: "info" });
    for (const en of enrolments)
      items.push({ id: `en-${en.enrollment_id}`, date: en.start_date, title: `Started ${en.protocol_name ?? "a protocol"}`, detail: `Enrolment ${en.status.toLowerCase()} · ${en.completed_count} of ${en.total_steps} steps done`, tone: "neutral" });
    for (const t of transfers)
      items.push({ id: `et-${t.transfer_id}`, date: t.et_date, title: `Embryo transfer ${etLabel(t)}`, detail: [t.donor_tag && `Donor ${t.donor_tag}`, t.sire_name && `Sire ${t.sire_name}`, t.technician_name].filter(Boolean).join(" · ") || undefined, href: paths.transfer(t.transfer_id), tone: "neutral" });
    for (const c of checks) {
      if (!c.result && !c.date) continue;
      const r = readPregnancy(c.result);
      const tone: Tone = r.status === "pregnant" ? "positive" : r.status === "not_pregnant" ? "negative" : r.status === "lost" ? "danger" : r.status === "review" ? "warning" : "pending";
      items.push({ id: `pc-${c.key}`, date: c.date, title: `${c.label} for ${etLabel({ transfer_id: c.transferId, et_number: c.etNumber })}`, aside: <PregnancyBadge value={c.result} />, tone });
    }
    return items;
  }, [evaluations.data, enrolments, transfers, checks]);

  if (!valid) return <ErrorState title="This is not a recipient address" />;
  if (recipient.error) return <ErrorState message={recipient.error} onRetry={recipient.reload} />;
  if (!recipient.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading recipient" /></div>;
  const r = recipient.data;
  const latest = evaluations.data?.length ? [...evaluations.data].sort((a, b) => b.evaluation_date.localeCompare(a.evaluation_date))[0] : null;
  const enrolLoading = [active, completed, withdrawn].some((q) => q.loading && !q.data);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow={`Recipient${r.farm_location ? ` · ${r.farm_location}` : ""}`}
        title={<span className="font-mono">{r.tag_id}</span>}
        description={[r.cow_or_heifer, r.breed, r.age_years != null ? `${r.age_years.toFixed(1)} years` : null, r.parity != null ? `parity ${r.parity}` : null].filter(Boolean).join(" · ") || undefined}
        actions={(r.reproductive_status || (r.status && r.status !== "Active")) ? <>{r.reproductive_status && <StatusBadge tone="info">{r.reproductive_status}</StatusBadge>}{r.status && r.status !== "Active" && <AnimalStatusBadge status={r.status} />}</> : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Transfers" value={all.data ? transfers.length : undefined} loading={all.loading} icon={HeartPulse} detail="Every attempt counts separately" />
        <MetricCard label="Evaluations" value={evaluations.data?.length} loading={evaluations.loading} icon={Stethoscope} detail={latest ? `Latest ${fmtDate(latest.evaluation_date)}` : undefined} />
        <MetricCard label="Enrolments" value={enrolLoading ? undefined : enrolments.length} loading={enrolLoading} icon={CalendarHeart} detail="Active, completed and withdrawn" />
        <MetricCard label="Pregnancy checks" value={checks.filter((c) => c.result).length} icon={ClipboardCheck} detail="With a recorded result" />
      </div>

      <SectionTabs
        label="Recipient sections"
        tabs={[
          {
            key: "profile",
            label: "Profile",
            content: () => (
              <div className="grid gap-5 xl:grid-cols-2">
                <Panel title="Identity">
                  <DetailList
                    items={[
                      { label: "Tag", value: <span className="font-mono">{r.tag_id}</span> },
                      { label: "Farm", value: r.farm_location ? <FarmClientLink to={paths.farmLocation(r.farm_location)}>{r.farm_location}</FarmClientLink> : null },
                      { label: "Cow or heifer", value: r.cow_or_heifer },
                      { label: "Breed", value: r.breed },
                      { label: "Birth date", value: r.birth_date ? fmtDate(r.birth_date) : null },
                      { label: "Parity", value: r.parity },
                      { label: "Reproductive status", value: r.reproductive_status },
                      { label: "Reproductive disorders", value: r.reproductive_disorders },
                      { label: "Previous AI (before this system)", value: r.previous_ai_count },
                      { label: "Previous ET (before this system)", value: r.previous_et_count },
                    ]}
                  />
                  {canWrite && <CorrectRecord name="recipient" title="Correct or complete her details" method="put" url={(n) => `/recipients/${n}`} onDone={recipient.reload}
                    items={[{ id, label: r.tag_id, version: r.version, values: { ...r, active: r.active !== false } }]}
                    fields={[{ key: "tag_id", label: "Tag", required: true }, { key: "farm_location", label: "Farm", kind: "farm" },
                      { key: "cow_or_heifer", label: "Cow or heifer", kind: "choice", options: ["Cow", "Heifer"] }, { key: "breed", label: "Breed" },
                      { key: "birth_date", label: "Birth date", kind: "date" }, { key: "parity", label: "Parity (0 to 20)", kind: "number", min: "0", max: "20" },
                      { key: "reproductive_status", label: "Reproductive status", kind: "choice", options: ["Cycling", "Anestrus", "Pregnant", ["Open", "Open (not pregnant)"], "Culled"] },
                      { key: "previous_ai_count", label: "Previous AI (before this system)", kind: "number", min: "0", max: "50" },
                      { key: "previous_et_count", label: "Previous ET (before this system)", kind: "number", min: "0", max: "50" },
                      { key: "reproductive_disorders", label: "Reproductive disorders" }, { key: "notes", label: "Notes" }, { key: "active", label: "In use (offered on forms)", kind: "yesno", required: true }]} />}
                </Panel>
                <Panel title="Clinical notes">
                  <p className="whitespace-pre-wrap text-sm text-[var(--foreground)]">{r.notes || <span className="text-[#3F4758]">No notes recorded.</span>}</p>
                </Panel>
                <AnimalStatusPanel kind="recipients" id={id} animal={r} canWrite={canWrite} onChanged={recipient.reload} />
                {/* SRS FR2.28: a donor record is the laboratory's to make. */}
                <AnimalIdentity kind="recipient" id={id} canLink={getPermissions(user?.role).canEnterLabData} />
              </div>
            ),
          },
          {
            key: "evaluations",
            label: "Evaluations",
            count: evaluations.data?.length,
            content: () => (
              <Panel title="Recipient evaluations" description="CL, follicles, uterine tone and eligibility, as assessed before transfer.">
                {canWrite && <div className="mb-4"><RecordEvaluation recipientId={id} onSaved={evaluations.reload} /></div>}
                <DataTable
                  caption="Recipient evaluations"
                  rows={evaluations.data}
                  loading={evaluations.loading}
                  error={evaluations.error}
                  onRetry={evaluations.reload}
                  rowKey={(e) => e.evaluation_id}
                  initialSort={{ key: "date", dir: "desc" }}
                  emptyTitle="No evaluations recorded"
                  columns={[
                    { key: "date", header: "Date", value: (e) => e.evaluation_date, cell: (e) => fmtDate(e.evaluation_date) },
                    { key: "cl", header: "CL", value: (e) => (e.cl_present == null ? null : e.cl_present ? [e.cl_side, e.cl_diameter_mm != null ? `${e.cl_diameter_mm} mm` : null].filter(Boolean).join(" · ") || "Present" : "None") },
                    { key: "cl_quality", header: "CL quality", value: (e) => e.cl_quality },
                    { key: "follicles", header: "Follicles", align: "right", value: (e) => e.follicle_count },
                    { key: "tone", header: "Uterine tone", value: (e) => e.uterine_tone },
                    { key: "p4", header: "P4 (ng/mL)", align: "right", value: (e) => (e.progesterone_ng_ml != null ? Number(e.progesterone_ng_ml) : null) },
                    { key: "bcs", header: "BCS", align: "right", value: (e) => (e.body_condition_score != null ? Number(e.body_condition_score) : null) },
                    { key: "eligibility", header: "Eligibility", value: (e) => e.eligibility, cell: (e) => (e.eligibility ? <StatusBadge tone={ELIGIBILITY_TONE[e.eligibility] ?? "neutral"}>{e.eligibility}</StatusBadge> : null) },
                    { key: "by", header: "By", value: (e) => e.technician_name },
                    // The client order she was evaluated for (DEC-184).
                    { key: "order", header: "For order", value: (e) => (e as RecipientEvaluation & { order_code?: string | null }).order_code ?? null },
                    { key: "transfer", header: "Transfer", value: (e) => (e.transfer_id ? etNumbers?.get(e.transfer_id) ?? null : null), cell: (e) => (e.transfer_id ? <EntityLink to={paths.transfer(e.transfer_id)}>{etLabelFor(e.transfer_id, etNumbers)}</EntityLink> : null) },
                  ]}
                />
                {canWrite && <CorrectRecord name="evaluation" title="Correct an evaluation" url={(n) => `/vet/evaluations/${n}`} onDone={evaluations.reload}
                  items={(evaluations.data ?? []).map((e) => ({ id: e.evaluation_id, label: [fmtDate(e.evaluation_date), e.eligibility].filter(Boolean).join(" · "), version: e.version, values: e }))}
                  fields={[{ key: "evaluation_date", label: "Date", kind: "date", required: true }, { key: "eligibility", label: "Decision", kind: "choice", options: ["Excellent", "Acceptable", "Not Recommended"] },
                    { key: "cl_present", label: "CL present", kind: "yesno" }, { key: "cl_side", label: "CL side", kind: "choice", options: ["Left", "Right"] },
                    { key: "cl_diameter_mm", label: "CL size (mm)", kind: "number", min: "0", max: "60", step: "0.01" }, { key: "cl_quality", label: "CL quality", kind: "choice", options: QUALITY },
                    { key: "progesterone_ng_ml", label: "Progesterone, P4 (ng/mL)", kind: "number", min: "0", max: "100", step: "0.01" },
                    { key: "body_condition_score", label: "Body condition (1 to 5, in quarters)", kind: "number", min: "1", max: "5", step: "0.25" },
                    { key: "uterine_tone", label: "Uterine tone", kind: "choice", options: QUALITY }, { key: "follicle_count", label: "Follicles", kind: "number", min: "0", max: "100" },
                    { key: "largest_follicle_mm", label: "Largest follicle (mm)", kind: "number", min: "0", max: "60", step: "0.01" }, { key: "notes", label: "Notes" }]} />}
              </Panel>
            ),
          },
          {
            key: "treatments",
            label: "Treatments",
            count: enrolLoading ? null : enrolments.length,
            content: () => (
              <Panel title="Synchronisation enrolments" description="Each enrolment is a separate treatment cycle with its own schedule.">
                <DataTable
                  caption="Synchronisation enrolments"
                  rows={enrolLoading ? undefined : enrolments}
                  loading={enrolLoading}
                  rowKey={(e) => e.enrollment_id}
                  initialSort={{ key: "start", dir: "desc" }}
                  emptyTitle="No synchronisation enrolments recorded"
                  columns={[
                    { key: "start", header: "Started", value: (e) => e.start_date, cell: (e) => fmtDate(e.start_date) },
                    { key: "protocol", header: "Protocol", value: (e) => e.protocol_name },
                    { key: "status", header: "Status", value: (e) => e.status, cell: (e) => <StatusBadge tone={e.status === "Active" ? "info" : "neutral"}>{e.status}</StatusBadge> },
                    { key: "stage", header: "Stage", value: (e) => e.current_stage },
                    { key: "steps", header: "Steps done", align: "right", value: (e) => (e.has_schedule ? `${e.completed_count} / ${e.total_steps}` : null), cell: (e) => (e.has_schedule ? `${e.completed_count} of ${e.total_steps}` : "No step template") },
                    { key: "overdue", header: "Overdue", align: "right", value: (e) => e.overdue_count, cell: (e) => (e.overdue_count ? <StatusBadge tone="warning">{e.overdue_count}</StatusBadge> : "0") },
                    { key: "next", header: "Next step", value: (e) => e.next_step?.due_date ?? null, cell: (e) => (e.next_step ? `${e.next_step.step_name} · ${fmtDate(e.next_step.due_date)}` : null) },
                    { key: "et_due", header: "Transfer due", value: (e) => e.transfer_due_date, cell: (e) => (e.transfer_due_date ? fmtDate(e.transfer_due_date) : null) },
                  ]}
                />
                {canWrite && <CorrectRecord name="enrolment" title="Correct an enrolment" url={(n) => `/vet/enrollments/${n}`}
                  onDone={() => { active.reload(); completed.reload(); withdrawn.reload(); }}
                  items={enrolments.map((e) => ({ id: e.enrollment_id, label: `${fmtDate(e.start_date)} · ${e.protocol_name ?? "protocol not recorded"}`, version: e.version, values: e }))}
                  fields={[{ key: "start_date", label: "Started", kind: "date", required: true }, { key: "notes", label: "Notes" }]} />}
                {canWrite && <CorrectRecord name="treatment" title="Correct or void a treatment given" method="put" url={(n) => `/protocol-logs/${n}`} voidable="this treatment"
                  onDone={() => { given.reload(); active.reload(); completed.reload(); }}
                  items={(given.data ?? []).map((g) => ({ id: g.log_id, label: [g.step_date ? fmtDate(g.step_date) : "date not recorded", g.step_name, g.drug_name].filter(Boolean).join(" · "), version: g.version, values: g }))}
                  fields={[{ key: "step_date", label: "Given on", kind: "date" }, { key: "step_name", label: "Treatment" }, { key: "drug_name", label: "Drug" }, { key: "dosage", label: "Dose" }, { key: "notes", label: "Notes" }]} />}
              </Panel>
            ),
          },
          {
            key: "transfers",
            label: "Transfers",
            count: transfers.length,
            content: () => (
              <Panel title="Embryo transfer attempts">
                <DataTable caption="Embryo transfers to this recipient" rows={all.data ? transfers : undefined} loading={all.loading} error={all.error} columns={transferColumns(maps, { hide: ["recipient", "farm"] })} rowKey={(t) => t.transfer_id} rowHref={(t) => paths.transfer(t.transfer_id)} initialSort={{ key: "et_date", dir: "desc" }} emptyTitle="No transfers to this recipient" />
              </Panel>
            ),
          },
          {
            key: "pregnancy",
            label: "Pregnancy checks",
            count: checks.length,
            content: () => (
              <div className="space-y-5">
                <Panel>
                  <PregnancySummary results={transfers.map((t) => t.pc1_result)} />
                </Panel>
                <Panel title="Every check" description="Listed separately and in order; a later loss does not replace an earlier positive result.">
                  <DataTable caption="Pregnancy checks" rows={checks} loading={extraChecks.loading && !extraChecks.data} error={extraChecks.error} columns={checkColumns()} rowKey={(c) => c.key} rowHref={(c) => paths.pregnancy(c.transferId)} initialSort={{ key: "date", dir: "asc" }} emptyTitle="No pregnancy checks recorded" />
                </Panel>
              </div>
            ),
          },
          {
            key: "timeline",
            label: "Timeline",
            content: () => <Panel title="Reproductive timeline">{timeline.length ? <Timeline items={timeline} newestFirst /> : <p className="text-sm text-[#3F4758]">No dated events recorded.</p>}</Panel>,
          },
        ]}
      />
    </div>
  );
}
