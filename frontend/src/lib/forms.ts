/** Shared form helpers for the restructured write screens. */

export const inputCls =
  "h-10 w-full rounded-xl border border-[var(--border)] bg-white px-3 text-sm text-[var(--foreground)] placeholder:text-[#3F4758] aria-[invalid=true]:border-[#9d3730]";

/** "" or a whole number within [min, max]; returns an error message otherwise. */
export function intIn(v: string | undefined, min: number, max: number): string | undefined {
  if (!v?.trim()) return undefined;
  const n = Number(v);
  return Number.isInteger(n) && n >= min && n <= max ? undefined : `Enter a whole number from ${min} to ${max}.`;
}
