/**
 * Reading a case's canonical record (case_metadata.data) for display.
 *
 * Imported records hold nested values (the workbook source) and review flags: questions the source records
 * leave open, which the importer records instead of resolving.
 */

export type ReviewFlag = { kind: string; detail: string; status: string };

export const FLAG_LABELS: Record<string, string> = {
  pc1_pregnant_pc2_open: "Pregnant at PC1, open at PC2",
  client_report_differs: "Client report differs from the transfer register",
  ambiguous_client: "Client name is ambiguous",
  recorded_differently: "Recorded differently in two places",
  abort_date_not_in_register: "Abort date on the treatment log only",
  embryo_stage_two_values: "Embryo stage recorded as two values",
};

export const flagLabel = (kind: string) => FLAG_LABELS[kind] ?? kind.replaceAll("_", " ");

export function reviewFlags(record: Record<string, unknown> | null | undefined): ReviewFlag[] {
  const flags = record?.review_flags;
  return Array.isArray(flags)
    ? flags.filter((f): f is ReviewFlag => !!f && typeof f === "object" && "kind" in f && "detail" in f)
    : [];
}

export function formatRecordValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map(formatRecordValue).join("; ");
  if (value && typeof value === "object") {
    return Object.entries(value)
      .filter(([, v]) => v !== null && v !== undefined)
      .map(([k, v]) => `${k.replaceAll("_", " ")}: ${formatRecordValue(v)}`)
      .join(" · ");
  }
  return String(value);
}

/** Fields worth listing: set, not empty, and not the review flags (shown on their own). */
export const recordEntries = (record: Record<string, unknown>) =>
  Object.entries(record).filter(
    ([key, value]) => key !== "review_flags" && value !== null && value !== undefined && !(Array.isArray(value) && !value.length),
  );
