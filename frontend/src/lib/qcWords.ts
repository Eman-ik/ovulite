/**
 * A quality-control finding in plain words (owner, 25 November, DEC-149). It says what was seen, the usual range and how many
 * of the three methods agree, never why. A person's month is "worth reviewing", never better or worse (SRS FR7.27).
 */
export interface QcFinding {
  entity_type: string;
  entity_id: string;
  entity: string | null;
  severity: string;
  metric: string;
  metric_label: string | null;
  metric_value: number | null;
  expected_low: number | null;
  expected_high: number | null;
  is_rate: boolean | null;
  period: string | null;
  continues_to: string | null;
  methods: string[];
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function monthWords(period: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})$/.exec(period ?? "");
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : period ?? "an undated month";
}

export const qcFigure = (v: number | null, rate: boolean | null) => (v == null ? null : rate ? `${(v * 100).toFixed(1)}%` : v.toFixed(2));

export function usualRange(a: QcFinding): string | null {
  const low = qcFigure(a.expected_low, a.is_rate);
  const high = qcFigure(a.expected_high, a.is_rate);
  if (low && high) return `${low} to ${high}`;
  if (high) return `at most ${high}`;
  if (low) return `at least ${low}`;
  return null;
}

export function qcTitle(a: QcFinding): string {
  const who = a.entity_type === "programme" ? "The programme" : a.entity ?? a.entity_id;
  const what = (a.metric_label ?? a.metric.replace(/_/g, " ")).replace(/^./, (c) => c.toLowerCase());
  const v = a.metric_value;
  const way = a.entity_type === "operator" ? "worth reviewing"
    : v != null && a.expected_high != null && v > a.expected_high ? "higher than usual"
      : v != null && a.expected_low != null && v < a.expected_low ? "lower than usual" : "drifting slowly";
  const when = `${monthWords(a.period)}${a.continues_to ? ` to ${monthWords(a.continues_to)}` : ""}`;
  return `${who}: ${what} ${way}, ${when}`;
}

export function howSure(a: QcFinding): string {
  const n = a.methods.length;
  if (!n) return "One comparison signalled it.";
  return n >= 2 ? `${n} of the 3 methods agree: serious.` : "1 of the 3 methods signalled it: worth a look.";
}

/** Where to begin looking for each measure. Not a cause: the records do not say why. */
const WHERE: Record<string, string> = {
  pregnancy_rate: "What changed that month: protocol, fresh or frozen, the recipients chosen, the embryos, and whether results were entered late.",
  avg_cl_measure: "How the corpus luteum was measured, and which recipients were chosen.",
  avg_embryo_grade: "Who graded, and the batches the embryos came from.",
  opu_recovery: "The sessions and donors of that month, and how follicles and oocytes were counted.",
  maturation: "The maturation medium and lot, the hours and temperature, and the oocytes' quality.",
  cleavage: "The semen batch, the fertilization medium, and the incubator's log.",
  blastocyst: "The culture medium's lot, the incubator's log, and the oocytes' quality.",
};
export const whereToLook = (metric: string) => WHERE[metric] ?? "The records of that month.";
