import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";

/**
 * A small read hook for the restructured screens: loading, error and reload
 * without a query library (the spec keeps the installed stack). Responses are
 * cached per key; a cached response shows at once and is refetched in the
 * background once it is older than `staleMs`.
 *
 * Pass `null` as the key to skip the request.
 */

const cache = new Map<string, { at: number; data: unknown }>();

export function invalidateQueries(prefix: string) {
  for (const key of cache.keys()) if (key.startsWith(prefix)) cache.delete(key);
}

export interface QueryState<T> {
  data: T | undefined;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

const cachedData = <T,>(key: string | null) => (key ? (cache.get(key)?.data as T | undefined) : undefined);
const needsLoad = (key: string | null) => Boolean(key) && !cache.has(key!);

export function useApiQuery<T>(
  key: string | null,
  fetcher: (signal: AbortSignal) => Promise<T>,
  { staleMs = 30_000 }: { staleMs?: number } = {}
): QueryState<T> {
  const [data, setData] = useState<T | undefined>(() => cachedData<T>(key));
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(() => needsLoad(key));
  const [nonce, setNonce] = useState(0);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  // A new key must never show the previous key's record while it loads.
  const [shownKey, setShownKey] = useState(key);
  if (key !== shownKey) {
    setShownKey(key);
    setData(cachedData<T>(key));
    setError(null);
    setLoading(needsLoad(key));
  }

  useEffect(() => {
    if (!key) return;
    const hit = cache.get(key);
    if (nonce === 0 && hit && Date.now() - hit.at < staleMs) return;
    const controller = new AbortController();
    fetcherRef
      .current(controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        cache.set(key, { at: Date.now(), data: result });
        setData(result);
        setError(null);
      })
      .catch((err) => {
        if (controller.signal.aborted || axios.isCancel(err)) return;
        setError(apiErrorMessage(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [key, nonce, staleMs]);

  const reload = useCallback(() => {
    if (!key) return;
    cache.delete(key);
    setLoading(true);
    setError(null);
    setNonce((n) => n + 1);
  }, [key]);

  return { data, error, loading, reload };
}

/** HTTP status of an axios error, or undefined for anything else. */
export const apiErrorStatus = (err: unknown): number | undefined =>
  axios.isAxiosError(err) ? err.response?.status : undefined;

/** FastAPI's `detail` when the server sent it as a string. */
export function apiErrorDetail(err: unknown): string | undefined {
  if (!axios.isAxiosError(err)) return undefined;
  const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  return fieldErrors(detail);
}

/** A 422's list in words, each with its field: "Birth date: A birth date cannot be in the future." (DEC-151). */
function fieldErrors(detail: unknown): string | undefined {
  if (!Array.isArray(detail)) return undefined;
  const parts = detail
    .map((d) => {
      if (!d || typeof d !== "object" || !("msg" in d)) return null;
      const { msg, loc } = d as { msg: unknown; loc?: unknown[] };
      const field = (Array.isArray(loc) ? loc : []).filter((x) => typeof x === "string" && x !== "body" && x !== "query").pop() as string | undefined;
      const said = String(msg).replace(/^Value error, /, "").replace(/^Input should be /, "must be ").replace(/^String should have /, "must have ");
      return field ? `${field[0].toUpperCase()}${field.slice(1).replace(/_/g, " ")}: ${said}` : said;
    })
    .filter(Boolean);
  return parts.length ? parts.join("; ") : undefined;
}

/** A readable message from an axios error, including FastAPI's 422 detail list. */
export function apiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    if (!err.response) return "The server could not be reached. Check that the backend is running.";
    const status = err.response.status;
    const detail = (err.response.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string") return detail;
    const fields = fieldErrors(detail);
    if (fields) return fields;
    if (status === 403) return "Your role does not have access to this.";
    if (status === 404) return "This record was not found.";
    return `The server returned an error (${status}).`;
  }
  return err instanceof Error ? err.message : "Something went wrong.";
}
