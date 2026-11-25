import {
  Archive,
  Beaker,
  CalendarClock,
  CalendarHeart,
  ClipboardCheck,
  ClipboardList,
  Dna,
  FlaskConical,
  HeartPulse,
  MessageSquare,
  Microscope,
  ShieldAlert,
  Snowflake,
  Stethoscope,
  Syringe,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import api from "@/lib/api";
import { MetricCard } from "@/components/common/MetricCard";
import { fmtDate } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";
import type { HomeItem, RoleHomeResponse } from "@/lib/types";

/**
 * Each role's home (SRS FR7.11, FRONTEND_SPEC §3; DEC-107 step 12): the few figures that role looks at first, decided and
 * computed on the server (GET /dashboard/home, backend app/services/role_home.py). Each opens the records behind it. A
 * figure the server could not compute shows "—" and "no data" with the reason, never 0. The filters below do not apply here: it is
 * about today, or, for researchers, every record.
 */

const ICONS: Record<string, LucideIcon> = {
  messages_waiting: MessageSquare,
  signups_waiting: UserPlus,
  review_flags_open: ClipboardCheck,
  qc_alerts_open: ShieldAlert,
  checks_overdue: Stethoscope,
  checks_due: Stethoscope,
  transfers_this_week: HeartPulse,
  plans_for_action: CalendarClock,
  orders_open: ClipboardList,
  opu_sessions_today: Dna,
  batches_in_culture: FlaskConical,
  embryos_to_grade: Microscope,
  embryos_transferable: Beaker,
  bank_places: Snowflake,
  storage_ending: Archive,
  transfers_planned_today: CalendarClock,
  transfer_days: HeartPulse,
  recipients_in_sync: CalendarHeart,
  inseminations_awaiting: Syringe,
  pregnancy_first_check: Stethoscope,
  awaiting_result: CalendarClock,
  lost_to_follow_up: Archive,
  blastocyst_rate: FlaskConical,
};

/** Fewer results than this make a rate low evidence (FR7.7), as on the dashboard's KPI row. */
const LOW_EVIDENCE = 20;

const percent = (x: number) => `${(x * 100).toFixed(1)}%`;

function shown(item: HomeItem): { value: string | number | null; detail: string } {
  const detail = item.detail ?? "";
  if (item.denominator === undefined || item.denominator === null) return { value: item.value, detail };
  const k = item.numerator ?? 0;
  const n = item.denominator;
  if (n === 0) return { value: null, detail };
  const interval = item.ci_lower != null && item.ci_upper != null
    ? `; 95% interval ${percent(item.ci_lower)} to ${percent(item.ci_upper)}` : "";
  const low = n < LOW_EVIDENCE ? ` Fewer than ${LOW_EVIDENCE}: low evidence.` : "";
  return { value: percent(k / n), detail: `${k} of ${n}${interval}. ${detail}${low}` };
}

export default function RoleHome() {
  const home = useApiQuery<RoleHomeResponse>("dashboard/home", (signal) =>
    api.get<RoleHomeResponse>("/dashboard/home", { signal }).then((r) => r.data), { staleMs: 15_000 });
  const data = home.data;

  return (
    <section aria-label="Your home" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-semibold tracking-tight dash-heading">{data?.title ?? "Your home"}</h1>
          <p className="mt-1 max-w-3xl text-sm dash-muted">{data?.subtitle ?? "Loading what your role looks at first…"}</p>
        </div>
        {data && (
          <span className="rounded-full border border-[var(--border)] bg-[var(--card)] px-3 py-1.5 text-xs dash-muted">
            As of {fmtDate(data.today)}, from the records on the server
          </span>
        )}
      </div>
      {home.error && <p role="alert" className="text-sm text-[#9d3730]">Your home could not be loaded: {home.error}</p>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {(data?.items ?? []).map((item) => {
          const { value, detail } = shown(item);
          const attention = item.tone === "attention";
          return (
            <MetricCard
              key={item.key}
              label={item.label}
              value={value}
              icon={ICONS[item.key]}
              to={item.link}
              className={attention ? "border-l-4 !border-l-[#7a5a12]" : undefined}
              detail={
                <span data-home={item.key}>
                  {attention && <span className="font-semibold text-[#7a5a12]">Needs attention. </span>}
                  {detail}
                </span>
              }
            />
          );
        })}
        {home.loading && !data && [0, 1, 2, 3].map((n) => <MetricCard key={n} label="Loading" value={null} loading />)}
      </div>
    </section>
  );
}
