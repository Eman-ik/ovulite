import { useMemo } from "react";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { inDateRange } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { tallyPregnancy, type PregnancyTally } from "@/lib/pregnancy";
import { useAllOpuSessions, useAllRecipients, useAllSites, useAllTransfers } from "@/lib/resources";
import type { ETTransferDetail, Laboratory, OPUSession, Recipient } from "@/lib/types";

/**
 * A farm here is either a registered site (laboratories table) or a
 * farm_location string recorded on transfers, recipients and OPU sessions.
 * The two are kept apart: a site called "DZF Farm" and records saying "DZF"
 * may be the same place, but nothing in the data says so, so they are not
 * merged by name.
 */

export interface FarmRecords {
  transfers: ETTransferDetail[];
  recipients: Recipient[];
  opu: OPUSession[];
  tally: PregnancyTally;
  firstDate: string | null;
  lastDate: string | null;
}

export interface LocationRow extends FarmRecords {
  name: string;
  /** The registered farm of this name, when there is one (a farm made with a client may have no records yet). */
  site?: Laboratory;
}

/** A farm's name as the server matches it: any letter case, no spaces around (app/services/farms.py). */
const farmKey = (name: string) => name.trim().toLowerCase();

export interface SiteRow extends FarmRecords {
  site: Laboratory;
}

function summarise(transfers: ETTransferDetail[], recipients: Recipient[], opu: OPUSession[]): FarmRecords {
  const dates = [...transfers.map((t) => t.et_date), ...opu.map((o) => o.opu_date)].filter(Boolean).sort();
  return {
    transfers,
    recipients,
    opu,
    tally: tallyPregnancy(transfers.map((t) => t.pc1_result)),
    firstDate: dates[0] ?? null,
    lastDate: dates[dates.length - 1] ?? null,
  };
}

/** All farm records, with the topbar date range applied to transfers and OPU sessions. */
export function useFarmData() {
  const { dateFrom, dateTo } = useWorkspace();
  const { user } = useAuth();
  // OPU sessions are lab records: a veterinarian's farm view leaves them out (DEC-82) rather than showing zero.
  const labVisible = getPermissions(user?.role).canViewLab;
  const transfersQ = useAllTransfers();
  const recipientsQ = useAllRecipients();
  const opuQ = useAllOpuSessions(labVisible);
  const sitesQ = useAllSites();

  const transfers = useMemo(
    () => (transfersQ.data ?? []).filter((t) => inDateRange(t.et_date, dateFrom, dateTo)),
    [transfersQ.data, dateFrom, dateTo]
  );
  const opu = useMemo(() => (opuQ.data ?? []).filter((o) => inDateRange(o.opu_date, dateFrom, dateTo)), [opuQ.data, dateFrom, dateTo]);
  const recipients = useMemo(() => recipientsQ.data ?? [], [recipientsQ.data]);

  // Every farm: the names written on records and the registered farms (sites that keep animals), one row per name as the
  // server matches them (owner, 10 December: a client's new farm has no records yet and must still be listed).
  const locations = useMemo<LocationRow[]>(() => {
    const names = new Map<string, string>();
    for (const r of [...transfers, ...recipients, ...opu]) if (r.farm_location && !names.has(farmKey(r.farm_location))) names.set(farmKey(r.farm_location), r.farm_location);
    const farms = new Map((sitesQ.data ?? []).filter((s) => s.is_farm).map((s) => [farmKey(s.name), s] as const));
    for (const [key, site] of farms) if (!names.has(key)) names.set(key, site.name);
    const on = (value: string | null | undefined, key: string) => Boolean(value) && farmKey(value as string) === key;
    return [...names.entries()].sort((a, b) => a[1].localeCompare(b[1])).map(([key, name]) => ({
      name,
      site: farms.get(key),
      ...summarise(
        transfers.filter((t) => on(t.farm_location, key)),
        recipients.filter((r) => on(r.farm_location, key)),
        opu.filter((o) => on(o.farm_location, key))
      ),
    }));
  }, [transfers, recipients, opu, sitesQ.data]);

  const sites = useMemo<SiteRow[]>(
    () =>
      (sitesQ.data ?? []).map((site) => ({
        site,
        ...summarise(
          transfers.filter((t) => t.laboratory_id === site.laboratory_id),
          recipients.filter((r) => r.laboratory_id === site.laboratory_id),
          opu.filter((o) => o.laboratory_id === site.laboratory_id)
        ),
      })),
    [sitesQ.data, transfers, recipients, opu]
  );

  const queries = [transfersQ, recipientsQ, opuQ, sitesQ];
  return {
    /** Whether OPU and IVF figures belong in this user's view; when false, hide them, never show 0. */
    labVisible,
    transfers,
    recipients,
    opu,
    locations,
    sites,
    loading: queries.some((q) => q.loading && q.data === undefined),
    error: queries.find((q) => q.error)?.error ?? null,
    reload: () => queries.forEach((q) => q.reload()),
    /** Transfers with no farm recorded, so totals can say what they leave out. */
    unplacedTransfers: transfers.filter((t) => !t.farm_location && t.laboratory_id == null).length,
  };
}
