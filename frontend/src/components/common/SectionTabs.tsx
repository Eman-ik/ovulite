import type { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { cn } from "@/lib/utils";

export interface SectionTab {
  key: string;
  label: string;
  /** Shown after the label, e.g. a record count. */
  count?: number | null;
  content: () => ReactNode;
}

/**
 * Tabs within one record's page. The open tab is in the URL (?tab=), so a
 * link can point straight at "this donor's embryos" and Back works.
 */
export function SectionTabs({ tabs, label }: { tabs: SectionTab[]; label: string }) {
  const [params, setParams] = useSearchParams();
  const active = tabs.find((t) => t.key === params.get("tab")) ?? tabs[0];

  return (
    <div>
      <div role="tablist" aria-label={label} className="custom-scrollbar -mx-1 mb-4 flex gap-1 overflow-x-auto px-1 pb-1">
        {tabs.map((t) => {
          const on = t.key === active.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={on}
              onClick={() =>
                setParams(
                  (p) => {
                    const next = new URLSearchParams(p);
                    if (t.key === tabs[0].key) next.delete("tab");
                    else next.set("tab", t.key);
                    return next;
                  },
                  { replace: true }
                )
              }
              className={cn(
                "inline-flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium transition",
                on ? "bg-[#2E3645] text-[#EAF1F1]" : "text-[#3F4758] hover:bg-black/[0.05] hover:text-[#2E3645]"
              )}
            >
              {t.label}
              {t.count != null && (
                <span className={cn("rounded-full px-1.5 text-[11px] font-semibold", on ? "bg-white/15" : "bg-[#EEF3F6]")}>{t.count}</span>
              )}
            </button>
          );
        })}
      </div>
      <div role="tabpanel">{active.content()}</div>
    </div>
  );
}
