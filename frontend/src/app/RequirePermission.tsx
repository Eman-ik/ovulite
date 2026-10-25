import type { ReactNode } from "react";
import { AccessDenied } from "@/components/common/states";
import { useAuth } from "@/contexts/AuthContext";
import { getPermissions, type Permission } from "@/lib/roleRoutes";
import { canSee } from "./navigation";

/**
 * Route-level permission check, resolved through `normalizeRole()` like the
 * sidebar, so a role the sidebar shows a link to is never bounced by the
 * route. A denied route explains itself in place instead of redirecting.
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
  children: ReactNode;
}) {
  const { user } = useAuth();
  const allowed = canSee(getPermissions(user?.role), { permission, permissionAny: any });
  return allowed ? <>{children}</> : <AccessDenied what={what} />;
}
