import { useState } from "react";
import { Download } from "lucide-react";
import api from "@/lib/api";
import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import Working from "@/components/common/Working";
import { Button } from "@/components/ui/button";
import { saveBase64File, type Base64File } from "@/lib/download";
import { fmtDateTime } from "@/lib/format";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";

export interface QcRun {
  qc_run_id: number; run_key: string; status: "complete" | "stopped"; reason: string | null; run_at: string; run_by: string | null;
  records: number; observations: number; settings: Record<string, unknown>; software_version: string; alerts: number; new_alerts: number | null;
}

const words = (key: string) => key.replace(/_/g, " ");
const flat = (value: unknown): string => {
  if (value === null || value === undefined) return "not set";
  if (Array.isArray(value)) return value.length ? value.map(flat).join(" ") : "none";
  if (typeof value === "object") return Object.entries(value as Record<string, unknown>).map(([k, v]) => `${words(k)} ${flat(v)}`).join(", ");
  return String(value);
};

/** The settings a run used (SRS BR8.2), each in words. */
export function RunSettings({ settings }: { settings: Record<string, unknown> }) {
  return (
    <dl className="grid gap-x-4 gap-y-1 text-xs sm:grid-cols-2">
      {Object.entries(settings).map(([key, value]) => (
        <div key={key}><dt className="inline font-semibold text-[#2E3645]">{words(key)}: </dt><dd className="inline text-[#3F4758]">{flat(value)}</dd></div>
      ))}
    </dl>
  );
}

/** The runs administrators made (SRS FR8.2, FR8.7), each kept with its settings, and the audit report (FR8.12). */
export function QcRunsPanel({ reloadKey }: { reloadKey: number }) {
  const runs = useApiQuery<QcRun[]>(`qc:runs:${reloadKey}`, (signal) => api.get<QcRun[]>("/qc/runs", { signal }).then((r) => r.data));
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  const download = async (format: "pdf" | "csv") => {
    setBusy(format);
    setError(null);
    setSaved(null);
    try {
      const { data } = await api.get<Base64File>("/reports/export/qc-audit", { params: { format, delivery: "json" } });
      setSaved(saveBase64File(data));
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const columns: Column<QcRun>[] = [
    { key: "run_at", header: "When", value: (r) => r.run_at, cell: (r) => fmtDateTime(r.run_at) },
    { key: "run_key", header: "Run", value: (r) => r.run_key, cell: (r) => <span className="font-mono text-xs">{r.run_key}</span> },
    { key: "run_by", header: "By", value: (r) => r.run_by ?? "" },
    { key: "status", header: "Outcome", value: (r) => r.status, className: "whitespace-normal min-w-[14rem]",
      cell: (r) => (r.status === "stopped" ? <span className="text-xs">Stopped. {r.reason}</span>
        : <span className="text-xs">{r.alerts} alert{r.alerts === 1 ? "" : "s"}{r.new_alerts == null ? "" : `, ${r.new_alerts} not raised by an earlier run`}</span>) },
    { key: "records", header: "Records", align: "right", value: (r) => r.records },
    { key: "observations", header: "Operator months", align: "right", value: (r) => r.observations },
    { key: "settings", header: "Settings used", inert: true, className: "whitespace-normal min-w-[12rem]",
      cell: (r) => <details><summary className="cursor-pointer text-xs text-[#3F4758]">Show</summary><RunSettings settings={r.settings} /></details> },
  ];
  return (
    <Panel
      title="Runs"
      description="Every run an administrator made, with the settings it used. The same records under the same settings have the same run key."
      actions={
        <>
          <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => void download("pdf")}><Download className="mr-2 h-4 w-4" aria-hidden />Audit report (PDF)</Button>
          <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => void download("csv")}><Download className="mr-2 h-4 w-4" aria-hidden />CSV</Button>
        </>
      }
    >
      <div data-qc="runs">
        {busy && <Working label="Writing the audit report" />}
        {error && <p role="alert" className="mb-2 text-sm text-[#9d3730]">{error}</p>}
        {saved && <p role="status" className="mb-2 text-sm text-[#2E3645]">Saved {saved}.</p>}
        <DataTable caption="Quality control runs" rows={runs.data} columns={columns} rowKey={(r) => r.qc_run_id} loading={runs.loading} error={runs.error}
          onRetry={runs.reload} searchable={false} pageSize={10} emptyTitle="No run has been made"
          emptyDescription="The page reads the current records either way; a run is kept when an administrator makes one." />
      </div>
    </Panel>
  );
}
