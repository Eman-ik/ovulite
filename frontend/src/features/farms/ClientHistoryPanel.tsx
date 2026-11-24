import { useState, type FormEvent } from "react";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { fmtDate } from "@/lib/format";
import { saveBase64File, type Base64File } from "@/lib/download";
import { apiErrorDetail, useApiQuery } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";

/**
 * A client's history (SRS FR10.15, Phase 1 step 23): its orders, the records linked to it, and every report produced
 * for it or its orders, kept as produced. "This copy" downloads the stored bytes, never a rebuild from today's
 * records, so a report can be produced again exactly as it was sent. Administrators only, like the report itself.
 */

interface KeptReport {
  report_id: number;
  number: number;
  format: "pdf" | "csv";
  filename: string;
  scope: string;
  order: string | null;
  release: string;
  sha256: string;
  size_bytes: number;
  produced_at: string;
  produced_by: string | null;
  sent_at: string | null;
  sent_to: string | null;
  sent_by: string | null;
  /** SRS FR10.16: corrections to its records made after it was sent, so the client can be told. */
  corrected_after_sending?: { correction_id: number; et_number: number | null; field: string; old_value: string | null;
    new_value: string | null; reason: string; corrected_at: string; corrected_by: string | null }[];
}
interface History {
  orders: { order_id: number; code: string }[];
  transfers: number;
  inseminations: number;
  embryos_in_storage: number;
  reports: KeptReport[];
  reports_corrected_after_sending?: number;
}

const control = "h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-xs text-[var(--foreground)]";
const button = "inline-flex h-8 items-center rounded-lg border border-[var(--border)] bg-white px-2.5 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";

function SentCell({ report, onSent }: { report: KeptReport; onSent: () => void }) {
  const [sentTo, setSentTo] = useState("");
  const unsavedWork = useUnsavedWork({ form: `report-sent-${report.report_id}`, values: sentTo, initial: "", onRestore: setSentTo });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (report.sent_at) {
    return <span>{fmtDate(report.sent_at)} to {report.sent_to}{report.sent_by ? ` (by ${report.sent_by})` : ""}</span>;
  }
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post(`/reports/kept/${report.report_id}/sent`, { sent_to: sentTo.trim() });
      unsavedWork.saved();
      setSentTo("");
      onSent();
    } catch (err) {
      setError(apiErrorDetail(err) ?? "Could not record it.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={save} className="flex flex-wrap items-center gap-1" aria-label={`Record report ${report.number} as sent`}>
      <input aria-label="Sent to" aria-required="true" data-sent-to={report.number} className={control} value={sentTo} required maxLength={300}
        placeholder="Sent to: email or name (required)" onChange={(e) => setSentTo(e.target.value)} />
      <button type="submit" className={button} disabled={busy || !sentTo.trim()}>{busy ? "Saving…" : "Mark sent"}</button>
      {error && <span role="alert" className="text-xs text-[#9d3730]">{error}</span>}
    </form>
  );
}

export function ClientHistoryPanel({ clientId }: { clientId: number }) {
  const q = useApiQuery<History>(`client-history:${clientId}`,
    (signal) => api.get<History>(`/reports/client/${clientId}/history`, { signal }).then((r) => r.data));
  const [note, setNote] = useState("");
  const copy = async (r: KeptReport) => {
    setNote("");
    try {
      const { data } = await api.get<Base64File>(`/reports/kept/${r.report_id}`, { params: { delivery: "json" } });
      setNote(`Downloaded report ${r.number} as produced: ${saveBase64File(data)}`);
    } catch (err) {
      setNote(apiErrorDetail(err) ?? "The copy could not be downloaded.");
    }
  };
  const h = q.data;
  return (
    <Panel
      title="Client history and reports"
      description="Orders, the records linked to this client, and every report produced for it, kept exactly as produced (SRS FR10.15). A report produced again here is the same file, whatever has changed in the records since."
    >
      {h && (
        <p className="mb-3 text-sm text-[#2E3645]" data-client-history>
          {h.orders.length} order{h.orders.length === 1 ? "" : "s"}{h.orders.length ? ` (${h.orders.map((o) => o.code).join(", ")})` : ""} ·{" "}
          {h.transfers} transfer{h.transfers === 1 ? "" : "s"} · {h.inseminations} insemination{h.inseminations === 1 ? "" : "s"} ·{" "}
          {h.embryos_in_storage} embryo{h.embryos_in_storage === 1 ? "" : "s"} in storage
        </p>
      )}
      {h && (h.reports_corrected_after_sending ?? 0) > 0 && (
        <p role="status" data-corrected-after-sending className="mb-3 rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-2 text-sm text-[#5c440d]">
          {h.reports_corrected_after_sending} sent report{h.reports_corrected_after_sending === 1 ? " has" : "s have"} records corrected since; tell the client (SRS FR10.16).
        </p>
      )}
      <DataTable
        caption="Reports produced"
        rows={h?.reports}
        loading={q.loading && !h}
        error={q.error}
        onRetry={q.reload}
        rowKey={(r) => r.report_id}
        searchable={false}
        emptyTitle="No report produced yet"
        columns={[
          { key: "number", header: "Report", align: "right", value: (r) => r.number },
          { key: "scope", header: "Scope", value: (r) => r.scope },
          { key: "format", header: "Format", value: (r) => r.format.toUpperCase() },
          { key: "produced", header: "Produced", value: (r) => r.produced_at,
            cell: (r) => `${fmtDate(r.produced_at)}${r.produced_by ? ` by ${r.produced_by}` : ""} (release ${r.release})` },
          { key: "sent", header: "Sent", value: (r) => r.sent_at, className: "whitespace-normal",
            cell: (r) => <SentCell report={r} onSent={q.reload} /> },
          { key: "corrected", header: "Corrected since sending", value: (r) => r.corrected_after_sending?.length ?? 0,
            className: "whitespace-normal",
            cell: (r) => (r.corrected_after_sending?.length ? (
              <ul className="text-xs">{r.corrected_after_sending.map((c) => (
                <li key={c.correction_id}>ET {c.et_number ?? "?"}: {c.field.replaceAll("_", " ")} {c.old_value ?? "blank"} → {c.new_value ?? "blank"} on {fmtDate(c.corrected_at)} ({c.reason})</li>
              ))}</ul>
            ) : r.sent_at ? "None" : "Not sent") },
          { key: "copy", header: "", value: () => null,
            cell: (r) => <button type="button" className={button} data-report-copy={r.number} onClick={() => void copy(r)}>This copy</button> },
        ]}
      />
      {note && <p role="status" className="mt-2 text-xs text-[#3F4758]">{note}</p>}
    </Panel>
  );
}
