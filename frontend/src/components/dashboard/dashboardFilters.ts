import { useCallback, useMemo, useState } from "react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import type { DashboardFilterValues } from "@/lib/types";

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
