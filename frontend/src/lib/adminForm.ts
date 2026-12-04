/** Helpers of the administrators' forms (Users & Roles, Farms & clients › Sites); the components are in
 * components/common/AdminUi.tsx (DEC-167). */

/** The server's refusal as text: its detail, or the first validation message. */
export function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  return err instanceof Error ? err.message : "Request failed";
}

export const inputClass =
  "h-10 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-3 text-sm text-[var(--foreground)]";
