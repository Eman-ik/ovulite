/**
 * Display formatting. A value that was not recorded renders as "—", never as 0, because a zero is a claim about
 * the animal and a gap is not. A rate with nothing to count is "—" with "no data" (SRS FR7.21, Phase 4e).
 */

export const NOT_RECORDED = "—";
/** SRS FR7.21: a rate or metric with nothing to count. */
export const NO_DATA = "— (no data)";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/**
 * "2025-12-12" → "12 Dec 2025". Date-only strings are split rather than
 * passed to `new Date()`, which would read them as UTC midnight and show the
 * previous day west of Greenwich.
 */
export function fmtDate(value: string | null | undefined): string {
  if (!value) return NOT_RECORDED;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!m) return value;
  const [, y, mo, d] = m;
  return `${Number(d)} ${MONTHS[Number(mo) - 1] ?? mo} ${y}`;
}

export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return NOT_RECORDED;
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return value;
  const hh = String(dt.getHours()).padStart(2, "0");
  const mm = String(dt.getMinutes()).padStart(2, "0");
  return `${dt.getDate()} ${MONTHS[dt.getMonth()]} ${dt.getFullYear()}, ${hh}:${mm}`;
}

export function fmtNumber(value: number | string | null | undefined, digits = 0): string {
  if (value == null || value === "") return NOT_RECORDED;
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return String(value);
  return n.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** A rate held as a 0–1 fraction. */
export function fmtFraction(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return NO_DATA;
  return `${(value * 100).toFixed(digits)}%`;
}

/** A rate held as 0–100. */
export function fmtPercent(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return NO_DATA;
  return `${value.toFixed(digits)}%`;
}

/** "12 of 40" with the rate, or "— (no data)" when there is no denominator. */
export function fmtRatio(k: number, n: number, digits = 1): string {
  if (n <= 0) return NO_DATA;
  return `${((k / n) * 100).toFixed(digits)}% (${k.toLocaleString("en-GB")} of ${n.toLocaleString("en-GB")})`;
}

export function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** True when an ISO date falls within [from, to]; open ends always match. */
export function inDateRange(value: string | null | undefined, from?: string, to?: string): boolean {
  if (!from && !to) return true;
  if (!value) return false;
  const d = value.slice(0, 10);
  if (from && d < from) return false;
  if (to && d > to) return false;
  return true;
}
