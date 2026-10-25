import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { readPregnancy, type PregnancyStatus } from "@/lib/pregnancy";
import type { Availability } from "@/app/navigation";

export type Tone = "positive" | "negative" | "pending" | "warning" | "danger" | "info" | "neutral";

export function StatusBadge({
  tone = "neutral",
  children,
  title,
  className,
}: {
  tone?: Tone;
  children: ReactNode;
  title?: string;
  className?: string;
}) {
  return (
    <span className={cn("ov-badge", `ov-tone-${tone}`, className)} title={title}>
      {children}
    </span>
  );
}

const PREGNANCY_TONE: Record<PregnancyStatus, Tone> = {
  pregnant: "positive",
  not_pregnant: "negative",
  no_result: "pending",
  review: "warning",
  lost: "danger",
};

/**
 * A pregnancy result as interpreted, with the recorded value kept visible.
 * "Open" in the source data shows as "Not pregnant · recorded Open", so the
 * original term is never hidden and never reused for an unresolved case.
 */
export function PregnancyBadge({
  value,
  showRecorded = true,
  className,
}: {
  value: string | null | undefined;
  showRecorded?: boolean;
  className?: string;
}) {
  const reading = readPregnancy(value);
  const differs = reading.recorded != null && reading.recorded.toLowerCase() !== reading.label.toLowerCase();
  return (
    <StatusBadge
      tone={PREGNANCY_TONE[reading.status]}
      className={className}
      title={reading.recorded ? `Recorded as "${reading.recorded}"` : "No result recorded"}
    >
      {reading.label}
      {showRecorded && differs && <span className="font-normal opacity-80">· recorded {reading.recorded}</span>}
    </StatusBadge>
  );
}

const AVAILABILITY: Record<Availability, { tone: Tone; label: string; title: string }> = {
  connected: { tone: "info", label: "Live data", title: "Reads the live API" },
  partial: { tone: "warning", label: "Partly available", title: "Live, but part of this module has no backend yet" },
  planned: { tone: "neutral", label: "Planned", title: "No backend exists yet; nothing on this screen is simulated" },
};

export function AvailabilityBadge({ availability }: { availability: Availability }) {
  const a = AVAILABILITY[availability];
  return (
    <StatusBadge tone={a.tone} title={a.title}>
      {a.label}
    </StatusBadge>
  );
}
