import { Link } from "react-router-dom";
import { useAuth } from "@/contexts/auth";
import { MetricCard } from "@/components/common/MetricCard";
import { Skeleton } from "@/components/common/states";
import { SMALL_SAMPLE } from "@/lib/chartPalette";
import { fmtDate, humanizeDates } from "@/lib/format";
import type { HomeItem } from "@/lib/types";
import { useHomeQuery } from "./homeQuery";
import {
  CALM_TEXT,
  CLEAR_STRIP_TITLE,
  HOME_ICONS,
  STATE_BORDER,
  STATE_COPY,
  STATE_RANK,
  ruleFor,
  stateOf,
  type HomeState,
} from "./homeConfig";

/**
 * Each role's home (SRS FR7.11, FRONTEND_SPEC §3; DEC-107 step 12). The server computes every figure (GET /dashboard/home,
 * backend app/services/role_home.py); this page only reads them. The state of each figure, the thresholds and the copy are
 * in homeConfig.ts. Urgent figures come first, then active, then rates, then figures that could not be computed. Figures at
 * zero are listed in one strip, and when nothing needs doing the page says so and nothing else.
 */

interface Card {
  item: HomeItem;
  state: HomeState;
  /** The number the state was decided on: a count, or a rate as a fraction. */
  numeric: number | null;
  display: string | number | null;
  detail: string;
}

const percent = (x: number) => `${(x * 100).toFixed(1)}%`;

function resolve(item: HomeItem): Card {
  const detail = item.detail ?? "";
  if (item.denominator == null) {
    return { item, state: stateOf(item.key, item.value, false), numeric: item.value, display: item.value, detail };
  }
  const n = item.denominator;
  if (n === 0) return { item, state: "unavailable", numeric: null, display: null, detail };
  const k = item.numerator ?? 0;
  const fraction = k / n;
  const interval = item.ci_lower != null && item.ci_upper != null
    ? `; 95% interval ${percent(item.ci_lower)} to ${percent(item.ci_upper)}` : "";
  const low = n < SMALL_SAMPLE ? ` Fewer than ${SMALL_SAMPLE}: low evidence.` : "";
  return {
    item,
    state: stateOf(item.key, fraction, true),
    numeric: fraction,
    display: percent(fraction),
    detail: `${k} of ${n}${interval}. ${detail}${low}`,
  };
}

/** "pregnancy checks overdue" from "Pregnancy checks overdue": the label's first letter lower-cased, the rest kept. */
const lowerFirst = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);

const greeting = () => {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
};

function HomeCard({ card }: { card: Card }) {
  const { item, state, display, detail } = card;
  const Icon = HOME_ICONS[item.key];
  return (
    <div data-state={state} className="h-full">
      <MetricCard
        label={item.label}
        value={display}
        icon={Icon}
        to={item.link}
        className={STATE_BORDER[state] || undefined}
        detail={
          // Two lines at most; the full sentence is on hover and for screen readers.
          <span data-home={item.key} className="line-clamp-2" title={humanizeDates(detail)}>
            {state === "urgent" && <span className="font-semibold text-[var(--state-urgent)]">{STATE_COPY.urgent} </span>}
            {state === "unavailable" && <span className="font-semibold">{STATE_COPY.unavailable} </span>}
            {humanizeDates(detail)}
          </span>
        }
      />
    </div>
  );
}

export default function RoleHome() {
  const { user } = useAuth();
  const home = useHomeQuery();
  const data = home.data;

  const cards = (data?.items ?? []).map(resolve);
  const live = cards.filter((c) => c.state !== "clear").sort((a, b) => STATE_RANK[a.state] - STATE_RANK[b.state]);
  const clear = cards.filter((c) => c.state === "clear");

  // The summary is built from the figures that are actually waiting, so it never names a figure that is zero.
  const waiting = live.filter((c) => c.state === "urgent" || c.state === "active");
  const summary = waiting.length > 0
    ? new Intl.ListFormat("en-GB", { style: "long", type: "conjunction" }).format(
        waiting.map((c) => `${(c.numeric ?? 0).toLocaleString("en-GB")} ${lowerFirst(c.item.label)}`),
      ) + "."
    : null;
  const actions = live.filter((c) => c.state === "urgent" && ruleFor(c.item.key).actionLabel);
  const name = user?.full_name || user?.username;

  return (
    <section aria-label="Your home" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          {name && <p className="text-sm font-medium dash-muted">{greeting()}, {name}.</p>}
          <h1 className="mt-1 text-[26px] font-semibold tracking-tight dash-heading">{data?.title ?? "Your home"}</h1>
          {data?.subtitle && <p className="mt-1 max-w-3xl text-sm dash-muted">{data.subtitle}</p>}
        </div>
        {data && (
          <span className="rounded-full border border-[var(--border)] bg-[var(--card)] px-3 py-1.5 text-xs dash-muted">
            As of {fmtDate(data.today)}, from the records on the server
          </span>
        )}
      </div>

      {home.error && (
        <p role="alert" className="text-sm text-[#9d3730]">
          Your home could not be loaded: {home.error}
        </p>
      )}

      {home.loading && !data && (
        <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(240px,1fr))]" aria-busy="true">
          {[0, 1, 2, 3].map((n) => (
            <div key={n} className="dash-card !p-4">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="mt-4 h-8 w-20" />
            </div>
          ))}
        </div>
      )}

      {summary && <p className="text-sm text-[var(--foreground)]">{summary}</p>}

      {actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {actions.map((c) => (
            <Link
              key={c.item.key}
              to={c.item.link}
              className="rounded-md bg-[var(--sidebar-active)] px-3 py-1.5 text-xs font-semibold text-[var(--sidebar-active-text)]"
            >
              {ruleFor(c.item.key).actionLabel}
            </Link>
          ))}
        </div>
      )}

      {data && live.length === 0 && clear.length > 0 && <p className="text-sm dash-muted">{CALM_TEXT}</p>}

      {live.length > 0 && (
        <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(240px,1fr))]">
          {live.map((c) => (
            <HomeCard key={c.item.key} card={c} />
          ))}
        </div>
      )}

      {live.length > 0 && clear.length > 0 && (
        <section aria-label={CLEAR_STRIP_TITLE} data-state="clear" className="dash-card !p-3">
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#3F4758]">{CLEAR_STRIP_TITLE}</p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {clear.map((c) => (
              <li key={c.item.key}>
                <Link to={c.item.link} className="inline-block rounded-full border border-[var(--border)] px-3 py-1 text-xs text-[var(--foreground)]">
                  {c.item.label}: 0
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
