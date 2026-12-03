import { cn } from "@/lib/utils";

/** The owner's own cow photograph (public/images/cows). Decoration only: it is not a record of any animal. */
export function CattlePhoto({ className }: { className?: string }) {
  return (
    <figure
      className={cn("ov-float ov-zoom m-0 w-40 shrink-0 overflow-hidden rounded-2xl border bg-white p-1.5 shadow-md", className)}
      style={{ borderColor: "var(--panel-border)" }}
    >
      <img src="/images/cows/cow-1.jpg" alt="A dairy cow standing in a green field" loading="lazy" className="aspect-[3/2] w-full rounded-xl object-cover" />
    </figure>
  );
}
