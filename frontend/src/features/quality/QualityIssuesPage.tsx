import { useMemo, useState } from "react";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { textOn } from "@/lib/chartPalette";
import { paths } from "@/lib/entityPaths";
import { fmtDate, todayIso } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { checkDue } from "@/lib/pregnancyDue";
import { useAllDonors, useAllIvfBatches, useAllRecipients, useAllTransfers } from "@/lib/resources";
import { useSkippedRecords } from "@/lib/skippedRecords";
import type { ETTransferDetail, IVFBatch } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { CompletenessPanel } from "@/features/analytics/FairComparisons";
import { cn } from "@/lib/utils";
import { etLabel } from "@/lib/etNumber";

/**
 * A review queue of things in the records that need a person to look at
 * them. Nothing here changes a clinical value: each issue links to its record,
 * and fixing it happens there. There is no backend for marking an issue
 * resolved, so the queue is recomputed from the records each time.
 */

type Severity = "high" | "medium" | "low";
interface Issue {
  key: string;
  severity: Severity;
  kind: string;
  record: string;
  href: string | null;
  detail: string;
}

const SEVERITY: Record<Severity, { label: string; tone: Tone; rank: number }> = {
  high: { label: "High", tone: "danger", rank: 3 },
  medium: { label: "Medium", tone: "warning", rank: 2 },
  low: { label: "Low", tone: "info", rank: 1 },
};

// Comparable clinical fields for the exact-duplicate rule: every one must match.
// Ids, timestamps and other technical fields are left out of the comparison.
const CLINICAL: Array<keyof ETTransferDetail> = [
  "et_date", "recipient_id", "farm_location", "customer_id", "donor_tag", "sire_name", "embryo_stage", "embryo_grade",
  "fresh_or_frozen", "cl_side", "cl_measure_mm", "protocol_id", "technician_id", "assistant_name", "pc1_date", "pc1_result",
];

const looksLikeDate = (tag: string) => /^\d{1,2}[/-]\d{1,2}([/-]\d{2,4})?$/.test(tag) || /^\d{1,2}-[A-Za-z]{3}$/.test(tag);

function transferIssues(rows: ETTransferDetail[]): Issue[] {
  const out: Issue[] = [];
  const add = (t: ETTransferDetail, severity: Severity, kind: string, detail: string) =>
    out.push({ key: `${t.transfer_id}-${out.length}`, severity, kind, record: etLabel(t), href: paths.transfer(t.transfer_id), detail });

  const seen = new Map<string, ETTransferDetail>();
  for (const t of rows) {
    const pc1 = readPregnancy(t.pc1_result);
    const pc2 = t.pc2_result ? readPregnancy(t.pc2_result) : null;
    if (pc1.status === "review" && pc1.recorded && pc1.recorded.toLowerCase() !== "recheck")
      add(t, "medium", "Unrecognised PC1 value", `Recorded "${pc1.recorded}"; it is not mapped to a result and is excluded from rates.`);
    if (pc1.recorded?.toLowerCase() === "recheck") add(t, "low", "Recheck pending", "PC1 was recorded as Recheck; a later result is needed.");
    if (pc2?.status === "review" && pc2.recorded?.toLowerCase() !== "recheck")
      add(t, "medium", "Unrecognised PC2 value", `PC2 recorded as "${pc2.recorded}".`);
    if (pc1.status === "pregnant" && pc2?.status === "not_pregnant")
      add(t, "high", "Conflicting outcomes", "Pregnant at PC1 and not pregnant at PC2 with no loss recorded. Confirm whether this is a loss; the PC1 result is kept either way.");
    if (t.pc1_date && t.pc1_date < t.et_date) add(t, "high", "Impossible date", `PC1 (${fmtDate(t.pc1_date)}) is before the transfer (${fmtDate(t.et_date)}).`);
    if (t.cl_measure_mm != null && (Number(t.cl_measure_mm) <= 0 || Number(t.cl_measure_mm) > 40))
      add(t, "medium", "Implausible measurement", `CL recorded as ${Number(t.cl_measure_mm)} mm.`);
    if (t.recipient_id == null) add(t, "high", "Unmatched record", "No recipient is linked to this transfer.");
    if (t.embryo_id == null) add(t, "medium", "Unmatched record", "No embryo is linked to this transfer.");
    if (!t.farm_location && t.laboratory_id == null) add(t, "low", "Missing farm", "No farm or site recorded.");
    if (checkDue(t).state === "overdue") add(t, "low", "No result after 60 days", `No PC1 result ${checkDue(t).days} days after transfer.`);
    // SRS FR3.14: timing that cannot be right, worded by the server; the record is kept as entered.
    for (const flag of t.timing_flags ?? []) add(t, "medium", "Implausible timing", flag);

    const sig = CLINICAL.map((k) => String(t[k] ?? "")).join("|");
    const first = seen.get(sig);
    if (first) add(t, "high", "Exact duplicate candidate", `Every clinical field matches ${etLabel(first)}. Kept as a separate row until someone confirms.`);
    else seen.set(sig, t);
  }
  return out;
}

interface QcAlert { period: string | null; alert_type: string; entity_type: string; entity_id: string; severity: string; metric: string; description: string }

/** The laboratory's own records (DEC-199): what an embryologist or administrator can put right on IVF batches. */
const COUNT_WITHIN_DAYS = 7;  // app/services/trend_periods.py: a younger batch is still in culture
function labIssues(batches: IVFBatch[]): Issue[] {
  const out: Issue[] = [];
  const today = Date.parse(todayIso());
  for (const b of batches) {
    const add = (severity: Severity, kind: string, detail: string) =>
      out.push({ key: `ivf-${b.ivf_batch_id}-${out.length}`, severity, kind, record: `IVF batch #${b.ivf_batch_id}`, href: `/lab/manage?edit=${b.ivf_batch_id}`, detail });
    for (const rule of b.data_issues ?? []) add("medium", "Breaks an entry rule", rule.replaceAll("_", " "));
    const age = b.ivf_date ? (today - Date.parse(b.ivf_date)) / 86_400_000 : 0;
    if (age > COUNT_WITHIN_DAYS && b.oocytes_used != null && b.cleaved_embryos == null)
      add("medium", "Count not recorded", `The cleaved embryos are not recorded, ${age} days after the IVF (${fmtDate(b.ivf_date)}).`);
    else if (age > COUNT_WITHIN_DAYS && b.cleaved_embryos != null && b.blastocysts == null)
      add("medium", "Count not recorded", `The blastocysts are not recorded, ${age} days after the IVF (${fmtDate(b.ivf_date)}).`);
    if (b.sire_id == null) add("low", "Sire not recorded", `No sire on this batch (OPU donor ${b.opu_donor_tag ?? "not recorded"}).`);
  }
  return out;
}

/** The list itself, with its severity buttons. */
function IssueTable({ issues, loading, error, onRetry }: { issues: Issue[]; loading: boolean; error?: string | null; onRetry: () => void }) {
  const [severity, setSeverity] = useState<Severity | "all">("all");
  const shown = severity === "all" ? issues : issues.filter((i) => i.severity === severity);
  return (
    <Panel>
      <DataTable
        caption="Data issues"
        rows={loading ? undefined : shown}
        loading={loading}
        error={error}
        onRetry={onRetry}
        rowKey={(i) => i.key}
        rowHref={(i) => i.href}
        exportName="ovulite-data-issues"
        initialSort={{ key: "severity", dir: "desc" }}
        emptyTitle="No issues found"
        toolbar={
          <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by severity">
            {(["all", "high", "medium", "low"] as const).map((k) => (
              <button key={k} type="button" aria-pressed={severity === k} onClick={() => setSeverity(k)} className={cn("h-9 rounded-xl border px-3 text-xs font-medium", severity === k ? "border-[#2E3645] bg-[#2E3645] text-[#EAF1F1]" : "border-[var(--border)] bg-white hover:bg-black/[0.03]")}>
                {k === "all" ? "All" : SEVERITY[k].label} ({(k === "all" ? issues.length : issues.filter((i) => i.severity === k).length).toLocaleString("en-GB")})
              </button>
            ))}
          </div>
        }
        columns={[
          { key: "severity", header: "Severity", value: (i) => SEVERITY[i.severity].rank, cell: (i) => <StatusBadge tone={SEVERITY[i.severity].tone}>{SEVERITY[i.severity].label}</StatusBadge> },
          { key: "kind", header: "Issue", value: (i) => i.kind },
          { key: "record", header: "Record", value: (i) => i.record, cell: (i) => <EntityLink to={i.href}>{i.record}</EntityLink> },
          { key: "detail", header: "What to check", value: (i) => i.detail, cell: (i) => <div className="min-w-[18rem] max-w-[36rem] whitespace-normal">{i.detail}</div> },
          { key: "status", header: "Status", value: () => "Needs review", cell: () => <StatusBadge tone="pending">Needs review</StatusBadge> },
        ]}
      />
    </Panel>
  );
}

/** The embryologist's queue: the laboratory's records only; each row opens the batch to correct. */
function LabQueue() {
  const batches = useAllIvfBatches();
  const issues = useMemo(() => labIssues(batches.data ?? []), [batches.data]);
  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Quality control"
        title="Issue queue"
        description="IVF batches that need a look. Open one to correct it: once it is put right it leaves this list."
        scope={{ farm: "Every record is checked, whatever farm is selected.", dates: "Every record is checked, whatever the date range." }}
      />
      <IssueTable issues={issues} loading={batches.loading && !batches.data} error={batches.error} onRetry={batches.reload} />
    </div>
  );
}

export default function QualityIssuesPage() {
  const { user } = useAuth();
  return getPermissions(user?.role).canEnterETData ? <FullQueue /> : <LabQueue />;
}

function FullQueue() {
  const { user } = useAuth();
  const seesStaffData = getPermissions(user?.role).canViewAnalytics;  // FR7.27: administrators and researchers
  const transfers = useAllTransfers();
  const recipients = useAllRecipients();
  const donors = useAllDonors();
  const skipped = useSkippedRecords();
  const qc = useApiQuery<{ alerts: QcAlert[] }>("qc/anomalies", (signal) => api.get("/qc/anomalies", { signal }).then((r) => r.data));
  const batches = useAllIvfBatches();

  const issues = useMemo<Issue[]>(() => {
    const out = [...transferIssues(transfers.data ?? []), ...labIssues(batches.data ?? [])];
    const byTag = new Map<string, Set<string>>();
    for (const r of recipients.data ?? []) {
      const s = byTag.get(r.tag_id) ?? new Set<string>();
      s.add(r.farm_location ?? "no farm");
      byTag.set(r.tag_id, s);
    }
    for (const [tag, farms] of byTag)
      if (farms.size > 1)
        out.push({ key: `rtag-${tag}`, severity: "low", kind: "Ambiguous ID", record: `Recipient tag ${tag}`, href: null, detail: `The tag appears on ${farms.size} farms (${[...farms].join(", ")}). They are kept as separate animals.` });
    for (const d of donors.data ?? [])
      if (looksLikeDate(d.tag_id))
        out.push({ key: `dtag-${d.donor_id}`, severity: "low", kind: "Ambiguous ID", record: `Donor ${d.tag_id}`, href: paths.donor(d.donor_id), detail: "The tag looks like a date; it may have been reformatted by a spreadsheet. Kept as recorded." });
    for (const a of qc.data?.alerts ?? [])
      out.push({ key: `qc-${a.entity_id}-${a.metric}-${a.period}`, severity: a.severity === "critical" ? "high" : a.severity === "warning" ? "medium" : "low", kind: "Anomalous lab trend", record: `${a.entity_type} ${a.entity_id}`, href: null, detail: a.description });
    return out;
  }, [transfers.data, recipients.data, donors.data, qc.data, batches.data]);

  const refused = skipped.transfers?.count ?? 0;
  const loading = (transfers.loading && !transfers.data) || (recipients.loading && !recipients.data);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Quality control"
        title="Issue queue"
        description="Records that need a person to check them. Nothing is corrected automatically; open the record to review it. Issues are recomputed from the records each time; marking one resolved is not stored, because there is no backend for it."
        scope={{ farm: "Every record is checked, whatever farm is selected.", dates: "Every record is checked, whatever the date range." }}
      />
      {refused > 0 && (
        <p className="rounded-2xl border border-[#e6c0bd] bg-[#fdf6f5] px-4 py-3 text-sm text-[#9d3730]">
          <strong>{refused.toLocaleString("en-GB")} transfer records</strong> are refused by the server because a stored value fails its validation, so they cannot be checked here. They are themselves the most serious data issue: the banner above says where they are.
        </p>
      )}
      <Panel title="Missing data" description="Share of transfers with each field recorded. Darker means more complete.">
        <CompletenessGrid rows={transfers.data ?? []} loading={loading} />
      </Panel>
      <IssueTable issues={issues} loading={loading} error={transfers.error} onRetry={transfers.reload} />
      {seesStaffData && <CompletenessPanel />}
    </div>
  );
}

const FIELDS: Array<{ label: string; has: (t: ETTransferDetail) => boolean }> = [
  { label: "Farm", has: (t) => Boolean(t.farm_location) || t.laboratory_id != null },
  { label: "Client", has: (t) => Boolean(t.customer_id) },
  { label: "Recipient", has: (t) => t.recipient_id != null },
  { label: "Embryo", has: (t) => t.embryo_id != null },
  { label: "Embryo grade", has: (t) => t.embryo_grade != null },
  { label: "Fresh / frozen", has: (t) => Boolean(t.fresh_or_frozen) },
  { label: "Technician", has: (t) => t.technician_id != null || Boolean(t.technician_name) },
  { label: "Protocol", has: (t) => t.protocol_id != null },
  { label: "CL side", has: (t) => Boolean(t.cl_side) },
  { label: "CL size", has: (t) => t.cl_measure_mm != null },
  { label: "BCS", has: (t) => t.bc_score != null },
  { label: "PC1 result", has: (t) => readPregnancy(t.pc1_result).status !== "no_result" },
  { label: "PC1 date", has: (t) => Boolean(t.pc1_date) },
  { label: "PC2 result", has: (t) => Boolean(t.pc2_result) },
];

// One hue, light to dark (the Blush/process role), so completeness reads as magnitude, not as a verdict.
const RAMP = ["#eef3f9", "#d3e1f0", "#a4c6e8", "#7aa6d6", "#5f8fc4", "#2f5f96"];

/** Completeness by field and farm: the missing-data heatmap. */
function CompletenessGrid({ rows, loading }: { rows: ETTransferDetail[]; loading: boolean }) {
  const farms = useMemo(() => [...new Set(rows.map((t) => t.farm_location ?? "No farm"))].sort(), [rows]);
  if (loading) return <p className="text-sm text-[#3F4758]">Loading…</p>;
  if (!rows.length) return <p className="text-sm text-[#3F4758]">No transfers loaded.</p>;
  const cols = ["All transfers", ...farms];
  const cell = (column: string, subset: ETTransferDetail[], f: (typeof FIELDS)[number]) => {
    const k = subset.filter(f.has).length;
    const share = subset.length ? k / subset.length : 0;
    const fill = RAMP[Math.min(RAMP.length - 1, Math.floor(share * RAMP.length))];
    return (
      <td key={column} className="p-0.5">
        <div className="rounded-md px-2 py-1.5 text-center text-xs font-semibold tabular-nums" style={{ background: fill, color: textOn(fill) }} title={`${k} of ${subset.length} recorded`}>
          {Math.round(share * 100)}%
        </div>
      </td>
    );
  };
  return (
    <div className="custom-scrollbar overflow-x-auto" role="region" aria-label="Fields recorded, scrolls sideways" tabIndex={0}>
      <table className="w-full min-w-max border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Percentage of transfers with each field recorded, overall and by farm</caption>
        <thead>
          <tr>
            <th scope="col" className="px-2 py-1.5 text-left text-[11px] font-semibold uppercase tracking-[0.06em] text-[#3F4758]">Field</th>
            {cols.map((c) => <th key={c} scope="col" className="px-2 py-1.5 text-center text-[11px] font-semibold uppercase tracking-[0.06em] text-[#3F4758]">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {FIELDS.map((f) => (
            <tr key={f.label}>
              <th scope="row" className="whitespace-nowrap px-2 py-1 text-left text-sm font-medium text-[var(--foreground)]">{f.label}</th>
              {cell("all", rows, f)}
              {farms.map((farm) => cell(farm, rows.filter((t) => (t.farm_location ?? "No farm") === farm), f))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex items-center gap-2 text-xs text-[#3F4758]">
        <span>0%</span>
        {RAMP.map((c) => <span key={c} className="h-3 w-6 rounded-sm" style={{ background: c }} aria-hidden />)}
        <span>100% recorded</span>
      </div>
    </div>
  );
}
