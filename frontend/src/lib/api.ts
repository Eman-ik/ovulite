import axios from "axios";
import { viewAsRole } from "@/lib/viewAs";
import { SAVED_EVENT } from "@/lib/useReloadOnSave";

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

/**
 * SRS REL-9 (Phase 2 step 31): pressing Save twice, or retrying after a timeout, never saves two records. Every write
 * carries an Idempotency-Key made from what it sends. The same key goes again while the first is on its way, after it
 * failed or timed out, and within a few seconds of its success (a second press), so the server answers with the first
 * answer and saves nothing (app/middleware/idempotency.py). A later identical submission is a new one, with a new key.
 * Sign-in and session requests carry none: their answers are tokens.
 */
const WRITE_METHODS = new Set(["post", "put", "patch", "delete"]);
const SECOND_PRESS_MS = 10_000;
type Submission = { key: string; state: "sending" | "failed" | "saved"; at: number };
type Tagged = { submission?: string };
const submissions = new Map<string, Submission>();

/** cyrb53: a fast 53-bit string hash. Not for security: the server scopes every key to its signed-in user. */
function hashText(text: string, seed: number): string {
  let h1 = 0xdeadbeef ^ seed;
  let h2 = 0x41c6ce57 ^ seed;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 2654435761);
    h2 = Math.imul(h2 ^ c, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

function bodyText(data: unknown): string {
  if (data instanceof FormData) {
    return JSON.stringify([...data.entries()].map(([name, value]) =>
      [name, value instanceof File ? `${value.name}:${value.size}:${value.lastModified}` : String(value)]));
  }
  if (typeof data === "string") return data;
  try { return JSON.stringify(data ?? null); } catch { return String(data); }
}

function submissionOf(method: string | undefined, url: string | undefined, params: unknown, data: unknown): string | null {
  const verb = (method ?? "get").toLowerCase();
  if (!WRITE_METHODS.has(verb) || /(^|\/)auth\//.test(url ?? "")) return null;
  const text = `${verb} ${url ?? ""} ${JSON.stringify(params ?? {})} ${bodyText(data)}`;
  return `${hashText(text, 1)}${hashText(text, 2)}`;
}

function settle(config: unknown, state: Submission["state"]): void {
  const id = (config as Tagged | undefined)?.submission;
  const seen = id ? submissions.get(id) : undefined;
  if (id && seen) submissions.set(id, { ...seen, state, at: Date.now() });
}

// Request interceptor: attach the access token held in memory, and each write's Idempotency-Key (REL-9)
api.interceptors.request.use(
  (config) => {
    if (accessToken && !config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${accessToken}`;
    }
    // SRS FR1.26: the role an administrator views as; never on a sign-in, a renewal, a sign-out or a public page's request.
    const viewing = viewAsRole();
    if (viewing && !/(^|\/)(auth\/(?!me$)|public\/)/.test(config.url ?? "")) config.headers["X-Ovulite-View-As"] = viewing;
    const submission = submissionOf(config.method, config.url, config.params, config.data);
    if (submission) {
      const now = Date.now();
      for (const [id, s] of submissions) if (now - s.at > 3_600_000) submissions.delete(id);
      const seen = submissions.get(submission);
      const same = seen && (seen.state !== "saved" || now - seen.at < SECOND_PRESS_MS);
      const key = same ? seen.key : `${submission}-${now.toString(36)}`;
      submissions.set(submission, { key, state: "sending", at: now });
      config.headers["Idempotency-Key"] = key;
      (config as Tagged).submission = submission;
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
// SRS FR4.13 (DEC-202): a fresh embryo past day 9 after its IVF; almost always a wrong date or embryo.
const OLD_FRESH_EMBRYO = "old_fresh_embryo";
// SRS FR4.22 (DEC-206): a check dated very early after its transfer; almost always a wrong date.
const EARLY_CHECK = "early_check";
// DEC-206: an OPU session or IVF batch with another donor, sire or breed than its order line, or the same OPU twice.
const LAB_MISMATCH = "lab_mismatch";
const NEAR_DUPLICATE_TAG = "near_duplicate_tag";
// SRS FR2.35 (Phase 2 step 27): the same file (same SHA-256) was imported before.
const REPEAT_FILE = "repeat_file";
type CorrectionDetail = { code?: string; message?: string };

// Response interceptor: on 401 (other than from the sign-in endpoints themselves), let the auth provider try to
// renew the session through the cookie, or send the user to sign in.
api.interceptors.response.use(
  (response) => {
    settle(response.config, "saved");
    // DEC-200: the bell reads its work again after a save, so work just done leaves it (its own marks are no work).
    if ((response.config as Tagged).submission && !/notifications\/seen/.test(response.config.url ?? "")) window.dispatchEvent(new Event(SAVED_EVENT));
    return response;
  },
  (error) => {
    settle(error.config, "failed");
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
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === OLD_FRESH_EMBRYO) {
      const config = error.config;
      if (config && !config.params?.confirm_old_embryo
          && window.confirm(`${detail.message ?? "This fresh embryo is older than day 9."}\n\nIs it right? OK saves the transfer as written.`)) {
        return api.request({ ...config, params: { ...(config.params ?? {}), confirm_old_embryo: true } });
      }
      error.response.data.detail = detail.message ?? "This fresh embryo is older than day 9: check the date and the embryo.";
    }
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === EARLY_CHECK) {
      const config = error.config;
      if (config && !config.params?.confirm_early_check
          && window.confirm(`${detail.message ?? "This check is dated very early after its transfer."}\n\nIs the date right? OK saves it as written.`)) {
        return api.request({ ...config, params: { ...(config.params ?? {}), confirm_early_check: true } });
      }
      error.response.data.detail = detail.message ?? "This check is dated very early after its transfer: check the date.";
    }
    if (error.response?.status === 409 && detail && typeof detail === "object" && detail.code === LAB_MISMATCH) {
      const config = error.config;
      if (config && !config.params?.confirm_mismatch
          && window.confirm(`${detail.message ?? "This record does not match its order."}\n\nIs it right? OK saves it as written.`)) {
        return api.request({ ...config, params: { ...(config.params ?? {}), confirm_mismatch: true } });
      }
      error.response.data.detail = detail.message ?? "This record does not match its order: check the donor, sire and date.";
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
    // SRS REL-9: the same submission is still being saved (a second press during a slow save), or a key was reused.
    if (detail && typeof detail === "object" && (detail.code === "submission_in_progress" || detail.code === "idempotency_key_reused")) {
      error.response.data.detail = detail.message ?? "This was already sent and is still being saved.";
    }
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
  // Only an answer that refuses the rows (500: a stored row breaks the answer's model; 422) is narrowed down to them. No
  // answer at all, or a server busy restarting (502, 503, 504), a refused sign-in (401, 403) or too many requests (429), is
  // the whole read failing: it is thrown, and the screen says the server could not be reached (13 December: a restart
  // during a read showed 2,441 "refused" records, none of them refused).
  const refusesRows = (err: unknown) => axios.isAxiosError(err) && [500, 422].includes(err.response?.status ?? 0);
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
      if (isAbort(r.reason) || !refusesRows(r.reason)) throw r.reason;
      if (sub === 1) skippedAt.push(items.length);
      else if (await isolate(offset + j * sub, sub)) return true;
    }
    return false;
  };

  // N5(a), 12 December: once a page has said how many rows there are, the next pages are asked for together, a few at
  // a time, and applied in their order; a page that fails is still re-read in smaller pages at its place.
  let page = 1;
  while (page <= maxPages) {
    if (total != null && (page - 1) * PAGE >= total) break;
    const last = total == null ? page : Math.min(maxPages, page + PAGES_AT_ONCE - 1, Math.ceil((total as number) / PAGE));
    const pages = Array.from({ length: last - page + 1 }, (_, i) => page + i);
    const results = await Promise.allSettled(pages.map((n) => get(n, PAGE)));
    let ended = false;
    for (let i = 0; i < pages.length && !ended; i += 1) {
      const r = results[i];
      if (r.status === "fulfilled") {
        items.push(...r.value);
        ended = r.value.length < PAGE;
        continue;
      }
      if (isAbort(r.reason) || !refusesRows(r.reason)) throw r.reason;
      try {
        ended = await isolate((pages[i] - 1) * PAGE, PAGE);
      } catch (inner) {
        if (inner !== OUT_OF_BUDGET) throw inner;
      }
      // Nothing has come back at all: the server is down, not one bad row.
      if (total == null) throw r.reason;
    }
    if (ended) break;
    page = last + 1;
  }
  const known = total as number | null;
  return { items, skippedAt, missing: known != null ? Math.max(0, known - items.length) : skippedAt.length };
}

/** How many pages of one list are asked for at once (N5(a)): enough to overlap the waits, few enough not to crowd the server. */
const PAGES_AT_ONCE = 6;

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
  const read = async (page: number) => (await api.get<{ items?: T[]; pages?: number }>(url, {
    params: { ...params, page, page_size: pageSize },
    signal,
  })).data;
  const first = await read(1);
  const out: T[] = [...(first.items ?? [])];
  if ((first.items ?? []).length < pageSize) return out;
  // N5(a), 12 December: the first page says how many there are; the rest are read together, a few at a time, and kept
  // in their order (the transfer form's lists took 490 ms one page after another on the demo, 374 ms this way).
  const known = first.pages !== undefined ? Math.min(first.pages, maxPages) : 1;
  for (let start = 2; start <= known; start += PAGES_AT_ONCE) {
    const batch = Array.from({ length: Math.min(PAGES_AT_ONCE, known - start + 1) }, (_, i) => start + i);
    for (const data of await Promise.all(batch.map(read))) out.push(...(data.items ?? []));
  }
  // Every page full: rows added while reading may make one more page than the first said. Read on, one at a time.
  if (out.length === known * pageSize) {
    for (let page = known + 1; page <= maxPages; page += 1) {
      const items = (await read(page)).items ?? [];
      out.push(...items);
      if (items.length < pageSize) break;
    }
  }
  return out;
}
