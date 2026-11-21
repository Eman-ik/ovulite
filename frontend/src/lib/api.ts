import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://localhost:8000";

/**
 * SEC-16, PLAN step 2.5: the access token lives in this module's memory only, never in localStorage, and the refresh
 * token in an HttpOnly cookie the page cannot read. A script injected into the page used to be able to take both and
 * act as the user for a week. A reload gets a new access token through the cookie (AuthContext).
 */
let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  // The refresh cookie goes to /auth on the API's own address; the browser sends it only with credentials.
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
    // Requests that use the cookie must carry this header; another site cannot add it (CORS).
    "X-Ovulite-Request": "1",
  },
});

// Request interceptor: attach the access token held in memory
api.interceptors.request.use(
  (config) => {
    if (accessToken && !config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${accessToken}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

/**
 * SRS FR2.46 (migration 027): changing a recorded date, result, animal link or ET number needs a reason. The server
 * answers 422 with code correction_reason_required; the person is asked once, and the request is sent again with the
 * reason. Without one, the answer becomes the server's message, so every page shows it like any other refusal.
 */
const REASON_REQUIRED = "correction_reason_required";
const CHANGED_SINCE_READ = "changed_since_read";
// SRS FR4.18 (migration 035): a recipient evaluated Not Recommended takes a transfer only with the reason it goes ahead.
const OVERRIDE_REQUIRED = "eligibility_override_required";
const NEAR_DUPLICATE_TAG = "near_duplicate_tag";
// SRS FR2.35 (Phase 2 step 27): the same file (same SHA-256) was imported before.
const REPEAT_FILE = "repeat_file";
type CorrectionDetail = { code?: string; message?: string };

// Response interceptor: on 401 (other than from the sign-in endpoints themselves), let the auth provider try to
// renew the session through the cookie, or send the user to sign in.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url: string = error.config?.url ?? "";
    if (error.response?.status === 401 && !/\/auth\/(login|refresh|logout)/.test(url)) {
      window.dispatchEvent(new CustomEvent("ovulite:unauthorized"));
    }
    const detail = error.response?.data?.detail as CorrectionDetail | undefined;
    if (error.response?.status === 422 && detail && typeof detail === "object" && detail.code === REASON_REQUIRED) {
      const config = error.config;
      // Asked once: a request that already carries a reason is not asked again.
      if (config && !config.params?.reason) {
        const reason = window.prompt(`${detail.message ?? "This changes what is recorded."}\n\nWhy is it corrected?`);
        if (reason && reason.trim().length >= 3) {
          return api.request({ ...config, params: { ...(config.params ?? {}), reason: reason.trim() } });
        }
      }
      error.response.data.detail = detail.message ?? "A reason is needed to change what is recorded.";
    }
    if (error.response?.status === 422 && detail && typeof detail === "object" && detail.code === OVERRIDE_REQUIRED) {
      const config = error.config;
      // Asked once, like a correction's reason; the reason travels as ?override_reason= and is kept on the transfer.
      if (config && !config.params?.override_reason) {
        const why = window.prompt(`${detail.message ?? "This recipient was evaluated Not Recommended."}\n\nWhy does the transfer go ahead?`);
        if (why && why.trim().length >= 3) {
          return api.request({ ...config, params: { ...(config.params ?? {}), override_reason: why.trim() } });
        }
      }
      error.response.data.detail = detail.message ?? "A reason is needed to transfer to a recipient evaluated Not Recommended.";
    }
    // SRS FR2.30: a new animal's tag differs from a recorded one only in spacing, case or punctuation. The person is
    // asked once whether it is another animal; confirmed, the request is sent again saying so. Nothing is merged.
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === NEAR_DUPLICATE_TAG) {
      const config = error.config;
      if (config && !config.params?.confirm_near_duplicate
          && window.confirm(`${detail.message ?? "This tag may be an animal already recorded."}\n\nIs it another animal? OK records it as written.`)) {
        return api.request({ ...config, params: { ...(config.params ?? {}), confirm_near_duplicate: true } });
      }
      error.response.data.detail = detail.message ?? "This tag may be an animal already recorded.";
    }
    // SRS FR2.35: a file imported before is warned about and stopped; the person confirms once to import it again.
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === REPEAT_FILE) {
      const config = error.config;
      if (config && !config.params?.confirm_repeat
          && window.confirm(`${detail.message ?? "This file was imported before."}\n\nImport it again? OK imports it again.`)) {
        return api.request({ ...config, params: { ...(config.params ?? {}), confirm_repeat: true } });
      }
      error.response.data.detail = detail.message ?? "This file was imported before.";
    }
    // SRS REL-8 (migration 028): someone saved the record after this page read it. The server's sentence says who and
    // when; each page shows it like any other refusal, and the person opens the record again.
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === CHANGED_SINCE_READ) {
      error.response.data.detail = detail.message ?? "Someone changed this record after you opened it. Open it again.";
    }
    return Promise.reject(error);
  }
);

export default api;

export interface IsolatedPages<T> {
  items: T[];
  /** For each refused row, how many rows had been loaded before it (its position in `items`). */
  skippedAt: number[];
  /** Rows the list holds that this read did not return: refused, or not tried once the budget ran out. */
  missing: number;
}

/**
 * Like fetchAllPages, but one row the server cannot serialise does not lose
 * the rows around it. A list endpoint whose response validators reject a
 * single row returns 500 for that row's whole page (see CLAUDE.md on
 * ETTransferBase), so a failed page is re-read in pages of 10 and then of 1,
 * and only the refused rows are left out. Isolation stops after
 * `isolationBudget` extra requests; later pages are still read, and every row
 * not returned is counted in `missing` from the list's own total. If nothing
 * has succeeded yet when a page fails, the server itself is treated as down
 * and the error is thrown.
 *
 * Only valid for endpoints with a stable order (transfers: transfer_id).
 */
export async function fetchAllPagesIsolating<T>(
  url: string,
  params: Record<string, unknown> = {},
  signal?: AbortSignal,
  { maxPages = 50, isolationBudget = 150 }: { maxPages?: number; isolationBudget?: number } = {}
): Promise<IsolatedPages<T>> {
  const PAGE = 100;
  let total: number | null = null;
  let budget = isolationBudget;
  const items: T[] = [];
  const skippedAt: number[] = [];
  const get = async (page: number, size: number) => {
    const { data } = await api.get<{ items?: T[]; total?: number }>(url, { params: { ...params, page, page_size: size }, signal });
    if (typeof data.total === "number") total = data.total;
    return data.items ?? [];
  };
  const isAbort = (err: unknown) => Boolean(signal?.aborted) || axios.isCancel(err);
  const OUT_OF_BUDGET = Symbol("out of budget");

  // Reads [offset, offset+size) as ten pages of size/10, requested together and
  // applied in order. Returns true if the list ended inside the range.
  const isolate = async (offset: number, size: number): Promise<boolean> => {
    const sub = size / 10;
    if (budget < 10) throw OUT_OF_BUDGET;
    budget -= 10;
    const results = await Promise.allSettled(Array.from({ length: 10 }, (_, j) => get((offset + j * sub) / sub + 1, sub)));
    for (let j = 0; j < 10; j += 1) {
      const r = results[j];
      if (r.status === "fulfilled") {
        items.push(...r.value);
        if (r.value.length < sub) return true;
        continue;
      }
      if (isAbort(r.reason)) throw r.reason;
      if (sub === 1) skippedAt.push(items.length);
      else if (await isolate(offset + j * sub, sub)) return true;
    }
    return false;
  };

  for (let page = 1; page <= maxPages; page += 1) {
    if (total != null && (page - 1) * PAGE >= total) break;
    try {
      const got = await get(page, PAGE);
      items.push(...got);
      if (got.length < PAGE) break;
    } catch (err) {
      if (isAbort(err)) throw err;
      try {
        if (await isolate((page - 1) * PAGE, PAGE)) break;
      } catch (inner) {
        if (inner !== OUT_OF_BUDGET) throw inner;
      }
      // Nothing has come back at all: the server is down, not one bad row.
      if (total == null) throw err;
    }
  }
  const known = total as number | null;
  return { items, skippedAt, missing: known != null ? Math.max(0, known - items.length) : skippedAt.length };
}

/**
 * Fetch every page of a paginated list endpoint.
 *
 * The CRUD routers cap `page_size` at 100, so a reference list longer than
 * that (recipients is ~400) silently truncates if you request one page and
 * assume it is everything. A truncated dropdown is worse than a slow one: the
 * missing rows look like they do not exist.
 */
export async function fetchAllPages<T>(
  url: string,
  params: Record<string, unknown> = {},
  pageSize = 100,
  maxPages = 50,
  signal?: AbortSignal
): Promise<T[]> {
  const out: T[] = [];
  for (let page = 1; page <= maxPages; page += 1) {
    const { data } = await api.get<{ items?: T[]; pages?: number }>(url, {
      params: { ...params, page, page_size: pageSize },
      signal,
    });
    const items = data.items ?? [];
    out.push(...items);
    if (items.length < pageSize || (data.pages !== undefined && page >= data.pages)) break;
  }
  return out;
}
