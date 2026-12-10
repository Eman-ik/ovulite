import api, { fetchAllPages, fetchAllPagesIsolating } from "@/lib/api";
import { neighbours, reportSkipped } from "@/lib/skippedRecords";
import { useApiQuery } from "@/lib/useApiQuery";
import type {
  Client,
  Donor,
  DonorSummary,
  Embryo,
  EnrollmentSchedule,
  ETTransferDetail,
  IVFBatch,
  Laboratory,
  OPUSession,
  PaginatedResponse,
  Protocol,
  Recipient,
  Sire,
  Technician,
} from "@/lib/types";

/**
 * Typed reads shared by the restructured screens. Each list is fetched in
 * full (the API caps a page at 100) and cached, so the registry, farm and
 * pregnancy screens share one copy instead of each paging through it.
 *
 * Joins between these lists use foreign keys or keys the API derives from
 * them (a transfer's donor_tag comes from its embryo's donor), never a name
 * that merely looks the same.
 */

const LIST_STALE = 60_000;

function useList<T>(key: string | null, url: string, params: Record<string, unknown> = {}) {
  return useApiQuery<T[]>(key, (signal) => fetchAllPages<T>(url, params, 100, 50, signal), { staleMs: LIST_STALE });
}

/**
 * Every transfer. Read with fetchAllPagesIsolating because one row that fails
 * the API's response validation otherwise takes its whole page of 100 with it;
 * refused rows are reported to the shell's banner instead.
 */
export const useAllTransfers = () =>
  useApiQuery<ETTransferDetail[]>(
    "list:transfers",
    async (signal) => {
      const { items, skippedAt, missing } = await fetchAllPagesIsolating<ETTransferDetail>("/transfers/", {}, signal);
      reportSkipped("transfers", { count: missing, located: neighbours(items, skippedAt, (t) => t.transfer_id) });
      return items;
    },
    { staleMs: LIST_STALE }
  );
export const useAllDonors = (enabled = true) => useList<Donor>(enabled ? "list:donors" : null, "/donors/");
export const useAllClients = (enabled = true) => useList<Client>(enabled ? "list:clients" : null, "/clients/");
export const useAllSires = (enabled = true) => useList<Sire>(enabled ? "list:sires" : null, "/sires/");
export const useAllRecipients = () => useList<Recipient>("list:recipients", "/recipients/");
export const useAllEmbryos = () => useList<Embryo>("list:embryos", "/embryos/");
/**
 * Laboratory lists. A screen open to a role that does not read the lab (veterinarians, DEC-82) passes
 * `enabled = false` and nothing is requested; the API would refuse it.
 */
export const useAllOpuSessions = (enabled = true) => useList<OPUSession>(enabled ? "list:opu" : null, "/opu-sessions/");
export const useAllIvfBatches = (enabled = true) => useList<IVFBatch>(enabled ? "list:ivf" : null, "/ivf-batches/");
export const useAllTechnicians = (enabled = true) => useList<Technician>(enabled ? "list:technicians" : null, "/technicians/");
export const useAllProtocols = () => useList<Protocol>("list:protocols", "/protocols/");
/** Every registered site, deactivated ones included, so old records still resolve their site. */
export const useAllSites = () => useList<Laboratory>("list:sites", "/laboratories/", { include_inactive: true });

/** A record count without fetching the rows. */
export function useCount(key: string, url: string, params: Record<string, unknown> = {}) {
  return useApiQuery<number>(
    `count:${key}`,
    (signal) => api.get<PaginatedResponse<unknown>>(url, { params: { ...params, page: 1, page_size: 1 }, signal }).then((r) => r.data.total),
    { staleMs: LIST_STALE }
  );
}

export function useRecord<T>(key: string | null, url: string | null) {
  return useApiQuery<T>(key && url ? `rec:${key}` : null, (signal) => api.get<T>(url!, { signal }).then((r) => r.data));
}

/** A list endpoint filtered on the server, e.g. embryos?donor_id=3. */
export function useFilteredList<T>(key: string | null, url: string, params: Record<string, unknown>) {
  return useApiQuery<T[]>(key ? `list:${key}` : null, (signal) => fetchAllPages<T>(url, params, 100, 50, signal), { staleMs: LIST_STALE });
}

/** Synchronisation enrolments with their derived schedules. The API returns one status at a time. */
export const useEnrollments = (status: "Active" | "Completed" | "Withdrawn") =>
  useApiQuery<EnrollmentSchedule[]>(
    `vet/schedule:${status}`,
    (signal) => api.get<EnrollmentSchedule[]>("/vet/schedule", { params: { status }, signal }).then((r) => r.data),
    { staleMs: LIST_STALE }
  );

export const useDonorSummary = (donorId: number | null) =>
  useRecord<DonorSummary>(donorId ? `donor-summary:${donorId}` : null, donorId ? `/lab/donors/${donorId}/summary` : null);

/** SRS FR2.12 (migration 045): an entry of a controlled list. */
export interface ListItem { item_id: number; list_name: string; name: string; active: boolean; merged_into_id?: number | null; merged_reason?: string | null; added_for_order_id?: number | null }
export type ListName = "culture_medium" | "semen_supplier" | "breed";

/** The active entries of a controlled list, for a form's choices; the server refuses a value not on it. */
export const useControlledList = (listName: ListName, enabled = true) =>
  useApiQuery<ListItem[]>(
    enabled ? `list:controlled:${listName}` : null,
    (signal) => api.get<ListItem[]>(`/lists/${listName}`, { signal }).then((r) => r.data),
    { staleMs: LIST_STALE }
  );

/** A line of an open client order that laboratory work can serve (GET /orders/open-lines, DEC-172). */
export interface OpenOrderLine {
  line_id: number;
  order_id: number;
  label: string;
  client_name: string | null;
  purpose: string | null;
  donor_tag: string | null;
  sire_name: string | null;
  // What the laboratory's and the transfer's forms fill from the order (DEC-174).
  donor_id?: number | null;
  sire_id?: number | null;
  donor_breed?: string | null;
  sire_breed?: string | null;
  recipient_breed?: string | null;
}

export const useOpenOrderLines = (enabled = true) =>
  useApiQuery<OpenOrderLine[]>(enabled ? "list:order-open-lines" : null,
    (signal) => api.get<OpenOrderLine[]>("/orders/open-lines", { signal }).then((r) => r.data));

/** What an OPU session or IVF batch answer carries about the order line it serves (migration 061). */
export interface OrderLinked { order_line_id?: number | null; order_label?: string | null; order_id?: number | null }

/** The order line a record serves, linked to its order with the line open; null when it serves none. */
export const orderLineHref = (r: OrderLinked) =>
  r.order_id != null && r.order_line_id != null ? `/orders/${r.order_id}?line=${r.order_line_id}` : null;
