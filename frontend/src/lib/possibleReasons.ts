/**
 * Possible reasons for a transfer that did not end in a pregnancy (DEC-205): the types of
 * `GET /possible-reasons/...` and the words both screens use (the range bar is components/common/ReasonRange.tsx). The server decides what stands out
 * (`app/services/possible_reasons.py`); this only words it. Never a cause, and never "better" or "worse" for a person.
 */
export type ReasonKind = "open" | "lost";

export interface ReasonGroup {
  k: number;
  n: number;
  rate: number | null;
  low: number | null;
  high: number | null;
  verdict: "worse" | "better" | "no_clear_difference" | "too_few";
}

export interface ReasonItem {
  type: "rule" | "group" | "review";
  key: string;
  label: string;
  value: string | null;
  group?: ReasonGroup | null;
}

export interface ReasonBase {
  k: number;
  n: number;
  rate: number | null;
  groups_compared: number;
  groups_worse: number;
  by_chance: number;
}

export interface TransferReasons {
  transfer_id: number;
  et_label: string;
  kind: ReasonKind | null;
  kind_text: string | null;
  lost_as: string | null;
  items: ReasonItem[];
  facts: { key: string; label: string; value: string | null; group: ReasonGroup | null }[];
  missing: string[];
  grade: number | null;
  base: ReasonBase | null;
  quiet: { count: number; of: number } | null;
}

export interface ReasonsList {
  kind: ReasonKind;
  kind_text: string;
  base: ReasonBase;
  total: number;
  rules: number;
  quiet: number;
  worse: { key: string; label: string; value: string; transfers: number; review: boolean; group: ReasonGroup }[];
  farms: string[];
  transfers: {
    transfer_id: number;
    et_label: string;
    et_date: string | null;
    farm: string | null;
    recipient: string | null;
    embryo: string | null;
    lost_as: string | null;
    missing: string[];
    items: { type: ReasonItem["type"]; key: string; label: string; value: string | null }[];
  }[];
}

export const TECHNICIAN = "technician";

const pct = (v: number | null) => (v === null ? "—" : `${v.toFixed(1)}%`);

/** What the rate counts: the pregnancy rate at the first check, or the losses after a pregnant one. */
export function measureWords(kind: ReasonKind): string {
  return kind === "open" ? "pregnant at the first check" : "lost after a pregnant first check";
}

/** "17.8% pregnant at the first check (31 of 174; 95% range 12.8% to 24.2%), against 28.6% for the programme." */
export function groupLine(kind: ReasonKind, g: ReasonGroup, base: ReasonBase | null, technician = false): string {
  const whose = technician ? "Of this technician's transfers, " : "";
  const against = base?.rate != null ? `, against ${pct(base.rate)} for the programme` : "";
  return `${whose}${pct(g.rate)} ${measureWords(kind)} (${g.k} of ${g.n}; 95% range ${pct(g.low)} to ${pct(g.high)})${against}.`;
}

/** The comparison in words. A person's group is "worth reviewing", never better or worse (DEC-143). */
export function verdictWords(kind: ReasonKind, g: ReasonGroup | null, technician = false): string {
  if (!g) return "not recorded";
  if (g.verdict === "too_few") return "too few to compare (under 20 results)";
  if (technician) return g.verdict === "worse" ? "worth reviewing" : "nothing to review";
  if (g.verdict === "worse") return kind === "open" ? "clearly lower" : "clearly more losses";
  if (g.verdict === "better") return kind === "open" ? "clearly higher" : "clearly fewer losses";
  return "no clear difference";
}

/** The note under both screens: the programme's rate, how many groups were compared, and what chance alone gives. */
export function programmeNote(kind: ReasonKind, base: ReasonBase): string {
  const first = kind === "open"
    ? `In the programme ${pct(base.rate)} of transfers are pregnant at the first check (${base.k} of ${base.n}): most are not, so a transfer can fail with nothing out of place in its records.`
    : `Of ${base.n} pregnancies followed past the first check, ${pct(base.rate)} were lost (${base.k}).`;
  return `${first} ${base.groups_compared} groups with 20 results or more were compared; ${base.groups_worse} look clearly worse, and chance alone would give about ${base.by_chance}. Groups overlap (a medium, a sire and a month can be the same transfers), so one may stand for another.`;
}

/** The badge's words and look for each kind of item. */
export function itemBadge(kind: ReasonKind, item: Pick<ReasonItem, "type">): { text: string; className: string } {
  if (item.type === "rule") return { text: "Rule", className: "bg-[#35748a] text-white border-[#35748a]" };
  if (item.type === "review") return { text: "Worth reviewing", className: "bg-[#fbf1dc] text-[#7a5a12] border-[#e2c98f]" };
  return { text: kind === "open" ? "Lower rate" : "More losses", className: "bg-[#596070] text-white border-[#596070]" };
}
