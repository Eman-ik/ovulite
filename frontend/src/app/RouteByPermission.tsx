import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { getPermissions, type Permission } from "@/lib/roleRoutes";

/**
 * A module's landing page that only some roles can use: those roles get it,
 * everyone else goes to the module's read-only page instead of an access
 * notice. Used where the sidebar link is open to all (IVF Laboratory, Quality
 * Control) but the first screen is a working tool for one team.
 */
export function RouteByPermission({ permission, children, otherwise }: { permission: Permission; children: ReactNode; otherwise: string }) {
  const { user } = useAuth();
  return getPermissions(user?.role)[permission] ? <>{children}</> : <Navigate to={otherwise} replace />;
}
