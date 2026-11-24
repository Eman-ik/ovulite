import { useEffect } from "react";

const API = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

/**
 * SRS FR7.34, BR7.34 (Phase 7e): one more visit to a public page. Only the page's name is sent. Not through the app's API
 * client, which would add the signed-in person's token and an idempotency key, and the server keeps the key beside the
 * account: this request carries no token, no cookie and no key. A browser that asks not to be tracked is not counted.
 */
export function usePublicVisit(page: "home" | "results" | "login" | "signup") {
  useEffect(() => {
    const nav = navigator as Navigator & { globalPrivacyControl?: boolean };
    if (nav.doNotTrack === "1" || nav.globalPrivacyControl) return;
    void fetch(`${API}/public/visit`, {
      method: "POST", credentials: "omit", referrerPolicy: "no-referrer", keepalive: true,
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ page }),
    }).catch(() => undefined);  // a count that cannot be taken never disturbs the page
  }, [page]);
}
