import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";

/**
 * The topbar's farm and date-range selection. Screens that can honour it read
 * it from here; a screen whose records carry no farm or date says so in its
 * header (PageHeader `scope`) instead of silently ignoring the selection.
 *
 * Held in memory only, so a reload starts unfiltered: a filter that survives
 * a reload is easy to forget and makes numbers look wrong.
 */

export interface WorkspaceScope {
  /** A `farm_location` value as recorded, or undefined for all farms. */
  farm?: string;
  dateFrom?: string;
  dateTo?: string;
}

interface WorkspaceContextValue extends WorkspaceScope {
  setFarm: (farm: string | undefined) => void;
  setDateRange: (from: string | undefined, to: string | undefined) => void;
  clear: () => void;
  isFiltered: boolean;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [scope, setScope] = useState<WorkspaceScope>({});
  const { user } = useAuth();
  // A role without the records has no farm filter (DEC-146); one chosen by the person before is not kept for it.
  const farmAllowed = getPermissions(user?.role).canViewRecords;

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      ...scope,
      farm: farmAllowed ? scope.farm : undefined,
      setFarm: (farm) => setScope((s) => ({ ...s, farm: farm || undefined })),
      setDateRange: (dateFrom, dateTo) =>
        setScope((s) => ({ ...s, dateFrom: dateFrom || undefined, dateTo: dateTo || undefined })),
      clear: () => setScope({}),
      isFiltered: Boolean((farmAllowed && scope.farm) || scope.dateFrom || scope.dateTo),
    }),
    [scope, farmAllowed]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

// The hook lives beside its provider, as AuthContext and ThemeContext do.
// eslint-disable-next-line react-refresh/only-export-components
export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used within a WorkspaceProvider");
  return ctx;
}
