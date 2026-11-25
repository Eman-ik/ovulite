/**
 * SRS FR1.26 (DEC-153): an administrator opens the application as another role, read-only. The role travels with every request
 * (lib/api.ts); the server answers as it answers that role and refuses every change. Kept for this tab only.
 */
const KEY = "ovulite_view_as";
export const VIEW_AS_ROLES = ["embryologist", "veterinarian", "researcher", "viewer"] as const;
export type ViewAsRole = (typeof VIEW_AS_ROLES)[number];

export function viewAsRole(): ViewAsRole | null {
  try {
    const kept = sessionStorage.getItem(KEY);
    return VIEW_AS_ROLES.find((r) => r === kept) ?? null;
  } catch {
    return null;
  }
}

export function setViewAsRole(role: ViewAsRole | null): void {
  try {
    if (role) sessionStorage.setItem(KEY, role);
    else sessionStorage.removeItem(KEY);
  } catch {
    /* storage blocked: the view cannot start */
  }
}
