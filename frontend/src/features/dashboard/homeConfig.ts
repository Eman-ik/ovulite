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

/**
 * Everything the home page decides on its own: the thresholds that turn a figure into a state, the copy for each state,
 * and the icon for each figure. Nothing else in the home components is a number or a rule. A lab that wants "3 or more
 * overdue" to be urgent changes `urgentAbove` here, and the page follows.
 *
 * The figures and their wording come from the server (GET /dashboard/home); this file only says how to read them.
 */

export type HomeState = "urgent" | "active" | "info" | "unavailable" | "clear";

export interface HomeRule {
  /** A count above this is urgent. null: the figure is never urgent. */
  urgentAbove: number | null;
  /** The action offered while the figure is urgent. Omitted: no action. */
  actionLabel?: string;
}

/** Figures that are urgent when they are above a threshold. Any figure not listed here is never urgent. */
export const HOME_RULES: Record<string, HomeRule> = {
  checks_overdue: { urgentAbove: 0, actionLabel: "Review overdue checks" },
  plans_for_action: { urgentAbove: 0, actionLabel: "Review planned transfers" },
  qc_alerts_open: { urgentAbove: 0, actionLabel: "Review QC alerts" },
};

const NEVER_URGENT: HomeRule = { urgentAbove: null };

/** Fewer results than this make a rate low evidence (FR7.7), as on the dashboard's KPI row. */
export const LOW_EVIDENCE = 20;

/** Copy for each state. */
export const STATE_COPY = {
  urgent: "Needs attention.",
  active: "",
  info: "",
  unavailable: "Could not be computed.",
  clear: "",
};

/** The coloured edge of a card, by state. The colours are tokens in index.css (--state-*). */
export const STATE_BORDER: Record<HomeState, string> = {
  urgent: "border-l-4 !border-l-[var(--state-urgent)]",
  active: "border-l-4 !border-l-[var(--state-active)]",
  info: "border-l-4 !border-l-[var(--state-info)]",
  unavailable: "border-l-4 border-dashed !border-l-[var(--state-unavailable)]",
  clear: "",
};

/** The strip that lists the figures at zero, and the line shown when nothing needs doing. */
export const CLEAR_STRIP_TITLE = "Nothing pending";
export const CALM_TEXT = "Nothing pending right now.";

/** Order on the page: most urgent first. */
export const STATE_RANK: Record<HomeState, number> = { urgent: 0, active: 1, info: 2, unavailable: 3, clear: 4 };

export function ruleFor(key: string): HomeRule {
  return HOME_RULES[key] ?? NEVER_URGENT;
}

/**
 * The state of one figure. `value` is the number the page shows (a count, or a rate as a fraction), null when it could
 * not be computed. A rate is informational: it is shown with its counts, never counted as work waiting.
 */
export function stateOf(key: string, value: number | null, isRate: boolean): HomeState {
  if (value === null) return "unavailable";
  if (isRate) return "info";
  const { urgentAbove } = ruleFor(key);
  if (urgentAbove !== null && value > urgentAbove) return "urgent";
  return value > 0 ? "active" : "clear";
}

export const HOME_ICONS: Record<string, LucideIcon> = {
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
