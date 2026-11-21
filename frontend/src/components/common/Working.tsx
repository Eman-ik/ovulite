import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

/**
 * SRS PER-6 (Phase 2 step 32): an operation that can take a second or more (an estimate, a grading, a literature
 * search, a report, an import) says that it is running and what it is doing, announced to screen readers, with the
 * seconds it has taken once it passes two, so a long one is seen to be still going. The server sends no measure of
 * how far it has got, so no percentage is shown.
 */
export default function Working({ label, className = "" }: { label: string; className?: string }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    // A span, so it can sit beside buttons inside other inline content as well as on its own line.
    <span role="status" aria-live="polite" data-progress className={`flex items-center gap-2 text-sm text-[#3F4758] ${className}`}>
      <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden />
      <span>{label}{seconds >= 2 ? ` (${seconds} s)` : ""}</span>
    </span>
  );
}
