/** The zoom levels the page content can take. The sidebar is never zoomed. */
export const ZOOM_LEVELS = [0.8, 0.9, 1, 1.1, 1.2, 1.3] as const;
export const DEFAULT_ZOOM = 1;

export function nearestZoom(value: number): number {
  return ZOOM_LEVELS.reduce((best, z) => (Math.abs(z - value) < Math.abs(best - value) ? z : best), DEFAULT_ZOOM);
}
