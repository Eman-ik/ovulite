import { useMemo } from "react";
import { useAllTransfers } from "@/lib/resources";

/**
 * A transfer is known by its ET number, the number on the clinic's transfer register. transfer_id is the database
 * key: it stays in URLs and API calls but is never shown as if it were the ET number. The two differ for imported
 * records (ET 278 is transfer_id 1209), so showing the id points people at the wrong animal.
 */
type HasEtNumber = { et_number?: number | null; transfer_id: number | string };

/** "ET 278", or, for a record with no ET number, a label that cannot be mistaken for one. */
export function etLabel(t: HasEtNumber): string {
  return t.et_number != null ? `ET ${t.et_number}` : `Transfer record ${t.transfer_id} (no ET number)`;
}

/** ET numbers by transfer_id, for records that carry only the id. Shares the cached transfer list. */
export function useEtNumbers(): Map<number, number | null> | undefined {
  const transfers = useAllTransfers();
  return useMemo(
    () => (transfers.data ? new Map(transfers.data.map((t) => [t.transfer_id, t.et_number ?? null])) : undefined),
    [transfers.data]
  );
}

/** etLabel for a bare transfer_id, through the map; "ET …" while the map loads. */
export function etLabelFor(transferId: number | string, etNumbers: Map<number, number | null> | undefined): string {
  if (!etNumbers) return "ET …";
  const id = Number(transferId);
  if (!etNumbers.has(id)) return `Transfer record ${id}`;
  return etLabel({ transfer_id: id, et_number: etNumbers.get(id) ?? null });
}
