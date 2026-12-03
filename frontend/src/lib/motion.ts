/**
 * A deterministic start offset for a card's float, so cards near each other do not rise and fall together. It depends
 * only on the card's own label, so the same card always starts at the same point. Decoration only, never data.
 */
export function floatDelay(seed: string): string {
  let sum = 0;
  for (let i = 0; i < seed.length; i++) sum += seed.charCodeAt(i);
  return `${(sum % 6) * 0.5}s`;
}
