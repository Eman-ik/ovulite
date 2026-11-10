import type { ReactNode } from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "@/contexts/auth";
import { getPermissions, type Permission } from "@/lib/roleRoutes";

/**
 * A module's landing page that only some roles can use: those roles get it,
 * everyone else goes to the module's read-only page instead of an access
 * notice. Used where the sidebar link is open to all (IVF Laboratory, Quality
 * Control) but the first screen is a working tool for one team.
 * Without children it guards every nested route (a layout route): viewers are
 * sent from the whole staff app to /welcome this way.
 */
export function RouteByPermission({ permission, children, otherwise }: { permission: Permission; children?: ReactNode; otherwise: string }) {
  const { user } = useAuth();
  if (!getPermissions(user?.role)[permission]) return <Navigate to={otherwise} replace />;
  return children === undefined ? <Outlet /> : <>{children}</>;
}
