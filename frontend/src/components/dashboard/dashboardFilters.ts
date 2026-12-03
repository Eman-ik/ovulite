import { useCallback, useMemo, useState } from "react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import type { DashboardFilterValues } from "@/lib/types";

/**
 * A date range the server can answer: neither date, or both, each a whole date from 2000 on (no record is older), the
 * first not after the second. A date field reports every half-typed value ("0002-01-02" after two digits of the year), so
 * a range is sent only once it passes this (2 December: half-typed dates made the dashboard say it could not load).
 */
export function datesReady(from?: string, to?: string): boolean {
  if (!from && !to) return true;
  if (!from || !to) return false;
  const whole = (d: string) => /^\d{4}-\d{2}-\d{2}$/.test(d) && d >= "2000-01-01";
  return whole(from) && whole(to) && from <= to;
}

/**
 * A dashboard's filters. Farm and date range belong to the topbar (useWorkspace), so the topbar, the page's filter bar and a
 * chart click all set the same filter; the other dimensions are the page's own.
 */
export function useDashboardFilters() {
  const workspace = useWorkspace();
  const [local, setLocal] = useState<DashboardFilterValues>({});
  const filters = useMemo<DashboardFilterValues>(
    () => ({ ...local, farm_location: workspace.farm, date_from: workspace.dateFrom, date_to: workspace.dateTo }),
    [local, workspace.farm, workspace.dateFrom, workspace.dateTo]
  );
  const { setFarm, setDateRange } = workspace;
  const setFilters = useCallback(
    (next: DashboardFilterValues | ((current: DashboardFilterValues) => DashboardFilterValues)) => {
      const value = typeof next === "function" ? next(filters) : next;
      const { farm_location, date_from, date_to, ...rest } = value;
      setLocal(rest);
      setFarm(farm_location);
      setDateRange(date_from, date_to);
    },
    [filters, setFarm, setDateRange]
  );
  return { filters, setFilters };
}
