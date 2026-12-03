import { Minus, Plus } from "lucide-react";
import { DEFAULT_ZOOM, ZOOM_LEVELS } from "./zoomLevels";

/** Zoom out, reset and zoom in for the page content. The buttons say what they do, and the level is shown as a percentage. */
export function ZoomControl({ zoom, onChange }: { zoom: number; onChange: (z: number) => void }) {
  const index = ZOOM_LEVELS.indexOf(zoom as (typeof ZOOM_LEVELS)[number]);
  const canOut = index > 0;
  const canIn = index < ZOOM_LEVELS.length - 1;
  const step = (d: number) => onChange(ZOOM_LEVELS[Math.min(ZOOM_LEVELS.length - 1, Math.max(0, index + d))]);
  const button = "flex h-8 w-8 items-center justify-center rounded-lg transition-colors hover:bg-[var(--neutral-bg)] disabled:opacity-40";

  return (
    <div
      role="group"
      aria-label="Page zoom"
      className="fixed bottom-4 right-4 z-40 flex items-center gap-1 rounded-2xl border bg-white/90 p-1 shadow-lg backdrop-blur"
      style={{ borderColor: "var(--panel-border)" }}
    >
      <button type="button" className={button} onClick={() => step(-1)} disabled={!canOut} aria-label="Zoom out">
        <Minus className="h-4 w-4" aria-hidden />
      </button>
      <button type="button" className="min-w-[3.25rem] rounded-lg px-2 py-1 text-xs font-semibold tabular-nums hover:bg-[var(--neutral-bg)]" onClick={() => onChange(DEFAULT_ZOOM)} aria-label="Reset zoom">
        {Math.round(zoom * 100)}%
      </button>
      <button type="button" className={button} onClick={() => step(1)} disabled={!canIn} aria-label="Zoom in">
        <Plus className="h-4 w-4" aria-hidden />
      </button>
    </div>
  );
}
