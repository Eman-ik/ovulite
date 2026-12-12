/** A tank as people say it: "Tank 1" for a tank called 1, and "Tank 1", not "Tank Tank 1", for one called Tank 1.
 *  The same rule as `tank_name()` in backend/app/models/embryo_bank.py. */
export function tankName(tank: string): string {
  return tank.trim().toLowerCase().startsWith("tank") ? tank : `Tank ${tank}`;
}
