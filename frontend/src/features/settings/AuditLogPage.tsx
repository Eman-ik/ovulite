import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";

interface AuditEvent {
  audit_id: number;
  occurred_at: string;
  event_type: string;
  outcome: string;
  actor_label: string | null;
  actor_role: string | null;
  target_type: string | null;
  target_id: string | null;
  ip_address: string | null;
}
interface AuditPage { items: AuditEvent[]; total: number; page: number; page_size: number; earliest_event: string | null; note: string }

const WINDOWS = [7, 30, 90, 365, 3650];
const selectCls = "h-9 rounded-xl border border-[var(--border)] bg-white px-2.5 text-xs text-[var(--foreground)]";
const PAGE_SIZE = 100;

/** The server's audit trail, paged on the server. Read-only. */
export default function AuditLogPage() {
  const [eventType, setEventType] = useState("");
  const [outcome, setOutcome] = useState("");
  const [days, setDays] = useState(30);
  const [page, setPage] = useState(1);
  const types = useApiQuery<string[]>("audit/event-types", (signal) => api.get<string[]>("/audit/event-types", { signal }).then((r) => r.data));
  const params = { event_type: eventType || undefined, outcome: outcome || undefined, since_days: days, page, page_size: PAGE_SIZE };
  const q = useApiQuery<AuditPage>(`audit:${JSON.stringify(params)}`, (signal) => api.get<AuditPage>("/audit/events", { params, signal }).then((r) => r.data));
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / PAGE_SIZE)) : 1;
  const reset = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Administration"
        title="Audit Logs"
        description={q.data?.earliest_event ? `Recorded from ${fmtDate(q.data.earliest_event)}. Nothing before that was observed, and none of it is reconstructed.` : "Who did what, and when."}
      />
      <Panel
        actions={
          <div className="flex items-center gap-2 text-xs text-[#3F4758]">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page" className="rounded-lg border border-[var(--border)] bg-white p-1.5 disabled:opacity-40"><ChevronLeft className="h-4 w-4" aria-hidden /></button>
            Page {page} of {pages} · {q.data ? q.data.total.toLocaleString("en-GB") : "…"} events
            <button type="button" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} aria-label="Next page" className="rounded-lg border border-[var(--border)] bg-white p-1.5 disabled:opacity-40"><ChevronRight className="h-4 w-4" aria-hidden /></button>
          </div>
        }
      >
        <DataTable
          caption="Audit events"
          rows={q.data?.items}
          loading={q.loading}
          error={q.error}
          onRetry={q.reload}
          rowKey={(e) => e.audit_id}
          pageSize={PAGE_SIZE}
          searchPlaceholder="Search this page"
          exportName="ovulite-audit"
          initialSort={{ key: "when", dir: "desc" }}
          emptyTitle="No events match"
          footnote={q.data?.note}
          toolbar={
            <>
              <label>
                <span className="sr-only">Event type</span>
                <select className={selectCls} value={eventType} onChange={(e) => reset(setEventType)(e.target.value)}>
                  <option value="">All events</option>
                  {(types.data ?? []).map((t) => <option key={t}>{t}</option>)}
                </select>
              </label>
              <label>
                <span className="sr-only">Outcome</span>
                <select className={selectCls} value={outcome} onChange={(e) => reset(setOutcome)(e.target.value)}>
                  <option value="">Any outcome</option>
                  <option value="success">Success</option>
                  <option value="failure">Failure</option>
                  <option value="denied">Denied</option>
                </select>
              </label>
              <label>
                <span className="sr-only">Period</span>
                <select className={selectCls} value={days} onChange={(e) => reset(setDays)(Number(e.target.value))}>
                  {WINDOWS.map((d) => <option key={d} value={d}>{d >= 3650 ? "All recorded" : `Last ${d} days`}</option>)}
                </select>
              </label>
            </>
          }
          columns={[
            { key: "when", header: "When", value: (e) => e.occurred_at, cell: (e) => fmtDateTime(e.occurred_at) },
            { key: "who", header: "Who", value: (e) => e.actor_label },
            { key: "role", header: "Role", value: (e) => e.actor_role, hidden: true },
            { key: "event", header: "Event", value: (e) => e.event_type },
            { key: "record", header: "Record", value: (e) => (e.target_type ? `${e.target_type}${e.target_id ? ` #${e.target_id}` : ""}` : null) },
            { key: "outcome", header: "Outcome", value: (e) => e.outcome, cell: (e) => <StatusBadge tone={e.outcome === "success" ? "neutral" : "warning"}>{e.outcome}</StatusBadge> },
            { key: "ip", header: "IP", value: (e) => e.ip_address, hidden: true },
          ]}
        />
      </Panel>
      <ChainCheckPanel />
    </div>
  );
}

type ChainCheck = { available: boolean; reason?: string; entries?: number; unchained?: number; problems?: number; intact?: boolean;
  checked_at: string; note?: string; first_problems?: { chain_seq: number; audit_id: number; problem: string }[] };

/** SRS FR10.12 (Phase 7d, migration 051): recompute every entry's hash and its link to the one before. */
function ChainCheckPanel() {
  const [result, setResult] = useState<ChainCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const check = async () => {
    setBusy(true);
    setError("");
    try {
      setResult((await api.get<ChainCheck>("/audit/verify")).data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The check failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel title="Tamper check" description="Each entry carries a hash of itself and of the entry before it, set by the database when it is written. An entry changed, removed or slipped in breaks the chain (SRS FR10.12).">
      <button id="chainCheckBtn" type="button" disabled={busy} onClick={() => void check()}
        className="h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-semibold disabled:opacity-40">
        {busy ? "Checking every entry…" : "Check the audit trail"}
      </button>
      {result && (
        <div className="mt-3 text-sm" data-chain-check>
          {!result.available ? <p>{result.reason}</p> : result.intact ? (
            <p>Intact: all {result.entries?.toLocaleString("en-GB")} entries match their hashes and links.</p>
          ) : (
            <div role="alert" className="text-[#9d3730]">
              <p>{result.problems} entr{result.problems === 1 ? "y does" : "ies do"} not match, and {result.unchained} {result.unchained === 1 ? "is" : "are"} outside the chain.</p>
              <ul className="mt-1 list-disc pl-5">{(result.first_problems ?? []).map((p) => <li key={p.chain_seq}>Entry {p.audit_id}: {p.problem}</li>)}</ul>
            </div>
          )}
          {result.note && <p className="mt-1 text-xs text-[#3F4758]">{result.note}</p>}
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
    </Panel>
  );
}
