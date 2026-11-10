import type { CanonicalRole } from "@/lib/roleRoutes";
import type { DashboardOperationsResponse } from "@/lib/types";

export type OperationsTile = Exclude<keyof DashboardOperationsResponse, "estimated_fields">;

/**
 * Today's work tiles in each role's view (FR7.11): the lab's for embryologists, the field's for veterinarians, none
 * for researchers, who analyse outcomes rather than run the day. `undefined` means every tile.
 *
 * The server enforces the same table (DASHBOARD_SCOPE in backend/app/api/dashboard.py): a tile outside it comes back
 * empty, and a role with no tiles is refused /dashboard/operations. Change the two together.
 */
export const OPERATIONS_TILES: Record<CanonicalRole, OperationsTile[] | undefined> = {
  admin: undefined,
  organization_admin: undefined,
  embryologist: ["opu_sessions_today", "ivf_batches_in_culture", "embryos_pending_grading"],
  veterinarian: ["transfers_scheduled_today", "pregnancy_checks_due", "predictions_pending_outcome"],
  researcher: [],
  viewer: [],
};

/** Whether a role's view carries this tile. */
export function showsTile(role: CanonicalRole, tile: OperationsTile): boolean {
  const tiles = OPERATIONS_TILES[role];
  return tiles === undefined || tiles.includes(tile);
}

/** Whether a role has any of today's tiles, and so may ask the server for them. */
export function hasOperations(role: CanonicalRole): boolean {
  return OPERATIONS_TILES[role]?.length !== 0;
}
