import type { ReactNode } from "react";
import { Outlet } from "react-router-dom";
import { AccessDenied } from "@/components/common/states";
import { useAuth } from "@/contexts/auth";
import { permissionsOf, type Permission } from "@/lib/roleRoutes";
import { canSee } from "./navigation";

/**
 * Route-level permission check, resolved through `normalizeRole()` like the
 * sidebar, so a role the sidebar shows a link to is never bounced by the
 * route. A denied route explains itself in place instead of redirecting.
 * Without children it guards every nested route (a layout route).
 */
export function RequirePermission({
  permission,
  any,
  what,
  children,
}: {
  permission?: Permission;
  any?: Permission[];
  what?: string;
  children?: ReactNode;
}) {
  const { user } = useAuth();
  const allowed = canSee(permissionsOf(user), { permission, permissionAny: any });
  if (!allowed) return <AccessDenied what={what} />;
  return children === undefined ? <Outlet /> : <>{children}</>;
}
