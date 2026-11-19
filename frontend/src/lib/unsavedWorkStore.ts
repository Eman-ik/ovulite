/**
 * Where unsaved work is kept (SRS USE-12): the drafts in this browser and the forms open now with changes not saved.
 * Shared by the hook (lib/unsavedWork.tsx) and the one guard (components/UnsavedWorkGuard.tsx).
 */

export const PREFIX = "ovulite:draft:";
export const KEEP_DAYS = 7;
export const LEAVE_QUESTION = "This form has changes that are not saved. Leave it anyway? A draft stays on this computer.";

export type Stored<T> = { savedAt: string; values: T };

export function store(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null; // storage blocked: the warning still stands
  }
}

/** Removes every form draft kept in this browser (at sign-out). */
export function clearAllDrafts(): void {
  const s = store();
  if (!s) return;
  for (let i = s.length - 1; i >= 0; i--) {
    const key = s.key(i);
    if (key?.startsWith(PREFIX)) s.removeItem(key);
  }
}

export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** The forms open now with changes not saved. */
export const unsaved = new Set<string>();
