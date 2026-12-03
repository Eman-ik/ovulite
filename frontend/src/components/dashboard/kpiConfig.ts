/**
 * Metric metadata for the KPI cards: the accent each card wears and the polarity that decides whether a change is good.
 * Polarity is a property of the metric, not of the number's sign: a rising cleavage rate is good, a rising
 * "transfers completed" count is only a count. A new metric is one line here.
 */

export type Accent = "blue" | "green" | "yellow" | "red";
export type Polarity = "higher_is_better" | "lower_is_better" | "neutral";

export interface KpiMeta {
  accent: Accent;
  polarity: Polarity;
}

export const KPI_META: Record<string, KpiMeta> = {
  oocytes_recovered: { accent: "blue", polarity: "higher_is_better" },
  maturation_rate: { accent: "green", polarity: "higher_is_better" },
  cleavage_rate: { accent: "yellow", polarity: "higher_is_better" },
  blastocyst_rate: { accent: "red", polarity: "higher_is_better" },
  transferable_embryos: { accent: "blue", polarity: "higher_is_better" },
  transfers_completed: { accent: "green", polarity: "neutral" },
  pregnancy_rate: { accent: "red", polarity: "higher_is_better" },
};

const NEUTRAL_META: KpiMeta = { accent: "blue", polarity: "neutral" };

export function kpiMeta(key: string): KpiMeta {
  return KPI_META[key] ?? NEUTRAL_META;
}

export const ACCENT_STYLE: Record<Accent, { ink: string; tint: string }> = {
  blue: { ink: "var(--accent-blue-ink)", tint: "var(--accent-blue-tint)" },
  green: { ink: "var(--accent-green-ink)", tint: "var(--accent-green-tint)" },
  red: { ink: "var(--accent-red-ink)", tint: "var(--accent-red-tint)" },
  yellow: { ink: "var(--accent-yellow-ink)", tint: "var(--accent-yellow-tint)" },
};

export type DeltaTone = "good" | "bad" | "neutral";

/**
 * Colour from direction × polarity. A flat change, a change within chance (clear === false) or a neutral metric is
 * neutral: it keeps its arrow and no verdict colour.
 */
export function deltaTone(direction: "up" | "down" | "flat", polarity: Polarity, clear?: boolean): DeltaTone {
  if (direction === "flat" || clear === false || polarity === "neutral") return "neutral";
  const up = direction === "up";
  const higherIsBetter = polarity === "higher_is_better";
  return up === higherIsBetter ? "good" : "bad";
}

export const DELTA_TONE_COLOR: Record<DeltaTone, string> = {
  good: "var(--state-ok)",
  bad: "var(--state-urgent)",
  neutral: "var(--state-info)",
};
