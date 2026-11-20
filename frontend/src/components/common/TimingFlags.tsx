import { AlertTriangle } from "lucide-react";

/**
 * Timing that cannot be right (SRS FR3.14, the Must gaps step 20b): a look whose day does not fit its IVF date, a
 * frozen embryo transferred too soon after its OPU, an IVM incubation outside its usual range. The record is saved as
 * entered and flagged, never refused; the server words each flag (app/services/lab_timing.py) and drops it once the
 * record is corrected.
 */
export function TimingFlags({ flags, className = "" }: { flags?: string[] | null; className?: string }) {
  if (!flags?.length) return null;
  return (
    <ul role="note" data-flag="timing" className={`space-y-0.5 text-xs font-medium text-[#7a5a12] ${className}`}>
      {flags.map((flag) => (
        <li key={flag} className="flex items-start gap-1">
          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" aria-hidden />
          <span>{flag}</span>
        </li>
      ))}
    </ul>
  );
}
