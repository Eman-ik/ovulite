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
}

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

  const locations = useMemo<LocationRow[]>(() => {
    const names = new Set<string>();
    for (const r of [...transfers, ...recipients, ...opu]) if (r.farm_location) names.add(r.farm_location);
    return [...names].sort().map((name) => ({
      name,
      ...summarise(
        transfers.filter((t) => t.farm_location === name),
        recipients.filter((r) => r.farm_location === name),
        opu.filter((o) => o.farm_location === name)
      ),
    }));
  }, [transfers, recipients, opu]);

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
