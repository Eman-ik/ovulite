import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Beaker, CalendarClock, Dna, FlaskConical, HeartPulse, Microscope, Stethoscope, Syringe, type LucideIcon } from "lucide-react";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { InfoTip } from "@/components/common/InfoTip";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { Skeleton } from "@/components/common/states";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtDateTime, fmtNumber, humanizeDates } from "@/lib/format";
import { getPermissions, normalizeRole } from "@/lib/roleRoutes";
import { hasOperations, showsTile, type OperationsTile } from "@/features/dashboard/roleScope";
import type { DashboardOperationsResponse } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";
import { etLabel } from "@/lib/etNumber";
import { floatDelay } from "@/lib/motion";
import { PlannedTransfers, type Plan } from "./PlannedTransfers";
import { OldSteps } from "./OldSteps";
import { CattlePhoto } from "@/components/common/CattlePhoto";

/**
 * Activity & Tasks: the veterinarian's worklist (SRS FR4.12, FR4.21; DEC-107 step 10) and today's counts. Every list
 * comes from `GET /vet/worklist`, computed on the server by Appendix F's windows (`app/services/worklist.py`): the
 * screen does not decide what is due. Every number on the page is a count the server returned; nothing is estimated here.
 */

/** The audit trail's window on this page, in days. The request and the copy both read it from here. */
const AUDIT_WINDOW_DAYS = 7;

interface Worklist {
  today: string;
  windows: { first_check_from: number; first_check_until: number; recheck_overdue_after: number; insemination_check_due: number;
    insemination_check_overdue: number; treatment_days_ahead: number; old_after_days?: number };
  treatments: { enrollment_id: number; recipient_id: number; recipient_tag: string | null; protocol_name: string | null; step_name: string;
    due_date: string; days_from_today: number; state: string; treatment: string | null; is_transfer_day: boolean; old?: boolean }[];
  transfer_days: { enrollment_id: number; recipient_id: number; recipient_tag: string | null; protocol_name: string | null;
    transfer_due_date: string; state: "today" | "overdue"; eligibility: string | null }[];
  checks: { transfer_id: number; et_number: number | null; et_date: string; recipient_id: number | null; recipient_tag: string | null;
    farm: string | null; days_since_transfer: number; last_check_date: string | null; last_result: string | null;
    order_id?: number | null; order_code?: string | null;
    kind: "first" | "recheck" | "second"; state: "due" | "overdue" | "to schedule"; detail: string }[];
  inseminations: { cycle_id: number; code: string | null; animal_tag: string; client: string | null; insemination_date: string | null;
    sire: string | null; status: string; days_since: number | null; overdue: boolean }[] | null;
  /** SRS FR4.33: steps of cycles running an insemination protocol; null for a role that does not read inseminations. */
  insemination_steps?: { cycle_id: number; recipient_id: number | null; animal_tag: string; protocol_name: string | null;
    step_name: string; due_date: string; days_from_today: number; state: string; treatment: string | null; old?: boolean }[] | null;
  planned_transfers: Plan[];
  /** DEC-173: started client orders waiting for their first work (OPU or insemination), soonest first. */
  orders_to_start?: OrderToStart[];
  /** DEC-174: each order's next step after its first work (IVM and IVF, embryos, transfer), for the team that does it. */
  order_steps?: OrderStep[];
}
interface OrderStep {
  key: string; order_id: number; code: string | null; client_name: string | null; line_id: number | null;
  /** DEC-176 adds the order's follow-up: a shortfall, frozen embryos to thaw, another OPU, embryos to discard, the client to tell, a storage ending. */
  step: "ivf" | "embryos" | "transfer" | "shortfall" | "frozen" | "opu" | "discard" | "tell" | "storage" | "handover" | "remaining" | "complete" | "planned" | "inseminate" | "culture" | "freeze" | "recipients" | "not_started" | "unconfirmed" | "ended"; title: string; detail: string;
  team: "Laboratory" | "Veterinarians" | "Administrators" | "Team";
  due_on: string | null; state: "overdue" | "due" | "upcoming"; link: string; count: number | null;
  assigned_to_id: number | null; assigned_to_name: string | null; for_me: boolean;
}
const STEP_STATE: Record<OrderStep["state"], [string, Tone]> = { overdue: ["Overdue", "danger"], due: ["Due", "warning"], upcoming: ["Coming", "info"] };
interface OrderToStart {
  order_id: number; code: string | null; client_name: string | null; kind: "OPU" | "Insemination"; planned_on: string;
  days_from_today: number; state: "overdue" | "today" | "upcoming"; assigned_to_id: number | null; assigned_to_name: string | null;
  assigned_to_me: boolean; donors: string[]; farm: string | null; pregnancies_ordered: number | null;
  /** DEC-180: one row per donor line, each donor's OPU its own first work. */
  line_id: number | null;
}
const ORDER_STATE: Record<OrderToStart["state"], [string, Tone]> = { overdue: ["Overdue", "danger"], today: ["Today", "warning"], upcoming: ["Planned", "info"] };
type Check = Worklist["checks"][number];

interface AuditEvent {
  audit_id: number;
  occurred_at: string;
  event_type: string;
  outcome: string;
  actor_label: string | null;
  target_type: string | null;
  target_id: string | null;
}

const STEP_TONE: Record<string, Tone> = { Overdue: "danger", "Due today": "warning", Upcoming: "info", Done: "neutral" };
const CHECK_TONE: Record<Check["state"], Tone> = { overdue: "danger", due: "warning", "to schedule": "info" };
const CHECK_STATE: Record<Check["state"], string> = { overdue: "Overdue", due: "Due", "to schedule": "To schedule" };
const CHECK_KIND: Record<Check["kind"], string> = { first: "First check", recheck: "Recheck", second: "Second check" };

// ── Presentation ────────────────────────────────────────────────────────────────────────────────────

/** Severity of a task card. Overdue is critical, due is a warning, and nothing pending is ok. The colours are the
 *  status tokens in index.css; the words on the card say what they mean. */
type Severity = "critical" | "warning" | "ok" | "neutral";

const SEVERITY_STYLE: Record<Severity, { bg: string; border: string; fg: string }> = {
  critical: { bg: "var(--critical-bg)", border: "var(--critical-border)", fg: "var(--critical-fg)" },
  warning: { bg: "var(--warning-bg)", border: "var(--warning-border)", fg: "var(--warning-fg)" },
  ok: { bg: "var(--success-bg)", border: "var(--success-border)", fg: "var(--success-fg)" },
  neutral: { bg: "var(--neutral-bg)", border: "var(--neutral-border)", fg: "var(--neutral-fg)" },
};

/** A task card's severity from its counts: overdue work is critical, other work due is a warning, none is ok. An
 *  unknown count (still loading, or not returned for this role) is neutral, never ok. */
function taskSeverity(count: number | undefined, overdue: number | undefined): Severity {
  if (count === undefined) return "neutral";
  if (overdue !== undefined && overdue > 0) return "critical";
  return count > 0 ? "warning" : "ok";
}

/** A section card. The one card surface on this page. What the card holds is in an (i) beside its title, not on the
 *  page (the owner, 4 December 2026, CHANGES_WANTED #13; DEC-168). */
function Card({ title, info, action, className = "", children }: { title: string; info?: ReactNode; action?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section className={`dash-card flex min-w-0 flex-col gap-4 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-1">
          <h2 className="text-base font-semibold dash-heading">{title}</h2>
          {info && <InfoTip label={`About ${title}`}>{info}</InfoTip>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** The button a card offers its next step with: the brand teal, used sparingly. */
function ActionLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="inline-flex shrink-0 items-center rounded-lg px-3 py-2 text-xs font-semibold text-white" style={{ background: "var(--brand)" }}>
      {children}
    </Link>
  );
}

/** A task card: the count, what it means, coloured by its severity. A count that is not computed shows a dash. */
function TaskCard({ label, value, detail, icon: Icon, severity, loading }: { label: string; value: number | undefined; detail?: string; icon: LucideIcon; severity: Severity; loading?: boolean }) {
  const sev = SEVERITY_STYLE[severity];
  return (
    <div className="ov-float ov-zoom flex min-w-0 flex-col gap-3 rounded-2xl border p-4" style={{ background: sev.bg, borderColor: sev.border, animationDelay: floatDelay(label) }} data-severity={severity}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-sm font-semibold leading-snug dash-heading">{label}</span>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/70" style={{ color: sev.fg }}>
          <Icon className="h-4 w-4" strokeWidth={1.75} aria-hidden />
        </span>
      </div>
      {loading ? (
        <Skeleton className="h-10 w-16" />
      ) : (
        <span className="text-[36px] font-semibold leading-none tabular-nums" style={{ color: sev.fg }}>
          {value === undefined ? "—" : fmtNumber(value)}
        </span>
      )}
      {detail && <span className="line-clamp-2 text-xs dash-muted" title={humanizeDates(detail)}>{humanizeDates(detail)}</span>}
    </div>
  );
}

/** A record count in the lower row: its category's colour on the icon, the count, and where its records are. */
function RecordTile({ label, value, loading, detail, icon: Icon, color, to }: { label: string; value: number | null | undefined; loading: boolean; detail?: string; icon: LucideIcon; color: string; to?: string }) {
  const body = (
    <>
      <span className="flex items-center justify-between">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg" style={{ background: `color-mix(in srgb, ${color} 14%, white)`, color }}>
          <Icon className="h-4 w-4" strokeWidth={1.75} aria-hidden />
        </span>
      </span>
      <span className="text-xs font-medium dash-muted">{label}</span>
      {loading ? <Skeleton className="h-7 w-14" /> : <span className="text-[26px] font-semibold leading-none tabular-nums dash-heading">{value == null ? "—" : fmtNumber(value)}</span>}
      {detail && <span className="text-[11px] dash-muted">{humanizeDates(detail)}</span>}
      {to && <span className="mt-auto text-xs font-semibold dash-heading">View records →</span>}
    </>
  );
  const cls = "ov-float ov-zoom flex min-w-0 flex-col gap-2 rounded-2xl border p-3.5";
  const style = { borderColor: "var(--panel-border)", background: "var(--panel-bg)", animationDelay: floatDelay(label) };
  return to ? <Link to={to} className={`${cls} transition-transform hover:-translate-y-0.5 motion-reduce:transform-none`} style={style}>{body}</Link> : <div className={cls} style={style}>{body}</div>;
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────────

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
  const work = useApiQuery<Worklist>("vet:worklist", (signal) => api.get<Worklist>("/vet/worklist", { signal }).then((r) => r.data));
  const audit = useApiQuery<{ items: AuditEvent[]; note: string }>(
    permissions.canManageUsers ? `audit:recent:${AUDIT_WINDOW_DAYS}` : null,
    (signal) => api.get("/audit/events", { params: { since_days: AUDIT_WINDOW_DAYS, page_size: 50 }, signal }).then((r) => r.data)
  );

  // Pregnancy checks are listed for those who record them: not the embryologist (the owner, 20 December; DEC-197).
  const recordsChecks = permissions.canEnterETData;
  const w = work.data;
  const loading = work.loading && !w;
  // The topbar's farm narrows the transfer checks, the only list whose records carry a farm.
  const checks = (w?.checks ?? []).filter((c) => !farm || c.farm === farm);
  const dueChecks = checks.filter((c) => c.state !== "to schedule");
  const overdueChecks = dueChecks.filter((c) => c.state === "overdue").length;
  const secondToSchedule = checks.length - dueChecks.length;
  const opsData = ops.data;
  const estimated = (k: keyof DashboardOperationsResponse) => (opsData?.estimated_fields.includes(k) ? "Estimated from record dates" : undefined);
  const recordCheck = (c: Check) => `/pregnancy/diagnosis?transfer=${c.transfer_id}`;
  const transferDaysOverdue = w?.transfer_days.filter((d) => d.state === "overdue").length;
  const stepsOverdue = w?.treatments.filter((s) => s.state === "Overdue").length;
  const inseminationsOverdue = w?.inseminations?.filter((c) => c.overdue).length;
  const treatmentDays = w?.windows.treatment_days_ahead;
  const ordersToStart = w?.orders_to_start ?? [];
  const ordersOverdue = ordersToStart.filter((o) => o.state === "overdue").length;
  const ordersMine = ordersToStart.filter((o) => o.assigned_to_me).length;
  const orderSteps = w?.order_steps ?? [];
  const orderStepsOverdue = orderSteps.filter((o) => o.state === "overdue").length;
  const orderStepsMine = orderSteps.filter((o) => o.for_me).length;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Overview"
        title="Activity & Tasks"
        info="Activity, tasks and key worklists for today and the coming week. Computed from the records on the server; nothing here is estimated."
        scope={{ farm: true, dates: false }}
        actions={
          <div className="flex items-center gap-3">
            <CattlePhoto className="hidden lg:block" />
            {w ? (
            <span className="flex items-center gap-2 rounded-2xl border px-4 py-2.5 text-xs dash-muted" style={{ borderColor: "var(--panel-border)", background: "var(--panel-bg)" }}>
              <CalendarClock className="h-4 w-4" aria-hidden />
              <span>
                <span className="block text-sm font-semibold dash-heading" data-server-date>{fmtDate(w.today)}</span>
                <span className="inline-flex items-center gap-0.5">
                  Server date
                  <InfoTip label="About the server date">
                    Today's date on the server. Every task on this page counts from it, so the date range in the top bar does not apply here.
                  </InfoTip>
                </span>
              </span>
            </span>
            ) : undefined}
          </div>
        }
      />

      {work.error && <p role="alert" className="text-sm text-[#9d3730]">The worklist could not be loaded: {work.error}</p>}
      {ops.error && <p role="alert" className="text-sm text-[#9d3730]">Today's counts could not be loaded: {ops.error}</p>}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left: the day's work, then the pregnancy checks. */}
        <div className="flex min-w-0 flex-col gap-5 xl:col-span-8">
          <Card
            title="Today"
            info={recordsChecks
              ? "The worklist: treatment steps due this week, transfer days, pregnancy checks due or overdue, second checks to schedule and inseminations awaiting their check."
              : "The worklist: the client orders to start and their next steps, transfer days and treatment steps due this week."}
          >
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Today">
              {recordsChecks && (
                <TaskCard
                  label="Pregnancy checks due or overdue"
                  icon={Stethoscope}
                  value={w ? dueChecks.length : undefined}
                  loading={loading}
                  severity={taskSeverity(w ? dueChecks.length : undefined, w ? overdueChecks : undefined)}
                  detail={w ? `${fmtNumber(overdueChecks)} overdue · ${fmtNumber(secondToSchedule)} second checks to schedule` : undefined}
                />
              )}
              <TaskCard
                label="Transfer days due"
                icon={HeartPulse}
                value={w?.transfer_days.length}
                loading={loading}
                severity={taskSeverity(w?.transfer_days.length, transferDaysOverdue)}
                detail={w ? `${fmtNumber(transferDaysOverdue ?? 0)} past their day` : undefined}
              />
              <TaskCard
                label="Treatment steps this week"
                icon={CalendarClock}
                value={w?.treatments.length}
                loading={loading}
                severity={taskSeverity(w?.treatments.length, stepsOverdue)}
                detail={w ? `${fmtNumber(stepsOverdue ?? 0)} overdue` : undefined}
              />
              <TaskCard
                label="Client orders to start"
                icon={Dna}
                value={w ? ordersToStart.length : undefined}
                loading={loading}
                severity={taskSeverity(w ? ordersToStart.length : undefined, w ? ordersOverdue : undefined)}
                detail={w ? `${fmtNumber(ordersOverdue)} overdue · ${fmtNumber(ordersMine)} for you` : undefined}
              />
              <TaskCard
                label="Client orders: next steps"
                icon={FlaskConical}
                value={w ? orderSteps.length : undefined}
                loading={loading}
                severity={taskSeverity(w ? orderSteps.length : undefined, w ? orderStepsOverdue : undefined)}
                detail={w ? `${fmtNumber(orderStepsOverdue)} overdue · ${fmtNumber(orderStepsMine)} for you` : undefined}
              />
              {/* Only once the worklist says this role reads inseminations: while it loads, nothing is shown for them. */}
              {w?.inseminations && (
                <TaskCard
                  label="Inseminations awaiting a check"
                  icon={Syringe}
                  value={w.inseminations.length}
                  severity={taskSeverity(w.inseminations.length, inseminationsOverdue)}
                  detail={`${fmtNumber(inseminationsOverdue ?? 0)} overdue`}
                />
              )}
            </div>

            {hasOperations(role) && (
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
                {tile("opu_sessions_today") && <RecordTile label="OPU sessions today" value={opsData?.opu_sessions_today} loading={ops.loading} icon={Dna} color="var(--cat-indigo)" to="/opu" />}
                {tile("ivf_batches_in_culture") && <RecordTile label="IVF batches in culture" value={opsData?.ivf_batches_in_culture} loading={ops.loading} icon={FlaskConical} color="var(--cat-violet)" detail={estimated("ivf_batches_in_culture")} to="/lab/batches" />}
                {tile("embryos_pending_grading") && <RecordTile label="Embryos awaiting grading" value={opsData?.embryos_pending_grading} loading={ops.loading} icon={Beaker} color="var(--cat-mint)" detail={estimated("embryos_pending_grading")} to="/embryos" />}
                {tile("transfers_scheduled_today") && <RecordTile label="Transfers recorded today" value={opsData?.transfers_scheduled_today} loading={ops.loading} icon={HeartPulse} color="var(--cat-cobalt)" to="/transfers" />}
                {tile("predictions_pending_outcome") && <RecordTile label="Predictions awaiting outcome" value={opsData?.predictions_pending_outcome} loading={ops.loading} icon={Microscope} color="var(--cat-sky)" to={permissions.canViewPredictions ? "/ai/pregnancy-prediction" : undefined} />}
              </div>
            )}
          </Card>

          {recordsChecks && (
            <Card
              title="Pregnancy monitoring"
              info={w
                ? `A first check is due ${w.windows.first_check_from} to ${w.windows.first_check_until} days after the transfer and overdue after that; a recheck is overdue ${w.windows.recheck_overdue_after} days after it was recorded (Appendix F). A cow pregnant at the first check is listed for her second check, which has no set day. A transfer lost to follow-up takes no check and is not listed.`
                : undefined}
              action={<Link to="/pregnancy" className="text-xs font-medium underline underline-offset-4">Pregnancy monitoring</Link>}
            >
              <DataTable
                caption="Pregnancy checks"
                rows={loading ? undefined : checks}
                loading={loading}
                error={work.error}
                onRetry={work.reload}
                rowKey={(c) => c.transfer_id}
                rowHref={(c) => paths.transfer(c.transfer_id)}
                pageSize={10}
                emptyTitle="No pregnancy check is due"
                columns={[
                  { key: "state", header: "State", value: (c) => CHECK_STATE[c.state], cell: (c) => <StatusBadge tone={CHECK_TONE[c.state]}>{CHECK_STATE[c.state]}</StatusBadge> },
                  { key: "kind", header: "Check", value: (c) => CHECK_KIND[c.kind] },
                  { key: "transfer", header: "Transfer", value: (c) => c.et_number, cell: (c) => <EntityLink to={paths.transfer(c.transfer_id)}>{etLabel(c)}</EntityLink> },
                  { key: "date", header: "ET date", value: (c) => c.et_date, cell: (c) => fmtDate(c.et_date) },
                  { key: "days", header: "Days since ET", align: "right", value: (c) => c.days_since_transfer },
                  { key: "recipient", header: "Recipient", value: (c) => c.recipient_tag, cell: (c) => <EntityLink mono to={c.recipient_id ? paths.recipient(c.recipient_id) : null}>{c.recipient_tag}</EntityLink> },
                  { key: "farm", header: "Farm", value: (c) => c.farm },
                  { key: "order", header: "Order", headerTitle: "The client order the transfer serves", value: (c) => c.order_code ?? (c.order_id != null ? `Order ${c.order_id}` : null),
                    cell: (c) => (c.order_id != null ? <EntityLink to={paths.order(c.order_id)}>{c.order_code ?? `Order ${c.order_id}`}</EntityLink> : null) },
                  { key: "detail", header: "Why", value: (c) => c.detail },
                  ...(permissions.canEnterETData ? [{
                    key: "record", header: "", inert: true,
                    cell: (c: Check) => <Link to={recordCheck(c)} className="text-xs font-semibold underline underline-offset-4">Record a check</Link>,
                  }] : []),
                ]}
              />
            </Card>
          )}

          {w?.inseminations && (
            <Card
              title="Inseminations awaiting a check"
              info={`A check is due ${w.windows.insemination_check_due} days after the insemination and overdue after ${w.windows.insemination_check_overdue}; a recheck is overdue after ${w.windows.recheck_overdue_after} days. Kept apart from embryo transfer.`}
              action={<ActionLink to="/insemination">Artificial insemination</ActionLink>}
            >
              <DataTable
                caption="Inseminations awaiting a check"
                rows={w.inseminations}
                rowKey={(c) => c.cycle_id}
                rowHref={(c) => `/insemination/${c.cycle_id}`}
                searchable={false}
                emptyTitle="No insemination is waiting for its check"
                columns={[
                  { key: "state", header: "State", value: (c) => (c.overdue ? "Overdue" : c.status), cell: (c) => <StatusBadge tone={c.overdue ? "danger" : "warning"}>{c.overdue ? "Overdue" : c.status === "Recheck" ? "Recheck" : "Due"}</StatusBadge> },
                  { key: "cow", header: "Cow", value: (c) => c.animal_tag },
                  { key: "code", header: "Insemination", value: (c) => c.code ?? `#${c.cycle_id}` },
                  { key: "date", header: "Inseminated", value: (c) => c.insemination_date, cell: (c) => fmtDate(c.insemination_date) },
                  { key: "days", header: "Days since", align: "right", value: (c) => c.days_since },
                  { key: "sire", header: "Sire", value: (c) => c.sire },
                  { key: "client", header: "Client", value: (c) => c.client },
                ]}
              />
            </Card>
          )}
        </div>

        {/* Right: what to do next, one card per kind of task. */}
        <div className="flex min-w-0 flex-col gap-5 xl:col-span-4">
          <Card
            title="Client orders to start"
            info="Orders an administrator started, with the day their first work (the OPU, or the insemination) is planned. Each donor of an order has its own row, which stays here until an OPU session of that donor, or an IVF batch or transfer of its line, is recorded (an insemination order until its insemination is); overdue after its day."
            action={<ActionLink to="/orders">Client orders</ActionLink>}
          >
            <DataTable
              caption="Client orders to start"
              rows={loading ? undefined : ordersToStart}
              loading={loading}
              rowKey={(o) => `${o.order_id}:${o.line_id ?? ""}`}
              rowHref={(o) => paths.order(o.order_id)}
              searchable={false}
              emptyTitle="No started order is waiting for its first work"
              columns={[
                { key: "state", header: "State", value: (o) => ORDER_STATE[o.state][0], cell: (o) => <StatusBadge tone={ORDER_STATE[o.state][1]}>{ORDER_STATE[o.state][0]}</StatusBadge> },
                { key: "order", header: "Order", value: (o) => o.code, cell: (o) => <span data-order-to-start={o.order_id}><EntityLink to={paths.order(o.order_id)}>{o.code ?? `Order ${o.order_id}`}</EntityLink></span> },
                { key: "work", header: "Work", value: (o) => o.kind },
                { key: "day", header: "Planned", value: (o) => o.planned_on, cell: (o) => fmtDate(o.planned_on) },
                { key: "for", header: "For", value: (o) => (o.assigned_to_me ? "You" : o.assigned_to_name ?? "Anyone"), cell: (o) => (o.assigned_to_me ? <StatusBadge tone="info">You</StatusBadge> : o.assigned_to_name ?? "Anyone") },
                { key: "client", header: "Client", value: (o) => o.client_name },
                { key: "donors", header: "Donors", value: (o) => o.donors.join(", ") || null },
                { key: "farm", header: "Farm", value: (o) => o.farm },
              ]}
            />
          </Card>

          <Card
            title="Client orders: next steps"
            info="After an order's OPU, each next step for the team that does it: the laboratory records the IVM and IVF, then the embryos (day 7); the veterinarians transfer the embryos that are ready; the administrators hand the confirmed pregnancies (PC2) to the client. Then its follow-up: a shortfall for the administrators to choose how it is made up (frozen embryos, thawed and transferred by the veterinarians, or another OPU), embryos left over without storage for the laboratory to discard and the administrators to tell the client of, and frozen embryos whose storage ends within 30 days. Worked out from the records, each goes when it is recorded. The days are proposed until the vet team confirms them."
            action={<ActionLink to="/orders">Client orders</ActionLink>}
          >
            <DataTable
              caption="Client orders: next steps"
              rows={loading ? undefined : orderSteps}
              loading={loading}
              rowKey={(o) => o.key}
              rowHref={(o) => o.link}
              searchable={false}
              emptyTitle="No order is waiting for your team's next step"
              columns={[
                { key: "state", header: "State", value: (o) => STEP_STATE[o.state][0], cell: (o) => <StatusBadge tone={STEP_STATE[o.state][1]}>{STEP_STATE[o.state][0]}</StatusBadge> },
                { key: "step", header: "Next step", value: (o) => o.title, cell: (o) => <span data-order-step={o.key}><EntityLink to={o.link}>{o.title}</EntityLink></span> },
                { key: "order", header: "Order", value: (o) => o.code, cell: (o) => <EntityLink to={paths.order(o.order_id)}>{o.code ?? `Order ${o.order_id}`}</EntityLink> },
                { key: "due", header: "Due", value: (o) => o.due_on, cell: (o) => (o.due_on ? fmtDate(o.due_on) : "Not recorded") },
                { key: "for", header: "For", value: (o) => (o.for_me ? "You" : o.team), cell: (o) => (o.for_me ? <StatusBadge tone="info">You</StatusBadge> : o.team) },
                { key: "what", header: "Record", value: (o) => o.detail },
                { key: "client", header: "Client", value: (o) => o.client_name },
              ]}
            />
          </Card>

          {w && <PlannedTransfers plans={w.planned_transfers} canWrite={permissions.canEnterETData} onChanged={work.reload} />}

          <Card
            title="Transfer days"
            info="Recipients in synchronisation whose transfer day is today, or has passed with no transfer recorded, with their latest evaluation."
            action={permissions.canEnterETData ? <ActionLink to="/transfers/new">New transfer</ActionLink> : undefined}
          >
            <DataTable
              caption="Transfer days"
              rows={loading ? undefined : w?.transfer_days}
              loading={loading}
              rowKey={(d) => d.enrollment_id}
              searchable={false}
              emptyTitle="No transfer day is due"
              columns={[
                { key: "state", header: "State", value: (d) => d.state, cell: (d) => <StatusBadge tone={d.state === "overdue" ? "danger" : "warning"}>{d.state === "overdue" ? "Past its day" : "Today"}</StatusBadge> },
                { key: "day", header: "Transfer day", value: (d) => d.transfer_due_date, cell: (d) => fmtDate(d.transfer_due_date) },
                { key: "recipient", header: "Recipient", value: (d) => d.recipient_tag, cell: (d) => <EntityLink mono to={paths.recipient(d.recipient_id)}>{d.recipient_tag}</EntityLink> },
                { key: "protocol", header: "Protocol", value: (d) => d.protocol_name },
                { key: "eligibility", header: "Latest evaluation", value: (d) => d.eligibility ?? "Not evaluated" },
              ]}
            />
          </Card>

          <Card
            title="Treatment steps"
            info={treatmentDays === undefined ? "Overdue, due today, or due in the coming days, from active synchronisation enrolments." : `Overdue, due today, or due within ${treatmentDays} days, from active synchronisation enrolments.`}
            action={permissions.canEnterETData ? <ActionLink to="/treatments">Open synchronisation</ActionLink> : undefined}
          >
            <DataTable
              caption="Treatment steps due"
              rows={loading ? undefined : w?.treatments.filter((s) => !s.old)}
              loading={loading}
              rowKey={(s) => `${s.enrollment_id}-${s.step_name}-${s.due_date}`}
              initialSort={{ key: "due", dir: "asc" }}
              emptyTitle={treatmentDays === undefined ? "Nothing due in the coming days" : `Nothing due in the next ${treatmentDays} days`}
              columns={[
                { key: "state", header: "State", value: (s) => s.state, cell: (s) => <StatusBadge tone={STEP_TONE[s.state] ?? "neutral"}>{s.state}</StatusBadge> },
                { key: "due", header: "Due", value: (s) => s.due_date, cell: (s) => fmtDate(s.due_date) },
                { key: "recipient", header: "Recipient", value: (s) => s.recipient_tag, cell: (s) => <EntityLink mono to={paths.recipient(s.recipient_id)}>{s.recipient_tag}</EntityLink> },
                { key: "step", header: "Step", value: (s) => s.step_name },
                { key: "drug", header: "Treatment", value: (s) => s.treatment },
                { key: "protocol", header: "Protocol", value: (s) => s.protocol_name },
                { key: "et", header: "Transfer day", value: (s) => (s.is_transfer_day ? "Yes" : null) },
              ]}
            />
            {w && (
              <OldSteps kind="enrollment" days={w.windows.old_after_days ?? 14} canClose={permissions.canEnterETData} onClosed={work.reload}
                steps={w.treatments.filter((s) => s.old).map((s) => ({ id: s.enrollment_id, tag: s.recipient_tag, step_name: s.step_name, due_date: s.due_date, protocol_name: s.protocol_name }))} />
            )}
          </Card>

          {w?.insemination_steps && (
            <Card
              title="Insemination protocol steps"
              info={`Steps of the cows running an insemination protocol, overdue, due today or within ${w.windows.treatment_days_ahead} days, from the same templates as synchronization (FR4.33). Recorded on the cycle's page.`}
              action={<ActionLink to="/insemination">Artificial insemination</ActionLink>}
            >
              <DataTable
                caption="Insemination protocol steps due"
                rows={w.insemination_steps.filter((s) => !s.old)}
                rowKey={(s) => `${s.cycle_id}-${s.step_name}-${s.due_date}`}
                rowHref={(s) => `/insemination/${s.cycle_id}`}
                searchable={false}
                emptyTitle="No insemination protocol step is due this week"
                columns={[
                  { key: "state", header: "State", value: (s) => s.state, cell: (s) => <StatusBadge tone={s.state === "Overdue" ? "danger" : s.state === "Due today" ? "warning" : "neutral"}>{s.state}</StatusBadge> },
                  { key: "due", header: "Due", value: (s) => s.due_date, cell: (s) => fmtDate(s.due_date) },
                  { key: "cow", header: "Cow", value: (s) => s.animal_tag },
                  { key: "step", header: "Step", value: (s) => s.step_name },
                  { key: "treatment", header: "Treatment", value: (s) => s.treatment },
                  { key: "protocol", header: "Protocol", value: (s) => s.protocol_name },
                ]}
              />
              <OldSteps kind="cycle" days={w.windows.old_after_days ?? 14} canClose={permissions.canEnterETData} onClosed={work.reload}
                steps={w.insemination_steps.filter((s) => s.old).map((s) => ({ id: s.cycle_id, tag: s.animal_tag, step_name: s.step_name, due_date: s.due_date, protocol_name: s.protocol_name }))} />
            </Card>
          )}
        </div>

        {permissions.canManageUsers && (
          <Card
            className="xl:col-span-12"
            title="Recent record changes"
            info={`The last ${AUDIT_WINDOW_DAYS} days of the audit trail.`}
            action={<Link to="/audit" className="text-xs font-medium underline underline-offset-4">Full audit log</Link>}
          >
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
              emptyTitle={`No recorded changes in the last ${AUDIT_WINDOW_DAYS} days`}
              footnote={audit.data?.note}
              columns={[
                { key: "when", header: "When", value: (e) => e.occurred_at, cell: (e) => fmtDateTime(e.occurred_at) },
                { key: "who", header: "Who", value: (e) => e.actor_label },
                { key: "what", header: "Event", value: (e) => e.event_type },
                { key: "target", header: "Record", value: (e) => (e.target_type ? `${e.target_type}${e.target_id ? ` #${e.target_id}` : ""}` : null) },
                { key: "outcome", header: "Outcome", value: (e) => e.outcome, cell: (e) => <StatusBadge tone={e.outcome === "success" ? "neutral" : "warning"}>{e.outcome}</StatusBadge> },
              ]}
            />
          </Card>
        )}
      </div>

    </div>
  );
}
