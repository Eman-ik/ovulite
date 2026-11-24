/**
 * SRS FR5.11 (Phase 7g): a result stays until the person clears it or starts another, also when they open another page and
 * come back. It is kept in memory only: a reload or a sign-out forgets it (the estimate itself is in the history).
 */
const kept = new Map<string, unknown>();

export function keepResult<T>(key: string, value: T | null): void {
  if (value === null) kept.delete(key);
  else kept.set(key, value);
}

export function keptResult<T>(key: string): T | null {
  return (kept.get(key) as T | undefined) ?? null;
}

export function forgetResults(): void {
  kept.clear();
}
