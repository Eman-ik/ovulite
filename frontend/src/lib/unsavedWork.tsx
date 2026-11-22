import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useAuth } from "@/contexts/auth";
import { KEEP_DAYS, PREFIX, same, signOutCount, store, unsaved, type Stored } from "@/lib/unsavedWorkStore";

/**
 * SRS USE-12 (the Must gaps, step 19): unsaved work is not lost.
 *
 * A form that uses this hook
 * - warns before the person leaves it with changes not saved: within the app and when the tab is closed or reloaded
 *   (the browser's own question). One guard does both for every form (UnsavedWorkGuard, mounted once inside the
 *   router), because a router holds one blocker at a time and a page can hold two forms;
 * - keeps a draft on this computer while it differs from what was opened, so a dropped connection or a closed tab
 *   loses nothing, and offers to restore it the next time the form opens. A draft is never applied without asking.
 *
 * Drafts are per person and per form (a record's own form carries its id), kept at most KEEP_DAYS days, and removed
 * when the form is saved or the person signs out (clearAllDrafts). They hold what the form held: clinical values,
 * never a password, so sign-in, sign-up and password forms do not use this hook (docs/DATA_PROTECTION.md).
 */

export function useUnsavedWork<T>({
  form,
  values,
  initial,
  onRestore,
  ready = true,
}: {
  /** Which form: "transfer-new", or with the record's id, "transfer-edit-12". */
  form: string;
  /** What the form holds now. */
  values: T;
  /** What it held when it opened (for an edit form, the record as loaded). */
  initial: T;
  /** Puts a kept draft back into the form. */
  onRestore: (values: T) => void;
  /** False while the form is still loading what it edits. */
  ready?: boolean;
}): { dirty: boolean; saved: () => void; cancel: () => boolean; banner: ReactNode } {
  const { user } = useAuth();
  // No one signed in (the moment after signing out, while the page still shows): nothing is kept.
  const key = user?.user_id == null ? null : `${PREFIX}${user.user_id}:${form}`;
  const snapshot = JSON.stringify(values);
  const dirty = ready && snapshot !== JSON.stringify(initial);
  const [offered, setOffered] = useState<Stored<T> | null>(null);
  const keyRef = useRef(key);
  keyRef.current = key;
  const snapshotRef = useRef(snapshot);
  snapshotRef.current = snapshot;
  // What the form held when it was last saved: no draft is written for it, and the guard does not ask about it, even
  // while the next page loads (a lazily loaded page keeps this one mounted for a moment).
  const savedSnapshot = useRef<string | null>(null);
  const timer = useRef<number | undefined>(undefined);

  // The guard asks while this form holds unsaved changes; a form that closes takes itself off. Run on every change, so
  // a form saved and left open is guarded again as soon as it is edited.
  useEffect(() => {
    if (dirty && snapshot !== savedSnapshot.current) unsaved.add(form);
    else unsaved.delete(form);
    return () => {
      unsaved.delete(form);
    };
  }, [dirty, form, snapshot]);

  // On opening: a draft kept from before is offered, never applied silently.
  useEffect(() => {
    if (!ready || key === null) return;
    const s = store();
    const raw = s?.getItem(key);
    if (!raw) {
      setOffered(null);
      return;
    }
    try {
      const kept = JSON.parse(raw) as Stored<T>;
      const old = Date.now() - Date.parse(kept.savedAt) > KEEP_DAYS * 86_400_000;
      if (old || same(kept.values, initial)) {
        s?.removeItem(key);
        setOffered(null);
      } else {
        setOffered(kept);
      }
    } catch {
      s?.removeItem(key);
    }
    // Only when the form opens (or its record finishes loading), not on every keystroke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ready]);

  // While the form differs from what was opened, a copy is kept on this computer.
  useEffect(() => {
    if (!dirty || key === null || snapshot === savedSnapshot.current) return;
    const scheduledAt = signOutCount();
    timer.current = window.setTimeout(() => {
      // A sign-out since this was scheduled removed the drafts: never put one back (USE-12).
      if (signOutCount() !== scheduledAt || snapshotRef.current === savedSnapshot.current) return;
      try {
        store()?.setItem(key, JSON.stringify({ savedAt: new Date().toISOString(), values }));
      } catch {
        /* storage full or blocked: the warning before leaving still stands */
      }
    }, 300);
    return () => window.clearTimeout(timer.current);
    // The snapshot stands for the values: a form that passes a new object each render is not re-saved for it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dirty, snapshot, key]);

  /** Call when the form has been saved, before navigating away: the draft goes and nothing is asked. A form that
   * stays open is asked about again once it changes. */
  const saved = useCallback(() => {
    window.clearTimeout(timer.current);
    savedSnapshot.current = snapshotRef.current;
    unsaved.delete(form);
    if (keyRef.current) store()?.removeItem(keyRef.current);
    setOffered(null);
  }, [form]);

  /** For a Cancel button: asks before throwing away unsaved changes; true when the form may close (its draft gone). */
  const cancel = useCallback(() => {
    if (dirty && !window.confirm("Discard the changes in this form?")) return false;
    saved();
    return true;
  }, [dirty, saved]);

  const restore = () => {
    if (!offered) return;
    onRestore(offered.values);
    setOffered(null);
  };
  const discard = () => {
    if (key) store()?.removeItem(key);
    setOffered(null);
  };

  const banner = offered ? (
    <div role="status" data-draft={form}
      className="flex flex-wrap items-center gap-3 rounded-xl border border-[#35748a]/40 bg-[#eef5f7] p-3 text-sm text-[#2E3645]">
      <span className="flex-1">
        A draft of this form, kept on this computer at{" "}
        {new Date(offered.savedAt).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}, was never saved.
      </span>
      <button type="button" data-draft-action="restore" onClick={restore}
        className="rounded-lg border border-[#35748a]/50 bg-white px-3 py-1 font-medium hover:bg-black/[0.03]">
        Restore it
      </button>
      <button type="button" data-draft-action="discard" onClick={discard}
        className="rounded-lg border border-[var(--border)] bg-white px-3 py-1 hover:bg-black/[0.03]">
        Discard it
      </button>
    </div>
  ) : null;

  return { dirty, saved, cancel, banner };
}
