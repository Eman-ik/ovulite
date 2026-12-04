import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";
import { cn } from "@/lib/utils";

const WIDTH = 288;   // px, the tip's width (less on a narrow screen)
const MARGIN = 8;    // px kept clear of the window's edges

/**
 * The (i) beside a heading: a sentence that explains it, kept off the page (the owner's changes of 4 December 2026,
 * CHANGES_WANTED #11 to #16, #26, #97; DEC-168). The text shows on mouse hover, on a tap (phone) and on keyboard focus,
 * and Escape closes it. It is always the button's description, so a screen reader reads it without opening it.
 *
 * The tip is drawn in `document.body` at a fixed place under the (i): page headers clip what overflows them, and the
 * glass cards' blur would otherwise make a fixed tip follow the card instead of the window.
 */
export function InfoTip({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [place, setPlace] = useState<{ top: number; left: number; width: number } | null>(null);
  const open = hovered || focused || pinned;

  const measure = useCallback(() => {
    const r = button.current?.getBoundingClientRect();
    if (!r) return;
    const width = Math.min(WIDTH, window.innerWidth - 2 * MARGIN);
    const left = Math.max(MARGIN, Math.min(r.left, window.innerWidth - width - MARGIN));
    setPlace({ top: r.bottom + 6, left, width });
  }, []);

  // Measured when it opens (in the handlers below), and again while it is open and the page scrolls or resizes.
  useEffect(() => {
    if (!open) return;
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
    };
  }, [open, measure]);

  return (
    <span className={cn("inline-flex shrink-0 align-middle", className)}
      onMouseEnter={() => { measure(); setHovered(true); }} onMouseLeave={() => setHovered(false)}>
      <button
        ref={button}
        type="button"
        aria-label={label}
        aria-describedby={id}
        aria-expanded={open}
        data-info-tip
        onClick={() => { measure(); setPinned((p) => !p); }}
        onFocus={() => { measure(); setFocused(true); }}
        onBlur={() => { setFocused(false); setPinned(false); }}
        onKeyDown={(e) => { if (e.key === "Escape") { setHovered(false); setFocused(false); setPinned(false); } }}
        className="inline-flex h-6 w-6 items-center justify-center rounded-full text-[#3F4758] transition-colors hover:bg-black/[0.05] hover:text-[#2E3645] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#35748a]"
      >
        <Info className="h-4 w-4" strokeWidth={1.75} aria-hidden />
      </button>
      {createPortal(
        <span
          id={id}
          role="tooltip"
          hidden={!open || !place}
          style={place ? { position: "fixed", top: place.top, left: place.left, width: place.width } : undefined}
          className="z-[1000] rounded-xl border border-[#C9D9E6] bg-white p-3 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-[#2E3645] shadow-lg"
        >
          {children}
        </span>,
        document.body,
      )}
    </span>
  );
}
