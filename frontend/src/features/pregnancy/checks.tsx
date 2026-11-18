import type { Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { PregnancyBadge } from "@/components/common/StatusBadge";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import type { ETTransferDetail, PregnancyCheck } from "@/lib/types";
import { etLabel } from "@/lib/etNumber";

/**
 * Every pregnancy check for a transfer, one row each: the checks in the pregnancy-check log, and PC1 and PC2 as
 * recorded on the transfer row when the log does not already hold them. The import copied each transfer's PC1 and PC2
 * into the log, so 742 imported transfers showed their PC1 twice (DEC-107 step 16); a field row now shows only when
 * no logged check has its date and result, as the case history reads them (backend app/services/case_history.py).
 * Rows are never merged or overwritten, so a later loss sits beside, not over, an earlier positive result.
 */
export interface CheckRow {
  key: string;
  transferId: number;
  /** The register's ET number; transferId is the database key used for links. */
  etNumber: number | null;
  etDate: string | null;
  label: string;
  date: string | null;
  daysAfterEt: number | null;
  result: string | null;
  method: string | null;
  technician: string | null;
  notes: string | null;
  source: string;
}

export function daysBetween(a: string | null | undefined, b: string | null | undefined): number | null {
  if (!a || !b) return null;
  return Math.round((Date.parse(b.slice(0, 10)) - Date.parse(a.slice(0, 10))) / 86_400_000);
}

export function buildCheckRows(t: ETTransferDetail, logged: PregnancyCheck[] = []): CheckRow[] {
  // A field already in the log: the same day and the same result, as readPregnancy() reads both.
  const inLog = (date: string | null | undefined, result: string | null | undefined) =>
    Boolean(date) && logged.some((c) => c.check_date === date && readPregnancy(c.result).label === readPregnancy(result).label);
  const rows: CheckRow[] = [];
  if (!logged.length || ((t.pc1_date || t.pc1_result) && !inLog(t.pc1_date, t.pc1_result))) {
    rows.push({
      key: `${t.transfer_id}-pc1`, transferId: t.transfer_id, etNumber: t.et_number ?? null, etDate: t.et_date, label: "PC1", date: t.pc1_date ?? null,
      daysAfterEt: daysBetween(t.et_date, t.pc1_date), result: t.pc1_result, method: null, technician: null, notes: null, source: "Transfer record",
    });
  }
  if ((t.pc2_result || t.pc2_date) && !inLog(t.pc2_date, t.pc2_result)) {
    rows.push({
      key: `${t.transfer_id}-pc2`, transferId: t.transfer_id, etNumber: t.et_number ?? null, etDate: t.et_date, label: "PC2", date: t.pc2_date ?? null,
      daysAfterEt: daysBetween(t.et_date, t.pc2_date), result: t.pc2_result ?? null, method: null, technician: null, notes: null, source: "Transfer record",
    });
  }
  const ordered = [...logged].sort((a, b) => (a.check_date < b.check_date ? -1 : a.check_date > b.check_date ? 1 : a.check_id - b.check_id));
  ordered.forEach((c, i) => {
    rows.push({
      key: `${t.transfer_id}-chk-${c.check_id}`, transferId: t.transfer_id, etNumber: t.et_number ?? null, etDate: t.et_date,
      label: `Check ${i + 1}`, date: c.check_date,
      daysAfterEt: c.days_post_transfer, result: c.result, method: c.method, technician: c.technician_name,
      notes: c.implausible_offset ? `Date looks implausible for this transfer.${c.notes ? ` ${c.notes}` : ""}` : c.notes, source: "Pregnancy check log",
    });
  });
  return rows;
}

export const checkColumns = (hide: string[] = []): Column<CheckRow>[] =>
  (
    [
      { key: "transfer", header: "Transfer", value: (c) => c.etNumber, cell: (c) => <EntityLink to={paths.transfer(c.transferId)}>{etLabel({ transfer_id: c.transferId, et_number: c.etNumber })}</EntityLink> },
      { key: "check", header: "Check", value: (c) => c.label },
      { key: "date", header: "Date", value: (c) => c.date, cell: (c) => (c.date ? fmtDate(c.date) : null) },
      { key: "days", header: "Days after ET", align: "right", value: (c) => c.daysAfterEt },
      { key: "result", header: "Result", value: (c) => readPregnancy(c.result).label, cell: (c) => <PregnancyBadge value={c.result} /> },
      { key: "method", header: "Method", value: (c) => c.method },
      { key: "technician", header: "By", value: (c) => c.technician },
      { key: "source", header: "Recorded in", value: (c) => c.source, hidden: true },
      { key: "notes", header: "Notes", value: (c) => c.notes, hidden: true },
    ] satisfies Column<CheckRow>[]
  ).filter((c) => !hide.includes(c.key));
