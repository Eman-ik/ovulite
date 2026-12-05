import { useState, type ComponentProps, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import {
  ArrowDownRight,
  ArrowUpRight,
  Beaker,
  CalendarClock,
  Dna,
  FlaskConical,
  HeartPulse,
  PawPrint,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/contexts/auth";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import { InfoTip } from "@/components/common/InfoTip";
import { SampleEmbryo } from "@/components/common/SampleEmbryo";
import { CattlePhoto } from "@/components/common/CattlePhoto";
import { floatDelay } from "@/lib/motion";
import { MIN_RATE_N } from "@/components/common/PregnancySummary";
import { Skeleton } from "@/components/common/states";
import { Sparkline } from "@/components/dashboard/KpiCard";
import { ACCENT_STYLE, DELTA_TONE_COLOR, deltaTone, kpiMeta, type DeltaTone } from "@/components/dashboard/kpiConfig";
import ReproductiveFunnel from "@/components/dashboard/ReproductiveFunnel";
import ActivePipelineTable from "@/components/dashboard/ActivePipelineTable";
import FilterBar from "@/components/dashboard/FilterBar";
import { fmtDate, fmtNumber, humanizeDates } from "@/lib/format";
import { PREGNANCY_RATE_DEFINITION } from "@/lib/pregnancy";
import type {
  DashboardFunnelResponse,
  DashboardKpiResponse,
  DashboardOperationsResponse,
  DashboardPipelineRow,
} from "@/lib/types";
import { useHomeQuery } from "./homeQuery";

/**
 * The administrator's dashboard, laid out as the approved reference: the figures waiting, the programme's counts, the
 * funnel, the pregnancy rate, the trends, the changes and the pipeline. Every value is read from the server (the home
 * figures, the records counts, the funnel, the KPIs and the pipeline) or from the signed-in user. The thresholds and the
 * state rules live in homeConfig.ts and kpiConfig.ts; this file decides only how to show them.
 */

// ── Presentation tokens ─────────────────────────────────────────────────────────────────────────────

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
  loadError: string | null;
}

export default function AdminDashboard({ filterBar, kpis, funnel, pipeline, loadError }: AdminDashboardProps) {
  const { user } = useAuth();
  const home = useHomeQuery();
  const [funnelTab, setFunnelTab] = useState<"lab" | "outcomes">("lab");

  const kpiByKey = new Map((kpis?.kpis ?? []).map((k) => [k.key, k]));

  // Every panel reads one scope: the filter bar's filters in the window the server resolved for them. The counts and the
  // pregnancy rate come with the KPIs (`scope`), from the same records as the trends and the funnel (owner, 5 December).
  const counts = kpis?.scope ?? null;
  const countsLoading = !kpis && !loadError;
  const farm = filterBar.filters.farm_location;
  const ops = useApiQuery<DashboardOperationsResponse>(`dashboard/operations:${farm ?? ""}`, (signal) =>
    api.get<DashboardOperationsResponse>("/dashboard/operations", { params: { farm_location: farm }, signal }).then((r) => r.data)
  );
  const rate = counts && counts.with_result >= MIN_RATE_N ? counts.pregnant / counts.with_result : null;
  const scope = [farm, kpis ? `${fmtDate(kpis.date_from)} – ${fmtDate(kpis.date_to)}` : null].filter(Boolean).join(" · ");
  const name = user?.full_name || user?.username;

  const tiles = [
    { label: "Donors", value: counts?.donors, ...CATEGORY.donors, to: "/animals?kind=donor" },
    { label: "Recipients", value: counts?.recipients, ...CATEGORY.recipients, to: "/animals?kind=recipient" },
    { label: "OPU sessions", value: counts?.opu_sessions, ...CATEGORY.opu, to: "/opu" },
    { label: "IVF batches", value: counts?.ivf_batches, ...CATEGORY.ivf, to: "/lab/batches" },
    { label: "Embryos recorded", value: counts?.embryos, ...CATEGORY.embryos, to: "/embryos" },
    { label: "Transfers", value: counts?.transfers, ...CATEGORY.transfers, to: "/transfers" },
    { label: "Pregnant (PC1)", value: counts?.pregnant, ...CATEGORY.pregnant, to: "/pregnancy?status=pregnant" },
    { label: "Not pregnant (PC1)", value: counts?.not_pregnant, ...CATEGORY.open, to: "/pregnancy?status=not_pregnant" },
  ];

  return (
    <div className="space-y-5">
      {/* Header: the greeting from the signed-in user, the server's subtitle and date. */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 bg-transparent">
          {name && <p className="text-sm font-medium text-white">{greetingFor(new Date().getHours())}</p>}
          <h1 className="text-[28px] font-semibold tracking-tight text-white">{name ? `${name}.` : home.data?.title ?? "Your home"}</h1>
          <p className="mt-1 max-w-3xl text-sm text-white">{home.data?.subtitle ?? "Loading what your role looks at first…"}</p>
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

      {/* The attention band, the pipeline tiles and "What changed" were removed at the owner's word (CHANGES_WANTED #2, #8, #9;
         DEC-167): the bell lists what waits; the active pipeline stays. */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Programme overview: the records and the outcomes under the filters, in the window shown. */}
        <Panel
          className="xl:col-span-5"
          title={
            <span className="inline-flex items-center gap-1.5">
              Programme overview
              <InfoTip label="What the programme overview counts">
                Counted under the filters above, in the window shown: the donors of its OPU sessions, the recipients of its
                transfers, and its OPU sessions, IVF batches, embryos (by OPU date) and transfers. The pregnancy rate, the
                trends and the funnel are computed from the same records.
              </InfoTip>
            </span>
          }
          action={<span className="text-xs dash-muted">{scope}</span>}
        >
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-2 2xl:grid-cols-4">
            {tiles.map((t) => (
              <ProgrammeTile key={t.label} label={t.label} value={t.value} loading={countsLoading} color={t.color} icon={t.icon} to={t.to} />
            ))}
          </div>
        </Panel>

        {/* Reproductive funnel: the lab's production, or the pregnancy outcomes, one tab at a time. */}
        <Panel
          className="xl:col-span-7 bg-white"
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
        <Panel className="xl:col-span-5 bg-white" title="Key performance">
          {countsLoading ? (
            <Skeleton className="h-44 w-full" />
          ) : counts && rate !== null ? (
            <div className="flex flex-wrap items-center gap-6">
              <PregnancyDonut pregnant={counts.pregnant} resolved={counts.with_result} />
              <div className="min-w-0 flex-1 space-y-3">
                <p className="text-sm dash-heading">
                  <span className="font-semibold">{fmtNumber(counts.pregnant)}</span> of <span className="font-semibold">{fmtNumber(counts.with_result)}</span> resolved
                </p>
                <p className="text-xs dash-muted">
                  {fmtNumber(counts.no_result)} without a result are excluded. {PREGNANCY_RATE_DEFINITION}
                </p>
                <div className="grid grid-cols-2 gap-2">
                  <Stat label="No result yet" value={fmtNumber(counts.no_result)} to="/pregnancy?status=no_result" />
                  <Stat label="Checks due" value={ops.data ? fmtNumber(ops.data.pregnancy_checks_due) : "—"} to="/pregnancy?status=due" />
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm dash-muted">
              {counts ? "Not enough resolved outcomes for a pregnancy rate under these filters." : "The pregnancy rate could not be loaded."}
            </p>
          )}
        </Panel>

        {/* Recent trends: the KPIs' own sparklines and changes, against the previous period. */}
        <Panel className="xl:col-span-7 bg-white" title="Recent trends" action={kpis?.kpis[0] ? <span className="text-xs dash-muted">{humanizeDates(kpis.kpis[0].comparison_label)}</span> : null}>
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

        <Panel className="xl:col-span-12" title="Active pipeline">
          <ActivePipelineTable rows={pipeline} />
        </Panel>
      </div>
    </div>
  );
}
