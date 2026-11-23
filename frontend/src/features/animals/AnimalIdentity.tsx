import { useState } from "react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";

type Event = { date: string | null; role: "Donor" | "Recipient"; kind: string; text: string; by: string | null;
  record: { type: string; id: number } | null };
type History = { donor_id: number | null; donor_tag: string | null; recipient_id: number | null; recipient_tag: string | null;
  events: Event[] };

const RECORD_PATH: Record<string, (id: number) => string> = { transfer: paths.transfer, opu: paths.opu };

/**
 * SRS FR2.28, FR2.29 (Phase 7c, migration 050): one animal in two roles. A recipient later used as a donor (or the other
 * way round) keeps one identity: her records are linked, a new tag or status on one is recorded on both, and this is
 * her history from both roles, with her re-tags.
 */
export function AnimalIdentity({ kind, id, canLink }: { kind: "recipient" | "donor"; id: number; canLink: boolean }) {
  const history = useApiQuery<History>(`animal-history:${kind}:${id}`,
    (signal) => api.get<History>(`/${kind}s/${id}/history`, { signal }).then((r) => r.data));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const h = history.data;
  const other = kind === "recipient" ? "donor" : "recipient";
  const linkedId = h ? (kind === "recipient" ? h.donor_id : h.recipient_id) : null;
  const linkedTag = h ? (kind === "recipient" ? h.donor_tag : h.recipient_tag) : null;

  const link = async () => {
    if (!confirmAction(`Record this ${kind} as a ${other} too? Both records will be one animal: a new tag or status on either is recorded on both.`)) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/${kind}s/${id}/as-${other}`);
      history.reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const columns: Column<Event>[] = [
    { key: "date", header: "Date", cell: (e) => (e.date ? fmtDate(e.date) : "Date not recorded"), value: (e) => e.date ?? "" },
    { key: "role", header: "As", cell: (e) => e.role, value: (e) => e.role },
    { key: "text", header: "What", value: (e) => e.text,
      cell: (e) => (e.record && RECORD_PATH[e.record.type] ? <EntityLink to={RECORD_PATH[e.record.type](e.record.id)}>{e.text}</EntityLink> : e.text) },
    { key: "by", header: "Recorded by", cell: (e) => e.by ?? "", value: (e) => e.by ?? "" },
  ];

  return (
    <Panel title="One animal, both roles" description="Her history as a recipient and as a donor, and her tags over time (SRS FR2.28, FR2.29).">
      <div className="mb-3 text-sm" data-animal-identity>
        {linkedId ? (
          <p>Also recorded as a {other}: <EntityLink mono to={other === "donor" ? paths.donor(linkedId) : paths.recipient(linkedId)}>{linkedTag}</EntityLink>. A new tag or status on either record is recorded on both.</p>
        ) : h ? (
          <p className="text-[#3F4758]">Not recorded as a {other}.</p>
        ) : null}
        {h && !linkedId && canLink && (
          <button id="linkRoleBtn" type="button" disabled={busy} onClick={() => void link()}
            className="mt-2 h-9 rounded-xl border border-[var(--border)] px-3 text-xs font-semibold disabled:opacity-40">
            {busy ? "Saving…" : `Record her as a ${other} too`}
          </button>
        )}
        {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
      </div>
      <DataTable caption="The animal's history" rows={h?.events ?? []} loading={history.loading && !h} columns={columns}
        rowKey={(e) => `${e.role}-${e.kind}-${e.date}-${e.text}`} searchable={false} emptyTitle="Nothing recorded yet"
        initialSort={{ key: "date", dir: "asc" }} />
      {history.error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{history.error}</p>}
    </Panel>
  );
}
