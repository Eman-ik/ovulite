import { useMemo } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Pencil, Printer, Sparkles, Stethoscope } from "lucide-react";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { DataTable } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { PregnancyBadge, StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { Timeline, type TimelineItem } from "@/components/common/Timeline";
import { useAuth } from "@/contexts/auth";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllDonors, useAllSires, useRecord } from "@/lib/resources";
import type { ETTransferDetail, TransferOutcomeChain } from "@/lib/types";
import { buildCheckRows, checkColumns, daysBetween, type CheckRow } from "@/features/pregnancy/checks";
import { etLabel } from "@/lib/etNumber";
import { invalidateQueries } from "@/lib/useApiQuery";
import { ReportedFigures } from "./ReportedFigures";
import { TransferCalving } from "./TransferCalving";

/**
 * One transfer with its embryo, recipient, staff, every pregnancy check and
 * its history. Built on /cases/{id}, which serves every stored transfer; the
 * fuller /transfers/{id} record is added when the server returns it. Older
 * servers refused rows that broke an entry rule; current ones return them with
 * data_issues, which the page lists. Open questions from an import
 * (case_metadata review flags) are shown as recorded, never as resolved.
 */

interface CaseDetail {
  transfer_id: string;
  et_number?: number | null;
  case_date: string;
  outcome: string;
  donor: { tag_id: string | null; breed: string | null; birth_weight_epd: number | null };
  sire: { name: string | null; breed: string | null; semen_type: string | null };
  recipient: { tag_id: string | null; farm_location: string | null; cow_or_heifer: string | null };
  embryo_stage: number | null;
  embryo_grade: string | null;
  cl_size_mm: number | null;
  fresh_or_frozen: string | null;
  protocol_name: string | null;
  technician_name: string | null;
  pregnancy_prediction: { experimental?: boolean | null; evaluation_note?: string | null; probability: number; confidence_lower: number | null; confidence_upper: number | null; risk_band: string | null; model_version: string | null } | null;
  qc_flags: string[];
  actual_result: string | null;
  ultrasound_date: string | null;
  follow_up_notes: string | null;
}

type History = { total: number; items: { transfer_id: number; et_number?: number | null; date: string; outcome: string | null; checkpoint_date: string | null }[] };
/** One event of the case's history (SRS FR2.5): from the records, an undated one last with no date given to it. */
interface CaseEvent { kind: string; date: string | null; label: string; detail: string | null; record_id: number; tone: Tone }
/** A review flag on this case with its state (migration 032). */
interface CaseFlag {
  flag_id: number; kind: string; kind_text: string; detail: string | null; status: "Open" | "Answered" | "Closed";
  answer: string | null; action_taken: string | null; not_an_issue: boolean;
}
interface CaseTimelineResponse {
  events?: CaseEvent[];
  review_flags?: CaseFlag[];
  recipient_history: History;
  donor_history: History;
  provenance: { source_type: string | null; filename: string | null; source_row: number | null; reference: string | null; imported_by: string | null } | null;
  audit: { action: string; actor: string | null; timestamp: string; details: unknown }[];
  /** Recorded values changed with a reason (SRS FR2.46, migration 027): the transfer, its checks, calving, predictions. */
  corrections?: {
    correction_id: number; record_type: string; field: string; old_value: string | null; new_value: string | null;
    reason: string; corrected_by: string | null; corrected_at: string;
  }[];
  limitations: string;
  canonical_record: Record<string, unknown> | null;
}

export default function TransferDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const tid = Number(id);
  const valid = Number.isInteger(tid) && tid > 0;
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;
  // SRS FR5.6: the estimate is offered from the transfer, pre-filled from it, and stored against it (FR5.5).
  const canEstimate = getPermissions(user?.role).canRunPredictions;
  const caseQ = useRecord<CaseDetail>(valid ? `case:${tid}` : null, valid ? `/cases/${tid}` : null);
  const full = useRecord<ETTransferDetail>(valid ? `transfer:${tid}` : null, valid ? `/transfers/${tid}` : null);
  const chain = useRecord<TransferOutcomeChain>(valid ? `outcome-chain:${tid}` : null, valid ? `/vet/transfers/${tid}/outcome-chain` : null);
  const timeline = useRecord<CaseTimelineResponse>(valid ? `case-timeline:${tid}` : null, valid ? `/case-timeline/${tid}/timeline` : null);
  const donors = useAllDonors();
  const sires = useAllSires();

  const c = caseQ.data;
  const t = full.data;
  const checks = useMemo<CheckRow[]>(() => {
    if (t) return buildCheckRows(t, chain.data?.checks);
    if (!c) return [];
    // Without the full record, PC1 comes from the case view, unless the check log already holds it (DEC-107 step 16).
    const logged = chain.data?.checks ?? [];
    const inLog = Boolean(c.ultrasound_date) && logged.some((k) => k.check_date === c.ultrasound_date && k.result === c.actual_result);
    return [
      ...(inLog ? [] : [{ key: `${tid}-pc1`, transferId: tid, etNumber: c.et_number ?? null, etDate: c.case_date, label: "PC1", date: c.ultrasound_date, daysAfterEt: daysBetween(c.case_date, c.ultrasound_date), result: c.actual_result, method: null, technician: null, notes: c.follow_up_notes, source: "Case record" }]),
      ...buildCheckRows({ transfer_id: tid, et_number: c.et_number ?? null, et_date: c.case_date, pc1_result: null } as ETTransferDetail, logged).filter((r) => r.label !== "PC1"),
    ];
  }, [t, c, chain.data, tid]);

  if (!valid) return <ErrorState title="This is not a transfer address" />;
  if (caseQ.error) return <ErrorState message={caseQ.error} onRetry={caseQ.reload} />;
  if (!c) return <div className="dash-card"><LoadingSkeleton rows={10} label="Loading transfer" /></div>;

  const donorId = c.donor.tag_id ? donors.data?.find((d) => d.tag_id === c.donor.tag_id)?.donor_id : undefined;
  const sireId = c.sire.name ? sires.data?.find((s) => s.name === c.sire.name)?.sire_id : undefined;
  const pc1 = t ? t.pc1_result : c.actual_result;
  const lost = checks.some((r) => readPregnancy(r.result).status === "lost");
  const everPositive = checks.some((r) => readPregnancy(r.result).status === "pregnant");
  // SRS FR4.24 (Phase 4d): pregnant at one check and open at a later one, worked out by the server from the checks.
  const lostBetween = (timeline.data?.events ?? []).some((e) => e.kind === "loss_between_checks");
  // Review flags from their records (migration 032): open and answered ones still need the vet team or an administrator.
  const flags = timeline.data?.review_flags ?? [];
  const openFlags = flags.filter((f) => f.status !== "Closed");
  const canViewLab = getPermissions(user?.role).canViewLab;
  const history: TimelineItem[] = (timeline.data?.events ?? []).map((e, i) => ({
    id: `${e.kind}-${e.record_id}-${i}`,
    date: e.date,
    title: e.label,
    detail: e.detail ?? undefined,
    tone: e.tone,
    // Laboratory records open only for roles that read the laboratory (veterinarians do no lab work, DEC-82).
    href: !canViewLab ? undefined : e.kind === "opu" ? paths.opu(e.record_id) : e.kind === "ivf" ? paths.ivfBatch(e.record_id) : undefined,
  }));
  const dataIssues = t?.data_issues ?? [];
  const timingFlags = t?.timing_flags ?? [];
  const fieldWarnings = t?.field_warnings ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow={`Embryo transfer ${etLabel({ transfer_id: c.transfer_id, et_number: t?.et_number ?? c.et_number })}`}
        title={fmtDate(c.case_date)}
        description={[c.recipient.farm_location, c.technician_name && `ET by ${c.technician_name}`].filter(Boolean).join(" · ") || undefined}
        actions={
          <>
            <PregnancyBadge value={pc1} />
            {lostBetween ? <StatusBadge tone="danger">Pregnancy lost between checks</StatusBadge>
              : lost && everPositive && <StatusBadge tone="danger">Later loss recorded</StatusBadge>}
            {openFlags.length > 0 && <StatusBadge tone="warning">{openFlags.length === 1 ? "1 open question" : `${openFlags.length} open questions`}</StatusBadge>}
            {canWrite && !full.error && (
              <Link to={paths.transferEdit(c.transfer_id)} className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
                <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit
              </Link>
            )}
            {canWrite && (
              <Link to={`/pregnancy/diagnosis?transfer=${c.transfer_id}`} className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
                <Stethoscope className="h-3.5 w-3.5" aria-hidden /> Record a check
              </Link>
            )}
            {canEstimate && (
              <Link to={`/ai/pregnancy-prediction?transfer=${c.transfer_id}`} className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
                <Sparkles className="h-3.5 w-3.5" aria-hidden /> Estimate pregnancy chance
              </Link>
            )}
            <button type="button" onClick={() => window.print()} className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
              <Printer className="h-3.5 w-3.5" aria-hidden /> Print
            </button>
          </>
        }
      />

      {full.error && (
        <p role="status" className="flex items-start gap-2 rounded-2xl border border-[#e8d3a0] bg-[#fbf3e0] px-4 py-3 text-sm text-[#5c440d]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
          The full transfer record could not be loaded. Fields shown come from the case view, and some (CL side, PC2, assistant, client) are unavailable here.
        </p>
      )}

      {dataIssues.length > 0 && (
        <div role="status" className="flex items-start gap-2 rounded-2xl border border-[#e8d3a0] bg-[#fbf3e0] px-4 py-3 text-sm text-[#5c440d]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
          <div>
            <p>This stored record breaks {dataIssues.length === 1 ? "an entry rule" : `${dataIssues.length} entry rules`}. The values are shown as recorded; editing will ask for them to be corrected.</p>
            <ul className="mt-1 list-disc pl-5">
              {dataIssues.map((issue) => <li key={issue}>{issue}</li>)}
            </ul>
          </div>
        </div>
      )}

      {timingFlags.length > 0 && (
        <div role="status" data-flag="transfer-timing" className="flex items-start gap-2 rounded-2xl border border-[#e8d3a0] bg-[#fbf3e0] px-4 py-3 text-sm text-[#5c440d]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
          <div>
            <p>The timing of this record cannot be right (SRS FR3.14). It is kept as entered; correct the record that is wrong.</p>
            <ul className="mt-1 list-disc pl-5">
              {timingFlags.map((flag) => <li key={flag}>{flag}</li>)}
            </ul>
          </div>
        </div>
      )}

      {fieldWarnings.length > 0 && (
        <div role="status" data-flag="transfer-field" className="flex items-start gap-2 rounded-2xl border border-[#e8d3a0] bg-[#fbf3e0] px-4 py-3 text-sm text-[#5c440d]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
          <div>
            <p>What is recorded on this transfer disagrees with itself. It is kept as entered; check the record.</p>
            <ul className="mt-1 list-disc pl-5">
              {fieldWarnings.map((w) => <li key={w}>{w}</li>)}
            </ul>
          </div>
        </div>
      )}

      {flags.length > 0 && (
        <Panel
          title={`Open questions (${openFlags.length} open of ${flags.length})`}
          description="The source records disagree or are unclear here. The record keeps the values as written; each question is answered by the vet team and closed by an administrator, never automatically."
        >
          <ul className="space-y-3">
            {flags.map((flag) => (
              <li key={flag.flag_id} className="flex gap-2 text-sm text-[var(--foreground)]" data-flag-status={flag.status}>
                <AlertTriangle className={`mt-0.5 h-4 w-4 shrink-0 ${flag.status === "Closed" ? "text-[#94A9BE]" : "text-[#7a5a12]"}`} aria-hidden />
                <div>
                  <p className="font-medium">{flag.kind_text} <StatusBadge tone={flag.status === "Closed" ? "neutral" : "warning"}>{flag.status}</StatusBadge></p>
                  {flag.detail && <p>{flag.detail}</p>}
                  {flag.answer && <p className="text-xs text-[#3F4758]">Vet team's answer: {flag.answer}</p>}
                  {flag.action_taken && <p className="text-xs text-[#3F4758]">{flag.not_an_issue ? "Closed as not an issue: " : "Action taken: "}{flag.action_taken}</p>}
                </div>
              </li>
            ))}
          </ul>
          {canWrite && openFlags.length > 0 && (
            <Link to="/data/review-flags" className="mt-3 inline-block text-sm font-semibold text-[var(--foreground)] underline underline-offset-4">Answer or close them in the review queue</Link>
          )}
        </Panel>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        <Panel title="Procedure">
          <DetailList
            columns={1}
            items={[
              { label: "Date", value: fmtDate(c.case_date) },
              { label: "ET technician", value: c.technician_name },
              { label: "Assistant", value: t?.assistant_name },
              // SRS FR4.3 (migration 047): shown when recorded; none of the imported transfers has them.
              ...([["Side transferred to", t?.transfer_side], ["Location", t?.transfer_location],
                   ["Difficulty", t?.transfer_difficulty], ["Notes", t?.notes]] as const)
                .filter(([, value]) => value).map(([label, value]) => ({ label, value })),
              { label: "Protocol", value: c.protocol_name },
              { label: "Heat observed", value: t?.heat_observed == null ? null : t.heat_observed ? `Yes${t.heat_day != null ? `, day ${t.heat_day}` : ""}` : "No" },
              { label: "CL", value: [t?.cl_side, c.cl_size_mm != null ? `${c.cl_size_mm} mm` : null].filter(Boolean).join(" · ") },
              { label: "Body condition score", value: t?.bc_score != null ? Number(t.bc_score) : null },
              // SRS FR2.52: a transfer whose client is unknown says so.
              { label: "Client", value: t?.client_id != null ? <FarmClientLink to={paths.client(t.client_id)}>{t.client_name ?? `Client #${t.client_id}`}</FarmClientLink> : t ? <span data-client-not-recorded>Client not recorded</span> : null },
              { label: "Customer (as recorded)", value: t?.customer_id ?? null },
              // FR4.18: only shown when the recipient had been evaluated Not Recommended and the transfer went ahead.
              ...(t?.eligibility_override_reason
                ? [{ label: "Eligibility override", value: <span data-note="override">Evaluated Not Recommended; went ahead because: {t.eligibility_override_reason}</span> }]
                : []),
            ]}
          />
        </Panel>
        <Panel title="Embryo">
          <DetailList
            columns={1}
            items={[
              { label: "Embryo", value: t?.embryo_id ? <EmbryoLink id={t.embryo_id}>#{t.embryo_id}</EmbryoLink> : null },
              { label: "Stage", value: c.embryo_stage },
              { label: "Grade", value: c.embryo_grade },
              { label: "Fresh or frozen", value: c.fresh_or_frozen },
              { label: "Donor", value: <EntityLink mono to={donorId ? paths.donor(donorId) : null}>{c.donor.tag_id}</EntityLink> },
              { label: "Donor breed", value: c.donor.breed },
              { label: "Sire", value: <EntityLink to={sireId ? paths.sire(sireId) : null}>{c.sire.name}</EntityLink> },
              { label: "Semen", value: c.sire.semen_type },
            ]}
          />
        </Panel>
        <Panel title="Recipient">
          <DetailList
            columns={1}
            items={[
              { label: "Tag", value: <EntityLink mono to={t?.recipient_id ? paths.recipient(t.recipient_id) : null}>{c.recipient.tag_id}</EntityLink> },
              { label: "Farm", value: c.recipient.farm_location ? <FarmClientLink to={paths.farmLocation(c.recipient.farm_location)}>{c.recipient.farm_location}</FarmClientLink> : null },
              { label: "Cow or heifer", value: c.recipient.cow_or_heifer },
              { label: "Earlier transfers to this recipient", value: timeline.data ? timeline.data.recipient_history.total : null },
            ]}
          />
        </Panel>
      </div>

      <Panel title="Pregnancy follow-up" description="Every check, in order. A later loss is listed beside an earlier positive result, never in place of it.">
        <DataTable caption="Pregnancy checks" rows={checks} loading={chain.loading && !chain.data} columns={checkColumns(["transfer"])} rowKey={(r) => r.key} searchable={false} initialSort={{ key: "date", dir: "asc" }} emptyTitle="No pregnancy check recorded" />
        {chain.data && (
          <TransferCalving transferId={tid} calving={chain.data.calving} canWrite={canWrite && everPositive}
            onSaved={() => { chain.reload(); timeline.reload(); }} />
        )}
        {canWrite && <CorrectRecord name="check" title="Correct or void a check" url={(n) => `/vet/pregnancy-checks/${n}`} voidable="this check"
          onDone={() => { chain.reload(); caseQ.reload(); full.reload(); timeline.reload(); }}
          items={(chain.data?.checks ?? []).map((k) => ({ id: k.check_id, label: `${fmtDate(k.check_date)} · ${k.result}`, version: k.version, values: k }))}
          fields={[{ key: "check_date", label: "Date", kind: "date", required: true }, { key: "result", label: "Result", kind: "choice", options: ["Pregnant", ["Open", "Open (not pregnant)"], "Recheck", "Lost"], required: true },
            { key: "method", label: "Method", kind: "choice", options: ["Ultrasound", "Rectal Palpation", "Blood Test (PAG)", "Blood Test (P4)"] }, { key: "notes", label: "Notes" }]} />}
        {canWrite && chain.data?.calving && <CorrectRecord name="calving" title="Correct the calving or loss" url={(n) => `/vet/calving/${n}`}
          onDone={() => { chain.reload(); timeline.reload(); }}
          items={[{ id: chain.data.calving.calving_id, label: chain.data.calving.outcome, version: chain.data.calving.version, values: chain.data.calving }]}
          fields={[{ key: "outcome", label: "Outcome", kind: "choice", options: [["Live Birth", "Live birth"], "Stillbirth", ["Abortion", "Pregnancy lost (abortion)"]], required: true },
            { key: "calving_date", label: "Date", kind: "date" }, { key: "recorded_as", label: "As written" },
            { key: "calf_count", label: "Calves", kind: "number", min: "1", max: "2" }, { key: "calf_sex", label: "Calf's sex", kind: "choice", options: ["Female", "Male", "Unknown"] },
            { key: "calf_weight_kg", label: "Birth weight (kg)", kind: "number", min: "0", max: "120", step: "0.01" }, { key: "assisted", label: "Difficult birth", kind: "yesno" },
            { key: "second_calf_outcome", label: "Second calf", kind: "choice", options: [["Live Birth", "Live birth"], "Stillbirth"] },
            { key: "second_calf_sex", label: "Second calf's sex", kind: "choice", options: ["Female", "Male", "Unknown"] },
            { key: "second_calf_weight_kg", label: "Second calf's weight (kg)", kind: "number", min: "0", max: "120", step: "0.01" }, { key: "notes", label: "Notes" }]} />}
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Pregnancy prediction" description="Decision support only. A qualified professional makes the clinical decision.">
          {c.pregnancy_prediction ? (
            <DetailList
              items={[
                {
                  label: c.pregnancy_prediction.experimental === false ? "Predicted probability" : "Predicted probability (experimental)",
                  value: `${(c.pregnancy_prediction.probability * 100).toFixed(0)}%`,
                },
                {
                  label: "Interval",
                  value:
                    c.pregnancy_prediction.confidence_lower != null && c.pregnancy_prediction.confidence_upper != null
                      ? `${(c.pregnancy_prediction.confidence_lower * 100).toFixed(0)}–${(c.pregnancy_prediction.confidence_upper * 100).toFixed(0)}%`
                      : "Not quantified",
                },
                { label: "Band", value: c.pregnancy_prediction.risk_band },
                { label: "Model version", value: c.pregnancy_prediction.model_version },
              ]}
            />
          ) : null}
          {c.pregnancy_prediction?.evaluation_note ? (
            <p data-ai="case-verdict" className={`mt-3 text-xs ${c.pregnancy_prediction.experimental === false ? "text-[#3F4758]" : "font-medium text-[#9d3730]"}`}>{c.pregnancy_prediction.evaluation_note}</p>
          ) : null}
          {!c.pregnancy_prediction && (
            <p className="text-sm text-[#3F4758]">No prediction was made for this transfer. None is generated after the fact.</p>
          )}
        </Panel>
        <Panel title="Quality flags">
          {c.qc_flags.length ? (
            <ul className="space-y-1.5">
              {c.qc_flags.map((f) => (
                <li key={f} className="flex gap-2 text-sm text-[var(--foreground)]">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden /> {f}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[#3F4758]">No quality flags on this record.</p>
          )}
        </Panel>
      </div>

      {history.length > 0 && (
        <Panel title="Case history" description="Every recorded step of this case, in order: the laboratory, the embryo bank, the transfer, each check and the outcome. A step with no date recorded is listed last; nothing is estimated.">
          <div aria-label="Case history"><Timeline items={history} /></div>
        </Panel>
      )}

      {t && <ReportedFigures transferId={t.transfer_id} />}

      {timeline.data && (
        <div className="grid gap-5 xl:grid-cols-2">
          {(
            [
              ["Recipient's earlier transfers", timeline.data.recipient_history],
              ["Donor's earlier transfers", timeline.data.donor_history],
            ] as const
          ).map(([title, h]) => (
            <Panel key={title} title={`${title} (${h.total})`}>
              {h.items.length ? (
                <ul className="space-y-1.5 text-sm">
                  {h.items.slice(0, 12).map((row) => (
                    <li key={row.transfer_id} className="flex flex-wrap items-center gap-2">
                      <EntityLink to={paths.transfer(row.transfer_id)}>{etLabel(row)}</EntityLink>
                      <span className="text-[#3F4758]">{fmtDate(row.date)}</span>
                      <PregnancyBadge value={row.outcome} showRecorded={false} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-[#3F4758]">None recorded before this transfer.</p>
              )}
            </Panel>
          ))}
        </div>
      )}

      <details className="dash-card">
        <summary className="cursor-pointer text-sm font-semibold text-[var(--foreground)]">Source and audit trail</summary>
        <div className="mt-4 space-y-4 text-sm">
          {timeline.data?.provenance ? (
            <DetailList
              items={[
                { label: "Source", value: timeline.data.provenance.source_type },
                { label: "File", value: timeline.data.provenance.filename },
                { label: "Row", value: timeline.data.provenance.source_row },
                { label: "Imported by", value: timeline.data.provenance.imported_by },
              ]}
            />
          ) : (
            <p className="text-[#3F4758]">No import provenance is recorded for this transfer.</p>
          )}
          {timeline.data?.audit.length ? (
            <ul className="space-y-1">
              {timeline.data.audit.map((a, i) => (
                <li key={i} className="text-[var(--foreground)]">
                  {fmtDateTime(a.timestamp)} · {a.action} · {a.actor ?? "unknown"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[#3F4758]">No changes recorded since auditing began.</p>
          )}
          {timeline.data?.corrections?.length ? (
            <ul className="space-y-1" aria-label="Corrections">
              {timeline.data.corrections.map((c) => (
                <li key={c.correction_id} className="text-[var(--foreground)]">
                  Corrected {c.record_type.replace(/_/g, " ")} {c.field.replace(/_/g, " ")}: {c.old_value ?? "empty"} →{" "}
                  {c.new_value ?? "empty"}, because “{c.reason}” · {c.corrected_by ?? "unknown"} · {fmtDateTime(c.corrected_at)}
                </li>
              ))}
            </ul>
          ) : null}
          {timeline.data?.limitations && <p className="text-xs text-[#3F4758]">{timeline.data.limitations}</p>}
        </div>
      </details>
      {canWrite && <CorrectRecord name="transfer" title="Void this transfer" url={(n) => `/transfers/${n}`} fields={[]} voidable="this transfer"
        items={[{ id: tid, label: etLabel({ transfer_id: c.transfer_id, et_number: t?.et_number ?? c.et_number }), values: {} }]}
        onDone={() => { invalidateQueries("list:transfers"); navigate("/transfers"); }} />}
    </div>
  );
}
