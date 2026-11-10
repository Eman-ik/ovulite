import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Beaker, CalendarClock, Dna, FlaskConical, HeartPulse, Microscope, Stethoscope } from "lucide-react";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { checkDue, PC_DUE_WINDOW } from "@/lib/pregnancyDue";
import { getPermissions, normalizeRole } from "@/lib/roleRoutes";
import { useAllTransfers, useEnrollments } from "@/lib/resources";
import { hasOperations, showsTile, type OperationsTile } from "@/features/dashboard/roleScope";
import type { DashboardOperationsResponse, ScheduledStep, StepState } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";
import { etLabel } from "@/lib/etNumber";

interface StepRow extends ScheduledStep {
  enrollment_id: number;
  recipient_id: number;
  recipient_tag: string | null;
  protocol_name: string | null;
}

interface AuditEvent {
  audit_id: number;
  occurred_at: string;
  event_type: string;
  outcome: string;
  actor_label: string | null;
  target_type: string | null;
  target_id: string | null;
}

const STATE_TONE: Record<StepState, Tone> = { Overdue: "danger", "Due today": "warning", Upcoming: "info", Done: "neutral" };

export default function ActivityPage() {
  const { user } = useAuth();
  const permissions = getPermissions(user?.role);
  const { farm } = useWorkspace();

  // Each role sees its own share of today's work (FR7.11); a researcher has none, and the server refuses it.
  const role = normalizeRole(user?.role);
  const tile = (key: OperationsTile) => showsTile(role, key);
  const ops = useApiQuery<DashboardOperationsResponse>(
    hasOperations(role) ? `dashboard/operations:${farm ?? ""}` : null,
    (signal) => api.get<DashboardOperationsResponse>("/dashboard/operations", { params: { farm_location: farm }, signal }).then((r) => r.data)
  );
  const enrolments = useEnrollments("Active");
  const transfers = useAllTransfers();
  const audit = useApiQuery<{ items: AuditEvent[]; note: string }>(
    permissions.canManageUsers ? "audit:recent" : null,
    (signal) => api.get("/audit/events", { params: { since_days: 7, page_size: 50 }, signal }).then((r) => r.data)
  );

  const steps = useMemo<StepRow[]>(
    () =>
      (enrolments.data ?? []).flatMap((e) =>
        e.steps
          .filter((s) => s.state !== "Done" && s.days_from_today <= 7)
          .map((s) => ({ ...s, enrollment_id: e.enrollment_id, recipient_id: e.recipient_id, recipient_tag: e.recipient_tag, protocol_name: e.protocol_name }))
      ),
    [enrolments.data]
  );

  const due = useMemo(
    () =>
      (transfers.data ?? [])
        .filter((t) => !farm || t.farm_location === farm)
        .map((t) => ({ t, due: checkDue(t) }))
        .filter((x) => x.due.state === "due" || x.due.state === "overdue"),
    [transfers.data, farm]
  );

  const opsData = ops.data;
  const estimated = (k: keyof DashboardOperationsResponse) => (opsData?.estimated_fields.includes(k) ? "Estimated from record dates" : undefined);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Overview"
        title="Activity & Tasks"
        description="What needs doing: treatment steps due in the next week, pregnancy checks that are due or overdue, and what is happening today."
        scope={{ farm: true, dates: "Tasks are always relative to today, so the date range does not apply." }}
      />

      {hasOperations(role) && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {tile("opu_sessions_today") && <MetricCard label="OPU sessions today" value={opsData?.opu_sessions_today} loading={ops.loading} icon={Dna} to="/opu" />}
          {tile("ivf_batches_in_culture") && <MetricCard label="IVF batches in culture" value={opsData?.ivf_batches_in_culture} loading={ops.loading} icon={FlaskConical} detail={estimated("ivf_batches_in_culture")} to="/lab/batches" />}
          {tile("embryos_pending_grading") && <MetricCard label="Embryos awaiting grading" value={opsData?.embryos_pending_grading} loading={ops.loading} icon={Beaker} detail={estimated("embryos_pending_grading")} to="/embryos" />}
          {tile("transfers_scheduled_today") && <MetricCard label="Transfers scheduled today" value={opsData?.transfers_scheduled_today} loading={ops.loading} icon={HeartPulse} to="/transfers" />}
          {tile("pregnancy_checks_due") && <MetricCard label="Pregnancy checks due" value={opsData?.pregnancy_checks_due} loading={ops.loading} icon={Stethoscope} detail={estimated("pregnancy_checks_due")} to="/pregnancy" />}
          {tile("predictions_pending_outcome") && <MetricCard label="Predictions awaiting outcome" value={opsData?.predictions_pending_outcome} loading={ops.loading} icon={Microscope} to={permissions.canViewPredictions ? "/ai/pregnancy-prediction" : undefined} />}
        </div>
      )}
      {ops.error && <p className="text-sm text-[#9d3730]">Today's counts could not be loaded: {ops.error}</p>}

      <Panel
        title="Treatment steps"
        description="Overdue, due today, or due within 7 days, from active synchronisation enrolments."
        actions={permissions.canEnterETData ? <Link to="/treatments" className="text-xs font-medium underline underline-offset-4">Open synchronisation</Link> : undefined}
      >
        <DataTable
          caption="Treatment steps due"
          rows={enrolments.data ? steps : undefined}
          loading={enrolments.loading}
          error={enrolments.error}
          onRetry={enrolments.reload}
          rowKey={(s) => `${s.enrollment_id}-${s.step_id}`}
          initialSort={{ key: "due", dir: "asc" }}
          emptyTitle="Nothing due in the next 7 days"
          columns={[
            { key: "state", header: "State", value: (s) => s.state, cell: (s) => <StatusBadge tone={STATE_TONE[s.state]}>{s.state}</StatusBadge> },
            { key: "due", header: "Due", value: (s) => s.due_date, cell: (s) => fmtDate(s.due_date) },
            { key: "recipient", header: "Recipient", value: (s) => s.recipient_tag, cell: (s) => <EntityLink mono to={paths.recipient(s.recipient_id)}>{s.recipient_tag}</EntityLink> },
            { key: "step", header: "Step", value: (s) => s.step_name },
            { key: "drug", header: "Treatment", value: (s) => [s.drug_name, s.dosage, s.route].filter(Boolean).join(" · ") || null },
            { key: "protocol", header: "Protocol", value: (s) => s.protocol_name },
            { key: "et", header: "Transfer day", value: (s) => (s.is_transfer_day ? "Yes" : null) },
          ]}
        />
      </Panel>

      <Panel
        title="Pregnancy checks due or overdue"
        description={`Transfers with no first-check result, ${PC_DUE_WINDOW.due}–${PC_DUE_WINDOW.overdue} days after transfer (due) or later (overdue). This matches the dashboard's window.`}
        actions={<Link to="/pregnancy" className="text-xs font-medium underline underline-offset-4">Open worklist</Link>}
      >
        <DataTable
          caption="Pregnancy checks due or overdue"
          rows={transfers.data ? due : undefined}
          loading={transfers.loading}
          error={transfers.error}
          onRetry={transfers.reload}
          rowKey={(x) => x.t.transfer_id}
          rowHref={(x) => paths.pregnancy(x.t.transfer_id)}
          initialSort={{ key: "days", dir: "desc" }}
          pageSize={10}
          emptyTitle="No checks due"
          columns={[
            { key: "state", header: "State", value: (x) => x.due.label, cell: (x) => <StatusBadge tone={x.due.state === "overdue" ? "danger" : "warning"}>{x.due.label}</StatusBadge> },
            { key: "transfer", header: "Transfer", value: (x) => x.t.et_number, cell: (x) => <EntityLink to={paths.transfer(x.t.transfer_id)}>{etLabel(x.t)}</EntityLink> },
            { key: "date", header: "ET date", value: (x) => x.t.et_date, cell: (x) => fmtDate(x.t.et_date) },
            { key: "days", header: "Days since ET", align: "right", value: (x) => x.due.days },
            { key: "recipient", header: "Recipient", value: (x) => x.t.recipient_tag, cell: (x) => <EntityLink mono to={x.t.recipient_id ? paths.recipient(x.t.recipient_id) : null}>{x.t.recipient_tag}</EntityLink> },
            { key: "farm", header: "Farm", value: (x) => x.t.farm_location },
            { key: "tech", header: "ET technician", value: (x) => x.t.technician_name },
          ]}
        />
      </Panel>

      {permissions.canManageUsers && (
        <Panel title="Recent record changes" description="The last 7 days of the audit trail." actions={<Link to="/audit" className="text-xs font-medium underline underline-offset-4">Full audit log</Link>}>
          <DataTable
            caption="Recent record changes"
            rows={audit.data?.items}
            loading={audit.loading}
            error={audit.error}
            onRetry={audit.reload}
            rowKey={(e) => e.audit_id}
            pageSize={10}
            searchable={false}
            initialSort={{ key: "when", dir: "desc" }}
            emptyTitle="No recorded changes in the last 7 days"
            footnote={audit.data?.note}
            columns={[
              { key: "when", header: "When", value: (e) => e.occurred_at, cell: (e) => fmtDateTime(e.occurred_at) },
              { key: "who", header: "Who", value: (e) => e.actor_label },
              { key: "what", header: "Event", value: (e) => e.event_type },
              { key: "target", header: "Record", value: (e) => (e.target_type ? `${e.target_type}${e.target_id ? ` #${e.target_id}` : ""}` : null) },
              { key: "outcome", header: "Outcome", value: (e) => e.outcome, cell: (e) => <StatusBadge tone={e.outcome === "success" ? "neutral" : "warning"}>{e.outcome}</StatusBadge> },
            ]}
          />
        </Panel>
      )}
      <p className="flex items-center gap-1.5 text-xs text-[#3F4758]">
        <CalendarClock className="h-3.5 w-3.5" aria-hidden /> Everything on this page is relative to today's date on the server.
      </p>
    </div>
  );
}
