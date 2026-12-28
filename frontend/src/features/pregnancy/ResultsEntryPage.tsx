import { useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { LoadingSkeleton } from "@/components/common/states";
import Working from "@/components/common/Working";
import api from "@/lib/api";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorDetail, useApiQuery } from "@/lib/useApiQuery";

/**
 * Every transfer with its first and second check as recorded, and a place to enter what is right (owner, 25 November,
 * DEC-146; SRS FR2.46, FR4.13). Nothing is chosen in advance. Each change is a correction: one reason for the lot, the
 * old value kept. Enter saves, so a long list is entered without the mouse: Tab moves, a letter chooses a result.
 */
type Row = { transfer_id: number; version: number; et_number: number | null; recipient_tag: string | null; et_date: string | null; farm: string | null;
  pc1_result: string | null; pc1_date: string | null; pc2_result: string | null; pc2_date: string | null; corrected: boolean; lost_to_follow_up: boolean; failed_transfer?: boolean;
  /** The check the worklist lists for this transfer today (DEC-203), or null. */
  due?: "first" | "recheck" | "second" | null; due_state?: "overdue" | "due" | "to schedule" | null; order_code?: string | null };
type Draft = { pc1_result?: string; pc1_date?: string; pc2_result?: string; pc2_date?: string };
type Drafts = Record<string, Draft>;
type Saved = { saved: number[]; refused: { transfer_id: number; message: string; code?: string | null }[] };

const RESULTS = [{ value: "Pregnant", label: "Pregnant" }, { value: "Open", label: "Not pregnant (Open)" }, { value: "Recheck", label: "Recheck" }];
const DUE = { first: "First check (PC1)", recheck: "Recheck", second: "Second check (PC2)" } as const;
const DUE_ORDER = { overdue: 0, due: 1, "to schedule": 2 } as const;
const SHOWN = [
  { key: "due", label: "Checks due now" },
  { key: "open", label: "First check: Open (not pregnant)" },
  { key: "pregnant", label: "First check: Pregnant" },
  { key: "recheck", label: "First check: Recheck" },
  { key: "none", label: "First check: no result" },
  { key: "second", label: "Pregnant at the first, no second check" },
  { key: "corrected", label: "Already corrected" },
  { key: "changed", label: "Changed here, not saved" },
  { key: "all", label: "Every transfer" },
] as const;
type Shown = (typeof SHOWN)[number]["key"];
const PAGE = 25;
const control = "h-9 rounded-lg border border-[var(--border)] bg-white px-2 text-sm text-[var(--foreground)]";

const word = (result: string | null) => (result == null ? "No result" : result === "Open" ? "Open (not pregnant)" : result);
const changed = (d: Draft | undefined) => Boolean(d && (d.pc1_result || d.pc1_date || d.pc2_result || d.pc2_date));

function errorText(err: unknown): string {
  const said = apiErrorDetail(err);  // a refused field's reason too, not only a sentence (DEC-151)
  if (said) return said;
  return err instanceof Error ? err.message : "The changes could not be saved.";
}

export default function ResultsEntryPage() {
  const [reloadKey, setReloadKey] = useState(0);
  const q = useApiQuery<Row[]>(`vet:results:${reloadKey}`, (signal) => api.get<Row[]>("/vet/results", { signal }).then((r) => r.data));
  const [drafts, setDrafts] = useState<Drafts>({});
  const [reason, setReason] = useState("");
  const [shown, setShown] = useState<Shown>("due");
  const [search, setSearch] = useState("");
  const [farm, setFarm] = useState("");
  const [page, setPage] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [refused, setRefused] = useState<Record<string, string>>({});
  const top = useRef<HTMLDivElement>(null);
  const rows = useMemo(() => q.data ?? [], [q.data]);
  const entered = Object.entries(drafts).filter(([, d]) => changed(d));
  const unsavedWork = useUnsavedWork({ form: "results-entry", values: { drafts, reason }, initial: { drafts: {} as Drafts, reason: "" },
    onRestore: (kept) => { setDrafts(kept.drafts); setReason(kept.reason); }, ready: Boolean(q.data) });

  const farms = useMemo(() => [...new Set(rows.map((r) => r.farm).filter((f): f is string => Boolean(f)))].sort(), [rows]);
  const list = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const found = rows.filter((r) => {
      if (farm && r.farm !== farm) return false;
      if (needle && !`${r.et_number ?? ""}`.startsWith(needle) && !(r.recipient_tag ?? "").toLowerCase().includes(needle)) return false;
      if (shown === "due") return r.due != null || changed(drafts[r.transfer_id]);
      if (shown === "open") return r.pc1_result === "Open";
      if (shown === "pregnant") return r.pc1_result === "Pregnant";
      if (shown === "recheck") return r.pc1_result === "Recheck";
      if (shown === "none") return r.pc1_result == null;
      if (shown === "second") return r.pc1_result === "Pregnant" && r.pc2_result == null;
      if (shown === "corrected") return r.corrected;
      if (shown === "changed") return changed(drafts[r.transfer_id]);
      return true;
    });
    // As on the worklist: the overdue first, then the due, each by the longest since the transfer.
    return shown !== "due" ? found : [...found].sort((a, b) =>
      DUE_ORDER[a.due_state ?? "to schedule"] - DUE_ORDER[b.due_state ?? "to schedule"] || (a.et_date ?? "").localeCompare(b.et_date ?? ""));
  }, [rows, farm, search, shown, drafts]);
  const pages = Math.max(1, Math.ceil(list.length / PAGE));
  const at = Math.min(page, pages - 1);
  const view = list.slice(at * PAGE, at * PAGE + PAGE);

  const set = (id: number, patch: Draft) => {
    setDone(null);
    setDrafts((d) => {
      const next = { ...d[id], ...patch };
      for (const k of Object.keys(next) as (keyof Draft)[]) if (!next[k]) delete next[k];
      const all: Drafts = { ...d, [id]: next };
      if (!changed(next)) delete all[id];
      return all;
    });
    setRefused((r) => { const left = { ...r }; delete left[String(id)]; return left; });
  };

  // DEC-181: a reason only where a recorded result or date changes; a first result entered needs none.
  const recordedOf = new Map(rows.map((r) => [r.transfer_id, r]));
  const needsReason = entered.some(([id, d]) => {
    const r = recordedOf.get(Number(id));
    return !!r && (["pc1_result", "pc1_date", "pc2_result", "pc2_date"] as const).some((k) => d[k] && r[k] != null && r[k] !== d[k]);
  });

  const save = async (e?: FormEvent) => {
    e?.preventDefault();
    if (saving) return;
    setError(null);
    setDone(null);
    if (!entered.length) return setError("Nothing is changed yet: choose a result on at least one row.");
    if (needsReason && reason.trim().length < 3) return setError("Write the reason for these corrections, in three characters or more.");
    if (entered.length > 200) return setError("Save at most 200 transfers at a time.");
    setSaving(true);
    try {
      const byId = new Map(rows.map((r) => [r.transfer_id, r]));
      const send = (ids: [string, Draft][], confirmEarly: boolean) => api.post<Saved>("/vet/results", {
        reason: reason.trim() || null,
        changes: ids.map(([id, d]) => ({ transfer_id: Number(id), version: byId.get(Number(id))?.version, ...d, ...(confirmEarly ? { confirm_early: true } : {}) })),
      });
      let { data } = await send(entered, false);
      // DEC-206: a check dated very early is almost always a wrong date; the person is asked once, and confirmed rows go again.
      const early = data.refused.filter((r) => r.code === "early_check");
      if (early.length && window.confirm(`${early.map((r) => `ET ${byId.get(r.transfer_id)?.et_number ?? r.transfer_id}: ${r.message}`).join("\n")}\n\nAre these dates right? OK saves them as written.`)) {
        const again = await send(entered.filter(([id]) => early.some((r) => r.transfer_id === Number(id))), true);
        data = { saved: [...data.saved, ...again.data.saved], refused: [...data.refused.filter((r) => r.code !== "early_check"), ...again.data.refused] };
      }
      setRefused(Object.fromEntries(data.refused.map((r) => [r.transfer_id, r.message])));
      const left = Object.fromEntries(Object.entries(drafts).filter(([id]) => !data.saved.includes(Number(id))));
      setDrafts(left);
      if (!Object.keys(left).length) unsavedWork.saved();
      if (data.saved.length) setDone(`${data.saved.length} transfer${data.saved.length === 1 ? "" : "s"} saved. ${reason.trim() ? "The old values and your reason are" : "Each result is"} kept in the case's history.`);
      if (data.refused.length) setError(`${data.refused.length} not saved: each row says why.`);
      setReloadKey((k) => k + 1);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
      // Saved from the foot of a long list (a phone): what was saved, or why not, is said at the top.
      if ((top.current?.getBoundingClientRect().top ?? 0) < 0) top.current?.scrollIntoView({ block: "start" });
    }
  };
  // Enter saves from a list too, where the browser does not submit a form by itself.
  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" && (e.target as HTMLElement).tagName === "SELECT") {
      e.preventDefault();
      void save();
    }
  };

  const choice = (r: Row, key: "pc1_result" | "pc2_result", label: string) => (
    <select aria-label={`${label}, ET ${r.et_number ?? r.transfer_id}`} className={`${control} w-full md:w-40`} value={drafts[r.transfer_id]?.[key] ?? ""} disabled={r.lost_to_follow_up}
      onChange={(e) => set(r.transfer_id, { [key]: e.target.value || undefined })}>
      <option value="">No change</option>
      {RESULTS.filter((o) => o.value !== r[key]).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
  const day = (r: Row, key: "pc1_date" | "pc2_date", label: string) => (
    <input type="date" aria-label={`${label}, ET ${r.et_number ?? r.transfer_id}`} className={`${control} w-full md:w-40`} value={drafts[r.transfer_id]?.[key] ?? ""} disabled={r.lost_to_follow_up}
      onChange={(e) => set(r.transfer_id, { [key]: e.target.value || undefined })} />
  );

  const entry = (r: Row, check: "pc1" | "pc2", label: string) => (
    <span className="flex flex-col gap-1.5">{choice(r, `${check}_result`, label)}{day(r, `${check}_date`, `${label} day`)}</span>
  );

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Pregnancy" title="Enter results"
        info="Each transfer with its first and second check as recorded now. Choose a result only where the record is wrong or missing: the old value, your reason and your name are kept." />
      {unsavedWork.banner}
      <form onSubmit={save} onKeyDown={onKeyDown} data-results-form>
        <div ref={top} className="scroll-mt-24" />
        <Panel title="Reason and save" info="A first result needs no reason. One reason for the rows where you change a recorded result or date. Press Enter anywhere in the form to save; Tab moves between rows, and in a list a letter chooses (P, N, R).">
          <div className="flex flex-wrap items-end gap-3">
            <label className="min-w-0 flex-1 basis-[18rem] text-sm text-[var(--foreground)]">
              Reason {needsReason ? <span aria-hidden className="text-[#9d3730]">*</span> : <span className="text-xs text-[#3F4758]">(only to change a recorded result)</span>}
              <input required={needsReason} minLength={needsReason ? 3 : undefined} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: checked against the farm's own register, 25 November"
                className={`${control} mt-1 block w-full`} />
            </label>
            <button type="submit" disabled={saving} className="h-10 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-50">
              Save {entered.length || ""} change{entered.length === 1 ? "" : "s"}
            </button>
          </div>
          {saving && <Working label="Saving the results" />}
          {error && <p role="alert" className="mt-2 text-sm text-[#9d3730]">{error}</p>}
          {done && <p role="status" className="mt-2 text-sm text-[#2E3645]" data-results-saved>{done}</p>}
        </Panel>

        <div className="mt-4">
          <Panel>
            <div className="mb-3 flex flex-wrap items-end gap-3">
              <label className="text-sm max-md:w-full">Shown
                <select data-results-shown className={`${control} mt-1 block max-md:w-full`} value={shown} onChange={(e) => { setShown(e.target.value as Shown); setPage(0); }}>
                  {SHOWN.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
              </label>
              <label className="text-sm max-md:min-w-0 max-md:flex-1">Farm
                <select className={`${control} mt-1 block max-md:w-full`} value={farm} onChange={(e) => { setFarm(e.target.value); setPage(0); }}>
                  <option value="">All farms</option>
                  {farms.map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              </label>
              <label className="text-sm max-md:min-w-0 max-md:flex-1">ET number or tag
                <input className={`${control} mt-1 block w-full md:w-44`} value={search} onChange={(e) => { setSearch(e.target.value); setPage(0); }} />
              </label>
              <p className="pb-2 text-sm text-[#3F4758] max-md:w-full max-md:pb-0" data-results-count>{list.length.toLocaleString("en-GB")} of {rows.length.toLocaleString("en-GB")} transfers</p>
            </div>
            {q.error && <p role="alert" className="text-sm text-[#9d3730]">{q.error}</p>}
            {q.loading && !q.data ? <LoadingSkeleton rows={8} label="Reading the transfers" /> : (
              <div className="md:overflow-x-auto">
                <table className="ov-card-table w-full text-left text-sm md:min-w-[52rem]">
                  <caption className="sr-only">Transfers and their pregnancy results</caption>
                  <thead>
                    <tr className="border-b border-[var(--border)] text-xs text-[#3F4758]">
                      {["ET", "Recipient and farm", "Transfer", "First check, as recorded", "First check, enter", "Second check, as recorded", "Second check, enter"].map((h, i) => <th key={`${h}-${i}`} scope="col" className="px-2 py-2 font-medium">{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {view.map((r) => (
                      <tr key={r.transfer_id} className={`border-b border-[var(--border)] align-top ${changed(drafts[r.transfer_id]) ? "bg-[#F4F7F9]" : ""}`} data-result-row={r.et_number ?? r.transfer_id}>
                        <td data-label="ET" className="px-2 py-2"><EntityLink mono to={paths.transfer(r.transfer_id)}>{r.et_number ?? `#${r.transfer_id}`}</EntityLink>
                          {r.due && <span className={`block text-xs md:min-w-[7.5rem] ${r.due_state === "overdue" ? "font-semibold text-[#9d3730]" : "text-[#3F4758]"}`} data-result-due={r.due}>{DUE[r.due]}{r.due_state === "overdue" ? ", overdue" : ""}{r.order_code && <span className="block">{r.order_code}</span>}</span>}</td>
                        <td data-label="Recipient" className="px-2 py-2">{r.recipient_tag ?? "—"}{r.farm && <span className="block text-xs text-[#3F4758]">{r.farm}</span>}</td>
                        <td data-label="Transfer" className="ov-card-wide whitespace-nowrap px-2 py-2">{fmtDate(r.et_date)}</td>
                        <td data-label="First check, as recorded" className="px-2 py-2" data-pc1>{word(r.pc1_result)}{r.pc1_date && <span className="block text-xs text-[#3F4758]">{fmtDate(r.pc1_date)}</span>}{r.corrected && <span className="block text-xs text-[#3F4758]">Corrected before</span>}</td>
                        <td data-label="First check, enter" className="px-2 py-2">{entry(r, "pc1", "First check")}</td>
                        <td data-label="Second check, as recorded" className="px-2 py-2" data-pc2>{word(r.pc2_result)}{r.pc2_date && <span className="block text-xs text-[#3F4758]">{fmtDate(r.pc2_date)}</span>}</td>
                        <td data-label="Second check, enter" className="px-2 py-2">{entry(r, "pc2", "Second check")}
                          {r.lost_to_follow_up && <span className="block text-xs text-[#3F4758]">{r.failed_transfer ? "Transfer failed (embryo not deposited)" : "Lost to follow-up"}: takes no result</span>}
                          {refused[r.transfer_id] && <span role="alert" className="mt-1 block max-w-[16rem] text-xs text-[#9d3730]">{refused[r.transfer_id]}</span>}
                        </td>
                      </tr>
                    ))}
                    {!view.length && <tr><td colSpan={7} className="px-2 py-6 text-center text-[#3F4758]">{shown === "due" && !farm && !search.trim() ? "No check is due now. Choose another list under Shown." : "No transfer here."}</td></tr>}
                  </tbody>
                </table>
              </div>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
              <button type="button" className={control} disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>
              <span>Page {at + 1} of {pages}</span>
              <button type="button" className={control} disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next</button>
              {entered.length > 0 && (
                <button type="submit" disabled={saving} data-results-save-foot className="h-10 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-50 md:hidden">
                  Save {entered.length} change{entered.length === 1 ? "" : "s"}
                </button>
              )}
            </div>
          </Panel>
        </div>
      </form>
    </div>
  );
}
