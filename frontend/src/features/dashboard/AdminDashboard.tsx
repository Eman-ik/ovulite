import { useState, type ComponentProps, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Beaker,
  CalendarClock,
  ClipboardCheck,
  ClipboardList,
  Dna,
  FlaskConical,
  HeartPulse,
  MessageSquare,
  PawPrint,
  ShieldAlert,
  Stethoscope,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { SampleEmbryo } from "@/components/common/SampleEmbryo";
import { CattlePhoto } from "@/components/common/CattlePhoto";
import { floatDelay } from "@/lib/motion";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { MIN_RATE_N } from "@/components/common/PregnancySummary";
import { Skeleton } from "@/components/common/states";
import { Sparkline } from "@/components/dashboard/KpiCard";
import { ACCENT_STYLE, DELTA_TONE_COLOR, deltaTone, kpiMeta, type DeltaTone } from "@/components/dashboard/kpiConfig";
import { insightItems } from "@/components/dashboard/insights";
import ReproductiveFunnel from "@/components/dashboard/ReproductiveFunnel";
import ActivePipelineTable from "@/components/dashboard/ActivePipelineTable";
import AlertsPanel from "@/components/dashboard/AlertsPanel";
import FilterBar from "@/components/dashboard/FilterBar";
import { fmtDate, fmtNumber, humanizeDates } from "@/lib/format";
import { PREGNANCY_RATE_DEFINITION } from "@/lib/pregnancy";
import type {
  DashboardAlertItem,
  DashboardFunnelResponse,
  DashboardKpiResponse,
  DashboardPipelineRow,
  HomeItem,
} from "@/lib/types";
import { stateOf, type HomeState } from "./homeConfig";
import { useHomeQuery } from "./homeQuery";
import { useProgrammeData } from "./programmeData";

/**
 * The administrator's dashboard, laid out as the approved reference: the figures waiting, the programme's counts, the
 * funnel, the pregnancy rate, the trends, the changes and the pipeline. Every value is read from the server (the home
 * figures, the records counts, the funnel, the KPIs and the pipeline) or from the signed-in user. The thresholds and the
 * state rules live in homeConfig.ts and kpiConfig.ts; this file decides only how to show them.
 */

// ── Presentation tokens ─────────────────────────────────────────────────────────────────────────────

type Severity = "critical" | "warning" | "info" | "neutral";

/** Each severity's colours are the status tokens in index.css; the word on the card is what carries the meaning. */
const SEVERITY_STYLE: Record<Severity, { bg: string; border: string; fg: string }> = {
  critical: { bg: "var(--critical-bg)", border: "var(--critical-border)", fg: "var(--critical-fg)" },
  warning: { bg: "var(--warning-bg)", border: "var(--warning-border)", fg: "var(--warning-fg)" },
  info: { bg: "var(--info-bg)", border: "var(--info-border)", fg: "var(--info-fg)" },
  neutral: { bg: "var(--neutral-bg)", border: "var(--neutral-border)", fg: "var(--neutral-fg)" },
};

/** A figure's severity follows its state: urgent is critical, active is a warning, anything else is neutral. */
function severityOf(state: HomeState): Severity {
  if (state === "urgent") return "critical";
  if (state === "active") return "warning";
  return "neutral";
}

/** The accent of each programme category (the tile's icon and its line), as tokens in index.css. */
const CATEGORY = {
  donors: { icon: PawPrint, color: "var(--cat-teal)" },
  recipients: { icon: PawPrint, color: "var(--cat-sky)" },
  opu: { icon: Dna, color: "var(--cat-indigo)" },
  ivf: { icon: FlaskConical, color: "var(--cat-violet)" },
  embryos: { icon: Beaker, color: "var(--cat-mint)" },
  transfers: { icon: HeartPulse, color: "var(--cat-cobalt)" },
  pregnant: { icon: HeartPulse, color: "var(--cat-emerald)" },
  open: { icon: HeartPulse, color: "var(--cat-slate)" },
} as const;

/** The donut's colours: the resolved share is emerald, the remainder a pale track. */
const DONUT = { resolved: "#10B981", track: "#E2E8F0" };

/** The home figures the attention band shows, and the icon each one wears. */
const ATTENTION_ICONS: Record<string, LucideIcon> = {
  checks_overdue: Stethoscope,
  review_flags_open: ClipboardCheck,
  orders_open: ClipboardList,
};

const PIPELINE_ICONS: Record<string, LucideIcon> = {
  messages_waiting: MessageSquare,
  signups_waiting: UserPlus,
  transfers_this_week: HeartPulse,
  plans_for_action: CalendarClock,
};

/** The four KPIs in "Recent Trends", in the order they appear. Keys only: names and values come from the server. */
const TREND_KEYS = ["blastocyst_rate", "transferable_embryos", "transfers_completed", "pregnancy_rate"] as const;

/** The stage names of the two funnel tabs. The server's stage names; the tab only chooses which to show. */
const LAB_STAGES = ["Oocytes Recovered", "Mature Oocytes", "Cleaved Embryos", "Blastocysts", "Transferable Embryos"];
const OUTCOME_STAGES = ["Transfers", "Pregnancies", "Ongoing Pregnancies", "Live Births"];

// ── Small pieces ────────────────────────────────────────────────────────────────────────────────────

function greetingFor(hour: number): string {
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

/** A dashboard panel: the one card surface the page uses. */
function Panel({ title, action, className = "", children }: { title: ReactNode; action?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section className={`dash-card flex flex-col gap-4 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 className="text-base font-semibold dash-heading">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** A value and its label in the attention band. An unavailable figure says so; it is never shown as zero. */
function AttentionCard({ item, state }: { item: HomeItem; state: HomeState }) {
  const sev = SEVERITY_STYLE[severityOf(state)];
  const Icon = ATTENTION_ICONS[item.key] ?? ClipboardCheck;
  const detail = humanizeDates(item.detail ?? "");
  return (
    <Link
      to={item.link}
      data-state={state}
      className="ov-float ov-zoom group flex min-w-0 items-start gap-3 rounded-2xl border p-4 transition-transform hover:-translate-y-0.5 motion-reduce:transform-none"
      style={{ background: sev.bg, borderColor: sev.border, animationDelay: floatDelay(item.label) }}
    >
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/70" style={{ color: sev.fg }}>
        <Icon className="h-5 w-5" strokeWidth={1.75} aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-xs font-semibold uppercase tracking-wide" style={{ color: sev.fg }}>
          {item.label}
        </span>
        <span className="mt-1 block text-[28px] font-semibold leading-none tabular-nums dash-heading">
          {item.value === null ? "—" : fmtNumber(item.value)}
        </span>
        <span className="mt-2 line-clamp-2 block text-xs dash-muted" title={detail}>
          {detail}
        </span>
      </span>
      <ArrowRight className="mt-1 h-4 w-4 shrink-0 opacity-60 transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}

/** The laboratory QC status: a full-width strip. Unavailable is blue and says why; it is never a zero. */
function QcStrip({ item, state }: { item: HomeItem | undefined; state: HomeState | undefined }) {
  if (!item || !state) return null;
  const unavailable = state === "unavailable";
  const sev = SEVERITY_STYLE[unavailable ? "info" : severityOf(state)];
  return (
    <div
      data-state={state}
      className="flex flex-wrap items-center gap-3 rounded-2xl border px-4 py-3"
      style={{ background: sev.bg, borderColor: sev.border }}
    >
      <ShieldAlert className="h-5 w-5 shrink-0" style={{ color: sev.fg }} aria-hidden />
      <span className="text-sm font-semibold dash-heading">{item.label}</span>
      <span
        className="rounded-full border px-2.5 py-0.5 text-xs font-semibold"
        style={{ color: sev.fg, borderColor: sev.border, background: "var(--panel-bg)" }}
      >
        {unavailable ? "No data" : fmtNumber(item.value)}
      </span>
      <span className="min-w-0 flex-1 line-clamp-2 text-xs dash-muted" title={humanizeDates(item.detail ?? "")}>
        {humanizeDates(item.detail ?? "")}
      </span>
      <Link to={item.link} className="inline-flex items-center gap-1 text-xs font-semibold dash-heading">
        View records <ArrowRight className="h-3.5 w-3.5" aria-hidden />
      </Link>
    </div>
  );
}

/** One programme figure. A missing count shows a placeholder bar while it loads; a real zero shows as zero. */
function ProgrammeTile({ label, value, loading, color, icon: Icon, to }: { label: string; value: number | undefined; loading: boolean; color: string; icon: LucideIcon; to: string }) {
  return (
    <Link to={to} className="ov-float ov-zoom group flex flex-col gap-2 rounded-2xl border p-3.5 transition-transform hover:-translate-y-0.5 motion-reduce:transform-none" style={{ borderColor: "var(--panel-border)", background: "var(--panel-bg)", animationDelay: floatDelay(label) }}>
      <span className="flex items-center justify-between">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg" style={{ background: `color-mix(in srgb, ${color} 14%, white)`, color }}>
          <Icon className="h-4 w-4" strokeWidth={1.75} aria-hidden />
        </span>
        <ArrowUpRight className="h-3.5 w-3.5 opacity-40 transition-opacity group-hover:opacity-100" aria-hidden />
      </span>
      <span className="text-xs font-medium dash-muted">{label}</span>
      {loading ? (
        <Skeleton className="h-7 w-16" />
      ) : (
        <span className="text-[26px] font-semibold leading-none tabular-nums dash-heading">{value === undefined ? "—" : fmtNumber(value)}</span>
      )}
    </Link>
  );
}

/** A trend tile: the KPI's value, its change coloured by direction × polarity, and its sparkline when there is a line. */
function TrendTile({ kpi }: { kpi: DashboardKpiResponse["kpis"][number] | undefined }) {
  if (!kpi) return null;
  const meta = kpiMeta(kpi.key);
  const tone: DeltaTone = kpi.delta_direction ? deltaTone(kpi.delta_direction, meta.polarity, kpi.delta_clear ?? undefined) : "neutral";
  const value = kpi.value === null ? "—" : kpi.unit === "percent" ? `${kpi.value}%` : fmtNumber(kpi.value);
  const visible = kpi.sparkline.filter((p) => p.value !== null).length >= 2;
  return (
    <div className="ov-float ov-zoom flex min-w-0 flex-col gap-2 rounded-2xl border p-4" style={{ borderColor: "var(--panel-border)", animationDelay: floatDelay(kpi.label) }}>
      <span className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide dash-muted">{kpi.label}</span>
        {kpi.delta_pct !== null && kpi.delta_direction && (
          <span
            className="inline-flex shrink-0 items-center gap-0.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold"
            style={{ color: DELTA_TONE_COLOR[tone], borderColor: DELTA_TONE_COLOR[tone] }}
          >
            {kpi.delta_direction === "up" ? <ArrowUpRight className="h-3 w-3" aria-hidden /> : kpi.delta_direction === "down" ? <ArrowDownRight className="h-3 w-3" aria-hidden /> : null}
            {Math.abs(kpi.delta_pct).toFixed(1)}
            {kpi.unit === "percent" ? " pp" : "%"}
          </span>
        )}
      </span>
      <span className="text-[26px] font-semibold leading-none tabular-nums dash-heading">{value}</span>
      {visible && <Sparkline points={kpi.sparkline} color={ACCENT_STYLE[meta.accent].ink} />}
      <span className="text-[11px] dash-muted">{humanizeDates(kpi.comparison_label)}</span>
    </div>
  );
}

/** Pregnancy rate as a donut: the resolved share in emerald on a pale track. No rate, no ring. */
function PregnancyDonut({ pregnant, resolved }: { pregnant: number; resolved: number }) {
  const rate = pregnant / resolved;
  const data = [
    { name: "Pregnant", value: pregnant },
    { name: "Not pregnant", value: Math.max(0, resolved - pregnant) },
  ];
  return (
    <div className="relative h-44 w-44 shrink-0" role="img" aria-label={`Pregnancy rate (PC1) ${(rate * 100).toFixed(1)}% of ${fmtNumber(resolved)} resolved`}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" innerRadius="72%" outerRadius="100%" startAngle={90} endAngle={-270} stroke="none" isAnimationActive={false}>
            <Cell fill={DONUT.resolved} />
            <Cell fill={DONUT.track} />
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-[28px] font-semibold tabular-nums dash-heading">{(rate * 100).toFixed(1)}%</span>
        <span className="text-[11px] dash-muted">PC1 pregnancy rate</span>
      </div>
    </div>
  );
}

function Stat({ label, value, to }: { label: string; value: ReactNode; to?: string }) {
  const body = (
    <span className="flex flex-col gap-1 rounded-xl border p-3" style={{ borderColor: "var(--panel-border)", background: "var(--surface-bg)" }}>
      <span className="text-[11px] font-medium uppercase tracking-wide dash-muted">{label}</span>
      <span className="text-xl font-semibold tabular-nums dash-heading">{value}</span>
    </span>
  );
  return to ? <Link to={to}>{body}</Link> : body;
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────────

export interface AdminDashboardProps {
  filterBar: ComponentProps<typeof FilterBar>;
  kpis: DashboardKpiResponse | null;
  funnel: DashboardFunnelResponse | null;
  pipeline: DashboardPipelineRow[];
  alerts: DashboardAlertItem[];
  alertsError: boolean;
  loadError: string | null;
}

export default function AdminDashboard({ filterBar, kpis, funnel, pipeline, alerts, alertsError, loadError }: AdminDashboardProps) {
  const { user } = useAuth();
  const { farm, dateFrom, dateTo } = useWorkspace();
  const home = useHomeQuery();
  const programme = useProgrammeData({ showQc: false, showChecksDue: true });
  const [funnelTab, setFunnelTab] = useState<"lab" | "outcomes">("lab");

  const items = home.data?.items ?? [];
  const byKey = new Map(items.map((i) => [i.key, i]));
  const stateFor = (item: HomeItem) => stateOf(item.key, item.value, item.denominator != null);
  const attentionKeys = ["checks_overdue", "review_flags_open", "orders_open"];
  const attention = attentionKeys.map((k) => byKey.get(k)).filter((i): i is HomeItem => i !== undefined);
  const qc = byKey.get("qc_alerts_open");
  const pipelineItems = Object.keys(PIPELINE_ICONS).map((k) => byKey.get(k)).filter((i): i is HomeItem => i !== undefined);

  const kpiByKey = new Map((kpis?.kpis ?? []).map((k) => [k.key, k]));
  const changes = insightItems(kpis?.kpis ?? []);

  const k = programme.k;
  const rate = k && k.with_outcome >= MIN_RATE_N ? k.pregnant / k.with_outcome : null;
  const scope = [farm, dateFrom || dateTo ? `${dateFrom ? fmtDate(dateFrom) : "start"} – ${dateTo ? fmtDate(dateTo) : "today"}` : "all dates"]
    .filter(Boolean)
    .join(" · ");
  const name = user?.full_name || user?.username;

  const tiles = [
    { label: "Donors", value: programme.donors.data, loading: programme.donors.loading, ...CATEGORY.donors, to: "/animals?kind=donor" },
    { label: "Recipients", value: programme.recipients.data, loading: programme.recipients.loading, ...CATEGORY.recipients, to: "/animals?kind=recipient" },
    { label: "OPU sessions", value: programme.opu.data, loading: programme.opu.loading, ...CATEGORY.opu, to: "/opu" },
    { label: "IVF batches", value: programme.ivf.data, loading: programme.ivf.loading, ...CATEGORY.ivf, to: "/lab/batches" },
    { label: "Embryos recorded", value: programme.embryos.data, loading: programme.embryos.loading, ...CATEGORY.embryos, to: "/embryos" },
    { label: "Transfers", value: k?.total_transfers, loading: programme.chartsLoading, ...CATEGORY.transfers, to: "/transfers" },
    { label: "Pregnant (PC1)", value: k?.pregnant, loading: programme.chartsLoading, ...CATEGORY.pregnant, to: "/pregnancy?status=pregnant" },
    { label: "Not pregnant (PC1)", value: k?.open, loading: programme.chartsLoading, ...CATEGORY.open, to: "/pregnancy?status=not_pregnant" },
  ];

  return (
    <div className="space-y-5">
      {/* Header: the greeting from the signed-in user, the server's subtitle and date. */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          {name && <p className="text-sm font-medium dash-muted">{greetingFor(new Date().getHours())}</p>}
          <h1 className="text-[28px] font-semibold tracking-tight dash-heading">{name ? `${name}.` : home.data?.title ?? "Your home"}</h1>
          <p className="mt-1 max-w-3xl text-sm dash-muted">{home.data?.subtitle ?? "Loading what your role looks at first…"}</p>
        </div>
        <div className="flex items-end gap-4">
          <CattlePhoto className="hidden md:block" />
          <SampleEmbryo index={2} className="hidden lg:block" />
        {home.data && (
          <span className="flex items-center gap-2 rounded-2xl border px-4 py-2.5 text-xs dash-muted" style={{ borderColor: "var(--panel-border)", background: "var(--panel-bg)" }}>
            <CalendarClock className="h-4 w-4" aria-hidden />
            <span>
              <span className="block font-semibold dash-heading">As of {fmtDate(home.data.today)}</span>
              From server records
            </span>
          </span>
        )}
        </div>
      </header>

      {home.error && (
        <p role="alert" className="text-sm text-[#9d3730]">
          Your home could not be loaded: {home.error}
        </p>
      )}

      <FilterBar {...filterBar} />

      {loadError && <div className="rounded-2xl border p-4 text-sm text-[#9d3730]" style={{ borderColor: "var(--critical-border)", background: "var(--critical-bg)" }}>{loadError}</div>}

      {/* Needs your attention: the figures waiting, then the QC status underneath. */}
      <Panel title={<span className="flex items-center gap-2"><ClipboardCheck className="h-4 w-4" aria-hidden />Needs your attention</span>}>
        {home.loading && !home.data ? (
          <div className="grid gap-3 md:grid-cols-3">
            {[0, 1, 2].map((n) => <Skeleton key={n} className="h-28 rounded-2xl" />)}
          </div>
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {attention.map((item) => (
                <AttentionCard key={item.key} item={item} state={stateFor(item)} />
              ))}
            </div>
            <QcStrip item={qc} state={qc ? stateFor(qc) : undefined} />
          </>
        )}
        {(alertsError || alerts.length > 0) && (
          <div className="border-t pt-4" style={{ borderColor: "var(--panel-border)" }}>
            {alertsError ? <p role="alert" className="text-sm text-[#9d3730]">Alerts could not be loaded.</p> : <AlertsPanel alerts={alerts} />}
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Programme overview: the registry and the outcomes under the filters. */}
        <Panel className="xl:col-span-5" title="Programme overview" action={<span className="text-xs dash-muted">{scope}</span>}>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-2 2xl:grid-cols-4">
            {tiles.map((t) => (
              <ProgrammeTile key={t.label} label={t.label} value={t.value} loading={t.loading} color={t.color} icon={t.icon} to={t.to} />
            ))}
          </div>
        </Panel>

        {/* Reproductive funnel: the lab's production, or the pregnancy outcomes, one tab at a time. */}
        <Panel
          className="xl:col-span-7"
          title="Reproductive funnel"
          action={
            <div role="tablist" aria-label="Funnel" className="inline-flex rounded-xl border p-1" style={{ borderColor: "var(--panel-border)" }}>
              {(
                [
                  ["lab", "Lab production"],
                  ["outcomes", "Pregnancy outcomes"],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  role="tab"
                  aria-selected={funnelTab === id}
                  onClick={() => setFunnelTab(id)}
                  className="rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors"
                  style={funnelTab === id ? { background: "var(--brand)", color: "#ffffff" } : { color: "var(--neutral-fg)" }}
                >
                  {label}
                </button>
              ))}
            </div>
          }
        >
          <ReproductiveFunnel data={funnel} stageNames={funnelTab === "lab" ? LAB_STAGES : OUTCOME_STAGES} />
        </Panel>

        {/* Key performance: the pregnancy rate with its counts. No rate is shown as no rate, not as zero. */}
        <Panel className="xl:col-span-5" title="Key performance">
          {programme.chartsLoading ? (
            <Skeleton className="h-44 w-full" />
          ) : k && rate !== null ? (
            <div className="flex flex-wrap items-center gap-6">
              <PregnancyDonut pregnant={k.pregnant} resolved={k.with_outcome} />
              <div className="min-w-0 flex-1 space-y-3">
                <p className="text-sm dash-heading">
                  <span className="font-semibold">{fmtNumber(k.pregnant)}</span> of <span className="font-semibold">{fmtNumber(k.with_outcome)}</span> resolved
                </p>
                <p className="text-xs dash-muted">
                  {fmtNumber(programme.noResult)} without a result are excluded. {PREGNANCY_RATE_DEFINITION}
                </p>
                <div className="grid grid-cols-2 gap-2">
                  <Stat label="No result yet" value={fmtNumber(programme.noResult)} to="/pregnancy?status=no_result" />
                  <Stat label="Checks due" value={programme.ops.data ? fmtNumber(programme.ops.data.pregnancy_checks_due) : "—"} to="/pregnancy?status=due" />
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm dash-muted">
              {k ? "Not enough resolved outcomes for a pregnancy rate under these filters." : "The pregnancy rate could not be loaded."}
            </p>
          )}
        </Panel>

        {/* Recent trends: the KPIs' own sparklines and changes, against the previous period. */}
        <Panel className="xl:col-span-7" title="Recent trends" action={kpis?.kpis[0] ? <span className="text-xs dash-muted">{humanizeDates(kpis.kpis[0].comparison_label)}</span> : null}>
          {kpis ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {TREND_KEYS.map((key) => (
                <TrendTile key={key} kpi={kpiByKey.get(key)} />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {TREND_KEYS.map((key) => (
                <Skeleton key={key} className="h-36 rounded-2xl" />
              ))}
            </div>
          )}
        </Panel>

        {/* Pipeline and activity: what is waiting today, from the home figures. */}
        <Panel className="xl:col-span-5" title="Pipeline and activity">
          <div className="grid grid-cols-2 gap-3">
            {pipelineItems.map((item) => {
              const Icon = PIPELINE_ICONS[item.key];
              return (
                <Link key={item.key} to={item.link} className="flex items-center gap-3 rounded-xl border p-3" style={{ borderColor: "var(--panel-border)" }}>
                  <Icon className="h-4 w-4 shrink-0 dash-muted" strokeWidth={1.75} aria-hidden />
                  <span className="min-w-0">
                    <span className="block text-[11px] font-medium dash-muted">{item.label}</span>
                    <span className="block text-lg font-semibold tabular-nums dash-heading">{item.value === null ? "—" : fmtNumber(item.value)}</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </Panel>

        {/* What changed: only when there is a change to state. */}
        {changes.length > 0 && (
          <Panel className="xl:col-span-4" title="What changed">
            <ul className="space-y-3">
              {changes.map((c) => {
                const Arrow = c.direction === "up" ? ArrowUpRight : ArrowDownRight;
                return (
                  <li key={c.text} className="flex items-start gap-2.5 rounded-xl p-2.5 text-sm" style={{ background: "var(--surface-bg)" }}>
                    <Arrow className="mt-0.5 h-4 w-4 shrink-0" style={{ color: DELTA_TONE_COLOR[c.tone] }} aria-hidden />
                    <span className="dash-heading">{humanizeDates(c.text)}</span>
                  </li>
                );
              })}
            </ul>
          </Panel>
        )}

        <Panel className="xl:col-span-3" title="Active pipeline">
          <ActivePipelineTable rows={pipeline} />
        </Panel>
      </div>
    </div>
  );
}
