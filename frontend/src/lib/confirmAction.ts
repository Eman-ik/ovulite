/**
 * SRS USE-11 (Phase 5a): an action that removes, deactivates, voids or runs something asks first, naming what it does.
 * One place, so every such button asks the same way; `npm run check:usability` fails on a removal that does not ask.
 */
export function confirmAction(message: string): boolean {
  return window.confirm(message);
}

/** For the `run(async () => ...)` helpers that report success unless the function throws: Cancel changes nothing. */
export function confirmOrStop(message: string): void {
  if (!window.confirm(message)) throw new Error("Cancelled: nothing was changed.");
}
