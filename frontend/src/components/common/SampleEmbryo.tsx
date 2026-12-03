import { cn } from "@/lib/utils";

/**
 * Bovine blastocyst photographs from the public Rocha et al. (2017) dataset (CC0). They are decoration, labelled as
 * samples, and show no record: the caption says so, and the image carries no alt text because it adds no information.
 */
const SAMPLES = [
  "/images/embryos/blastocyst-1.jpg",
  "/images/embryos/blastocyst-2.jpg",
  "/images/embryos/blastocyst-3.jpg",
  "/images/embryos/blastocyst-4.jpg",
] as const;

export function SampleEmbryo({ index = 0, className }: { index?: number; className?: string }) {
  const src = SAMPLES[((index % SAMPLES.length) + SAMPLES.length) % SAMPLES.length];
  return (
    <figure
      className={cn("ov-float ov-zoom m-0 w-28 shrink-0 overflow-hidden rounded-2xl border bg-white p-1.5 shadow-md", className)}
      style={{ borderColor: "var(--panel-border)" }}
    >
      <img src={src} alt="" loading="lazy" className="aspect-square w-full rounded-xl object-cover" />
      <figcaption className="px-1 pt-1 text-[10px] leading-tight dash-muted">Sample blastocyst, public dataset</figcaption>
    </figure>
  );
}
