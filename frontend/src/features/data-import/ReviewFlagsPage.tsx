import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { getPermissions } from "@/lib/roleRoutes";
import { fmtDateTime } from "@/lib/format";
import { paths } from "@/lib/entityPaths";

/** A review flag as the API gives it (SRS FR2.48, migration 032). */
interface Flag {
  flag_id: number;
  /** SRS FR2.48 (Phase 4b): the record a flag not on a transfer concerns, and its id or the dataset's key. */
  record_type: string;
  record_key: string | null;
  transfer_id: number | null;
  et_number: number | null;
  kind: string;
  kind_text: string;
  detail: string | null;
  status: "Open" | "Answered" | "Closed";
  answer: string | null;
  answered_by: string | null;
  answered_at: string | null;
  action_taken: string | null;
  not_an_issue: boolean;
  closed_by: string | null;
  closed_at: string | null;
}

interface FlagList {
  items: Flag[];
  total: number;
  open_count: number;
  answered_count: number;
  closed_count: number;
}

type Filter = "Open" | "Answered" | "Closed";

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  return err instanceof Error ? err.message : "Request failed";
}

/**
 * The review queue (SRS FR2.48, UC-31; migration 032): open questions in the data, kept for the vet team instead of
 * guessed. A veterinarian or an administrator records the vet team's answer; an administrator closes the flag with
 * the action taken, or as not an issue, saying why. Closing a flag changes no other record.
 */
export default function ReviewFlagsPage() {
  const { user } = useAuth();
  const canClose = getPermissions(user?.role).canManageUsers;
  const [filter, setFilter] = useState<Filter>("Open");
  const [data, setData] = useState<FlagList | null>(null);
  const [error, setError] = useState("");

  // After an answer or a closing, the list is fetched again for the tab shown now; an answer that arrives after the
  // tab changed is ignored, so a slow reload of the old tab never replaces the new one.
  const [reloadKey, setReloadKey] = useState(0);
  // The questions by category (the import's kind of question), counted in the tab shown; the choice is kept across tabs
  // (owner, 3 December 2026). A category no longer in this tab stays in the list with 0, so the choice never vanishes.
  const [kind, setKind] = useState("");
  const [kindTexts, setKindTexts] = useState<Record<string, string>>({});
  useEffect(() => {
    let stale = false;
    api.get<FlagList>("/review-flags/", { params: { status: filter, limit: 500 } })
      .then(({ data: list }) => {
        if (stale) return;
        setData(list);
        setError("");
        setKindTexts((known) => ({ ...known, ...Object.fromEntries(list.items.map((f) => [f.kind, f.kind_text])) }));
      })
      .catch((err: unknown) => { if (!stale) setError(errorText(err)); });
    return () => { stale = true; };
  }, [filter, reloadKey]);
  const load = () => setReloadKey((key) => key + 1);

  const categories = useMemo(() => {
    const counts = new Map<string, number>();
    for (const f of data?.items ?? []) counts.set(f.kind, (counts.get(f.kind) ?? 0) + 1);
    if (kind && !counts.has(kind)) counts.set(kind, 0);
    return [...counts.entries()].sort((a, b) => b[1] - a[1] || (kindTexts[a[0]] ?? a[0]).localeCompare(kindTexts[b[0]] ?? b[0]));
  }, [data, kind, kindTexts]);
  const shown = (data?.items ?? []).filter((f) => !kind || f.kind === kind);

  const tabs: [Filter, string][] = [
    ["Open", `Open (${data?.open_count ?? "…"})`],
    ["Answered", `Answered (${data?.answered_count ?? "…"})`],
    // Closed questions are kept here only, as history (owner, 8 December; DEC-170): no other list shows them.
    ["Closed", `Closed (${data?.closed_count ?? "…"})`],
  ];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold dash-heading">Review Flags</h1>
        <p className="mt-1 text-sm dash-muted">
          Questions the data raised and the import kept rather than guessed. An administrator's answer closes a question at
          once; a veterinarian's answer waits here until an administrator closes it. Closed questions are kept under
          Closed. Nothing is changed automatically.
        </p>
      </div>
      <div className="flex gap-1 rounded-xl bg-black/[0.04] p-1" role="tablist">
        {tabs.map(([key, label]) => (
          <button key={label} type="button" role="tab" aria-selected={filter === key} onClick={() => setFilter(key)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium ${filter === key ? "bg-[var(--card)] dash-heading shadow-sm" : "dash-muted-strong"}`}>
            {label}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="review-flag-category" className="text-sm font-medium dash-heading">Category</label>
        <select id="review-flag-category" value={kind} onChange={(e) => setKind(e.target.value)} data-flag-category-filter
          className="h-9 min-w-[18rem] rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-sm">
          <option value="">All categories ({data?.items.length ?? "…"})</option>
          {categories.map(([key, n]) => <option key={key} value={key}>{kindTexts[key] ?? key} ({n})</option>)}
        </select>
      </div>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      {data && shown.length === 0 && <p className="text-sm dash-muted">No flags here.</p>}
      <div className="space-y-2" aria-label="Review flags">
        {shown.map((flag) => <FlagCard key={flag.flag_id} flag={flag} canClose={canClose} onChanged={load} />)}
      </div>
    </div>
  );
}

function FlagCard({ flag, canClose, onChanged }: { flag: Flag; canClose: boolean; onChanged: () => void }) {
  const [mode, setMode] = useState<"idle" | "answer" | "close" | "not_an_issue">("idle");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  // SRS USE-12: an answer typed and not sent is asked about before leaving, and kept for this flag.
  // Opening the box is not a change; typed text is.
  const unsavedWork = useUnsavedWork({ form: `review-flag-${flag.flag_id}`,
    values: text.trim() ? { mode, text } : { mode: "idle" as typeof mode, text: "" },
    initial: { mode: "idle" as typeof mode, text: "" }, onRestore: (v) => { setMode(v.mode); setText(v.text); } });
  const [error, setError] = useState("");

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      if (mode === "answer") await api.post(`/review-flags/${flag.flag_id}/answer`, { answer: text.trim() });
      else await api.post(`/review-flags/${flag.flag_id}/close`,
        { action_taken: text.trim(), not_an_issue: mode === "not_an_issue" });
      unsavedWork.saved();
      setMode("idle");
      setText("");
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const label = { answer: canClose ? "The answer (it closes the question)" : "The vet team's answer", close: "The action taken",
    not_an_issue: "Why it is not an issue" };
  // An administrator's answer closed the flag in one step (DEC-170): the answer and the action taken are the same words.
  const closedByAnswer = flag.status === "Closed" && !flag.not_an_issue && flag.answer === flag.action_taken;
  return (
    <div className="dash-card space-y-1 p-3 text-sm" data-flag-id={flag.flag_id} data-flag-status={flag.status}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium dash-heading">
          {flag.transfer_id ? (
            <Link to={`/transfers/${flag.transfer_id}`} className="underline">ET {flag.et_number ?? `record ${flag.transfer_id}`}</Link>
          ) : <FlagRecord flag={flag} />}
          <span className="ml-2">{flag.kind_text}</span>
        </span>
        <span className="text-xs font-semibold">{flag.status}</span>
      </div>
      {flag.detail && <p className="dash-muted-strong">{flag.detail}</p>}
      {flag.answer && !closedByAnswer && (
        <p className="text-xs dash-muted">Vet team's answer, recorded by {flag.answered_by ?? "—"}, {fmtDateTime(flag.answered_at)}: {flag.answer}</p>
      )}
      {closedByAnswer && (
        <p className="text-xs dash-muted">Answered and closed by {flag.closed_by ?? "—"}, {fmtDateTime(flag.closed_at)}: {flag.answer}</p>
      )}
      {flag.status === "Closed" && !closedByAnswer && (
        <p className="text-xs dash-muted">
          Closed{flag.not_an_issue ? " as not an issue" : ""} by {flag.closed_by ?? "—"}, {fmtDateTime(flag.closed_at)}: {flag.action_taken}
        </p>
      )}
      {mode === "idle" && (
        <div className="flex flex-wrap gap-2 pt-1">
          {flag.status === "Open" && (
            <button type="button" className="rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]"
              onClick={() => setMode("answer")}>{canClose ? "Answer and close" : "Record the answer"}</button>
          )}
          {canClose && flag.status === "Answered" && (
            <button type="button" className="rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]"
              onClick={() => setMode("close")}>Close with the action taken</button>
          )}
          {canClose && flag.status !== "Closed" && (
            <button type="button" className="rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]"
              onClick={() => setMode("not_an_issue")}>Close as not an issue</button>
          )}
        </div>
      )}
      {unsavedWork.banner}
      {mode !== "idle" && (
        <form className="flex flex-wrap items-center gap-2 pt-1" onSubmit={(e) => { e.preventDefault(); if (!busy && text.trim().length >= 3) void submit(); }}>
          <input autoFocus aria-label={label[mode]} placeholder={`${label[mode]} (Enter saves)`} value={text} onChange={(e) => setText(e.target.value)}
            className="h-8 min-w-[16rem] flex-1 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-sm" />
          <button type="submit" disabled={busy || text.trim().length < 3}
            className="h-8 rounded-lg bg-[var(--primary)] px-3 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
            Save
          </button>
          <button type="button" onClick={() => { setMode("idle"); setText(""); setError(""); }}
            className="h-8 rounded-lg px-3 text-xs">Cancel</button>
        </form>
      )}
      {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}

const RECORD_LABEL: Record<string, string> = {
  sire: "Sire", donor: "Donor", recipient: "Recipient", client: "Client", reported_figure: "Client report line",
  treatment_cycle: "Treatment cycle", lab_sheet: "Lab sheet", order_line: "Order line",
};
const RECORD_PATH: Record<string, (id: string) => string> = {
  sire: (id) => paths.sire(id), donor: (id) => paths.donor(id), recipient: (id) => paths.recipient(id),
  client: (id) => paths.client(id),
};

/** SRS FR2.48: a question on a sire, donor, recipient or client links to it; one on a sheet names it. */
function FlagRecord({ flag }: { flag: Flag }) {
  const { user } = useAuth();
  const label = RECORD_LABEL[flag.record_type] ?? flag.record_type;
  // A client's page is the administrators' (DEC-161): for other roles the client is named, not linked.
  const linkable = flag.record_type !== "client" || getPermissions(user?.role).canViewFarmsAndClients;
  const path = linkable && flag.record_key && /^\d+$/.test(flag.record_key) ? RECORD_PATH[flag.record_type]?.(flag.record_key) : undefined;
  if (path) return <Link to={path} className="underline" data-flag-record={flag.record_type}>{label} #{flag.record_key}</Link>;
  return <span data-flag-record={flag.record_type}>{label}{flag.record_key ? ` ${flag.record_key}` : ""}</span>;
}
