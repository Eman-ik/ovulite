import { useState } from "react";
import { AlertTriangle, ChevronDown } from "lucide-react";
import { useSkippedRecords } from "@/lib/skippedRecords";

/**
 * Shown while any list is missing rows the server refused to return, so a
 * total built from that list is never mistaken for a complete one.
 */
export function SkippedRecordsBanner() {
  const skipped = useSkippedRecords();
  const [open, setOpen] = useState(false);
  const lists = Object.entries(skipped).filter(([, r]) => r.count > 0);
  if (!lists.length) return null;
  const total = lists.reduce((n, [, r]) => n + r.count, 0);
  const them = total === 1 ? "it" : "them";

  return (
    <div role="status" className="border-b border-[#e8d3a0] bg-[#fbf3e0] px-4 py-2 text-sm text-[#5c440d] lg:px-8">
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
        <p>
          <strong className="font-semibold">
            {total.toLocaleString("en-GB")} {lists.map(([name]) => name.replace(/s$/, "")).join(" and ")} record{total === 1 ? "" : "s"} could not be loaded.
          </strong>{" "}
          The server refused to return {them} (a stored value fails the API's own validation), so lists and counts built from individual records leave {them} out.
          Dashboard totals are computed on the server and include {them}.{" "}
          <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="inline-flex items-center gap-1 font-medium underline underline-offset-4">
            Which records <ChevronDown className="h-3.5 w-3.5" aria-hidden />
          </button>
        </p>
      </div>
      {open && (
        <ul className="mt-2 space-y-0.5 pl-7 text-xs">
          {lists.flatMap(([name, report]) => {
            const shown = report.located.slice(0, 20);
            const rest = report.count - shown.length;
            return [
              ...shown.map((r, i) => (
                <li key={`${name}-${i}`}>
                  One {name.replace(/s$/, "")} between #{r.afterId ?? "start"} and #{r.beforeId ?? "end"} (by id).
                </li>
              )),
              rest > 0 ? (
                <li key={`${name}-rest`}>
                  {rest.toLocaleString("en-GB")} more not listed here
                  {report.located.length < report.count ? "; the check stops after a fixed number of requests" : ""}.
                </li>
              ) : null,
            ];
          })}
        </ul>
      )}
    </div>
  );
}
