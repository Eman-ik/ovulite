/**
 * The one place that turns a recorded pregnancy-check value into what a
 * screen shows. Every pregnancy badge, count and rate in the restructured
 * frontend goes through `readPregnancy()`.
 *
 * In this programme "Open" is the recorded word for a negative check (1st PC
 * Result is Open 340 / Pregnant 136 / blank 45 in the cleaned ET data, and
 * the model codes Open as 0). Blank is the genuinely unresolved case. The
 * master spec uses "Open" for *unresolved*; showing both meanings would put
 * one word on screen for two opposite states, so unresolved is shown as
 * "No result yet" and the word "Open" only ever appears as the recorded value.
 * See docs/FRONTEND_RESTRUCTURE.md §4.
 */

export type PregnancyStatus = "pregnant" | "not_pregnant" | "no_result" | "review" | "lost";

export interface PregnancyReading {
  status: PregnancyStatus;
  label: string;
  /** The value exactly as recorded; null when nothing was recorded. */
  recorded: string | null;
  /** True when the check belongs in a pregnancy-rate denominator. */
  resolved: boolean;
}

const LABELS: Record<PregnancyStatus, string> = {
  pregnant: "Pregnant",
  not_pregnant: "Not pregnant",
  no_result: "No result yet",
  review: "Needs review",
  lost: "Pregnancy lost",
};

// Negatives are tested before positives: "non pregnant" contains "pregnant".
const NEGATIVE = new Set(["open", "not pregnant", "non pregnant", "non-pregnant", "nonpregnant", "negative", "empty"]);
const POSITIVE = new Set(["pregnant", "positive", "confirmed pregnant"]);
const REVIEW = new Set(["recheck", "re-check", "review", "doubtful", "uncertain"]);
const LOST = new Set(["lost", "loss", "abortion", "aborted", "embryonic loss", "pregnancy lost"]);
const NO_RESULT = new Set(["", "pending", "not checked", "unchecked", "n/a", "na", "-"]);

export function readPregnancy(raw: string | null | undefined): PregnancyReading {
  const recorded = raw == null || raw.trim() === "" ? null : raw.trim();
  const key = (recorded ?? "").toLowerCase().replace(/\s+/g, " ");

  let status: PregnancyStatus;
  if (NO_RESULT.has(key)) status = "no_result";
  else if (NEGATIVE.has(key)) status = "not_pregnant";
  else if (POSITIVE.has(key)) status = "pregnant";
  else if (LOST.has(key)) status = "lost";
  else if (REVIEW.has(key)) status = "review";
  // An unrecognised value is not guessed at: it goes to review with the
  // original text kept, rather than being forced into a category.
  else status = "review";

  return {
    status,
    label: LABELS[status],
    recorded,
    resolved: status === "pregnant" || status === "not_pregnant",
  };
}

export interface PregnancyTally {
  pregnant: number;
  notPregnant: number;
  noResult: number;
  review: number;
  lost: number;
  /** Pregnant + not pregnant: the pregnancy-rate denominator. */
  resolved: number;
  /** Pregnant ÷ resolved, or null when nothing is resolved. Never 0 for "no data". */
  rate: number | null;
}

export function tallyPregnancy(values: Array<string | null | undefined>): PregnancyTally {
  const t = { pregnant: 0, notPregnant: 0, noResult: 0, review: 0, lost: 0 };
  for (const v of values) {
    const { status } = readPregnancy(v);
    if (status === "pregnant") t.pregnant += 1;
    else if (status === "not_pregnant") t.notPregnant += 1;
    else if (status === "no_result") t.noResult += 1;
    else if (status === "lost") t.lost += 1;
    else t.review += 1;
  }
  const resolved = t.pregnant + t.notPregnant;
  return { ...t, resolved, rate: resolved > 0 ? t.pregnant / resolved : null };
}

/** The formula, for tooltips and metric footnotes. */
export const PREGNANCY_RATE_DEFINITION =
  "Pregnant ÷ (Pregnant + Not pregnant). Transfers with no result yet, or a result that needs review, are left out of both.";
