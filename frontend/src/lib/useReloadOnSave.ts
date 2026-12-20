import { useEffect } from "react";

/** The API client sends this after a saved write (DEC-200), so what is worked out from the records is read again. */
export const SAVED_EVENT = "ovulite:saved";
const SETTLE_MS = 600;

/** Runs `reload` shortly after anything is saved; several saves in a row reload once. */
export function useReloadOnSave(reload: () => void) {
  useEffect(() => {
    let timer: number | undefined;
    const onSaved = () => { window.clearTimeout(timer); timer = window.setTimeout(reload, SETTLE_MS); };
    window.addEventListener(SAVED_EVENT, onSaved);
    return () => { window.clearTimeout(timer); window.removeEventListener(SAVED_EVENT, onSaved); };
  }, [reload]);
}
