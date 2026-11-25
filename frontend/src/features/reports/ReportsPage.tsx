import { useEffect, useState } from "react";
import { Download, FileText, Info, ShieldCheck } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import Working from "@/components/common/Working";
import { saveBase64File, type Base64File } from "@/lib/download";
import { fmtDate } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllClients, useAllDonors, useAllSires, useAllTechnicians } from "@/lib/resources";
import { useApiQuery } from "@/lib/useApiQuery";

type Format = "csv" | "pdf" | "json";
type Dataset = { key: string; description: string; date_field: string; filters: string[] };
type Template = { key: string; title: string; dataset: string; date_from: string | null; date_to: string | null; filters: Record<string, string> };
type Produced = { audit_id: number; produced_at: string; by: string | null; role: string | null; report: string; format: string | null;
  filters: string | null; template: string | null; rows: number | null; made_on: string };
type History = { exports: Produced[]; client_reports?: { sent: number; corrected_after_sending: number } };

const ADMIN = new Set(["admin", "organization_admin"]);
const FILTER_LABEL: Record<string, string> = { farm: "Farm", client_id: "Client", donor_id: "Donor", sire_id: "Sire",
  technician_id: "Technician", status: "Status", result: "Result" };
const control = "mt-1 block h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";

/**
 * Reports and exports (SRS FR10.1 to FR10.13). Every file is produced by the server from the records, only for the
 * reports the signed-in role may read (BR10.1), within the organization, by date range and each report's own filters
 * (FR10.5); it opens with what it holds and who made it, and is kept in the audit trail (FR10.3, FR10.9). Predefined
 * templates (FR10.8) run the same way. The administrator also makes the anonymised research export (FR10.13).
 */
function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  return err instanceof Error ? err.message : "Export failed";
}

export default function ReportsExportPage() {
  const { user } = useAuth();
  const admin = ADMIN.has(user?.role ?? "");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const templates = useApiQuery<{ templates: Template[] }>("reports:templates", (signal) => api.get("/reports/templates", { signal }).then((r) => r.data));
  const history = useApiQuery<History>("reports:history", (signal) => api.get("/reports/history", { signal }).then((r) => r.data));
  // The lists behind the filters, for the roles that read records (DEC-146): a researcher's files hold no names.
  const records = getPermissions(user?.role).canViewRecords;
  const clients = useAllClients(records);
  const donors = useAllDonors(records);
  const sires = useAllSires(records);
  const technicians = useAllTechnicians(records);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastExport, setLastExport] = useState<{ name: string; rows: number } | null>(null);
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const [filters, setFilters] = useState<Record<string, string>>({});

  useEffect(() => {
    api.get<{ datasets: Dataset[] }>("/reports/datasets").then((r) => setDatasets(r.data.datasets)).catch((err) => setError(errorText(err)));
  }, []);

  /** Every export comes as JSON with the file inside, so a download manager cannot take it from the page (FR10.2). */
  const run = async (label: string, path: string, params: Record<string, string>) => {
    setBusy(label);
    setError(null);
    setLastExport(null);
    try {
      const { data } = await api.get<Base64File & { rows: number }>(path, { params: { delivery: "json", ...params } });
      setLastExport({ name: saveBase64File(data), rows: data.rows });
      history.reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  };
  const download = (d: Dataset, format: Format = "csv") => {
    const params: Record<string, string> = { format };
    if (range.date_from) params.date_from = range.date_from;
    if (range.date_to) params.date_to = range.date_to;
    for (const key of d.filters) if (filters[key]) params[key] = filters[key];  // only the report's own filters
    void run(d.key, `/reports/export/${d.key}`, params);
  };
  const runTemplate = (t: Template) => {
    const params: Record<string, string> = { format: "csv", template: t.key, ...t.filters };
    if (t.date_from) params.date_from = t.date_from;
    if (t.date_to) params.date_to = t.date_to;
    void run(t.key, `/reports/export/${t.dataset}`, params);
  };
  const usedFilters = new Set(datasets.flatMap((d) => d.filters));
  const set = (key: string) => (e: { target: { value: string } }) => setFilters({ ...filters, [key]: e.target.value });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold dash-heading">Reports &amp; Export</h1>
        <p className="mt-1 text-sm dash-muted">
          Export the records your role may read as CSV, PDF or JSON. Every file is generated by the server from live data,
          scoped to your organization, opens with what it holds, its filters and who made it, and is kept in the history below.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-2xl border border-[rgba(179,69,63,0.28)] bg-[rgba(185,142,168,0.16)] p-4 text-sm text-[#9d3730]">
          <p className="font-semibold">Export failed</p>
          <p className="mt-1">{error}</p>
          <p className="mt-1 text-xs">No file was produced.</p>
        </div>
      )}
      {lastExport && (
        <div role="status" data-last-export className="rounded-2xl border border-[rgba(148,169,190,0.34)] bg-[rgba(148,169,190,0.16)] p-4 text-sm text-[#3F4758]">
          <p className="font-semibold">Downloaded {lastExport.name}</p>
          <p className="mt-1">{lastExport.rows === 0 ? "The file contains no rows: nothing matched." : `${lastExport.rows.toLocaleString()} row${lastExport.rows === 1 ? "" : "s"}.`}</p>
        </div>
      )}

      <div className="dash-card" data-report-filters>
        <h2 className="text-base font-semibold dash-heading">Date range and filters</h2>
        <p className="mt-1 text-xs dash-muted">Each report uses the filters it names on its card, and says in its opening lines which it applied (SRS FR10.5).</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-xs dash-muted">From<input id="report_from" type="date" value={range.date_from} onChange={(e) => setRange({ ...range, date_from: e.target.value })} className={control} /></label>
          <label className="text-xs dash-muted">To<input id="report_to" type="date" value={range.date_to} onChange={(e) => setRange({ ...range, date_to: e.target.value })} className={control} /></label>
          {records && usedFilters.has("farm") && <label className="text-xs dash-muted">Farm<input id="report_farm" value={filters.farm ?? ""} onChange={set("farm")} className={control} /></label>}
          {usedFilters.has("client_id") && <label className="text-xs dash-muted">Client<select id="report_client" value={filters.client_id ?? ""} onChange={set("client_id")} className={control}><option value="">Any</option>{(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}</select></label>}
          {usedFilters.has("donor_id") && <label className="text-xs dash-muted">Donor<select id="report_donor" value={filters.donor_id ?? ""} onChange={set("donor_id")} className={control}><option value="">Any</option>{(donors.data ?? []).map((d) => <option key={d.donor_id} value={d.donor_id}>{d.tag_id}</option>)}</select></label>}
          {usedFilters.has("sire_id") && <label className="text-xs dash-muted">Sire<select id="report_sire" value={filters.sire_id ?? ""} onChange={set("sire_id")} className={control}><option value="">Any</option>{(sires.data ?? []).map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}</select></label>}
          {usedFilters.has("technician_id") && <label className="text-xs dash-muted">Technician<select id="report_technician" value={filters.technician_id ?? ""} onChange={set("technician_id")} className={control}><option value="">Any</option>{(technicians.data ?? []).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}</select></label>}
          {usedFilters.has("result") && <label className="text-xs dash-muted">Result<select id="report_result" value={filters.result ?? ""} onChange={set("result")} className={control}><option value="">Any</option><option>Pregnant</option><option value="Open">Open (not pregnant)</option><option>Recheck</option><option>No result yet</option></select></label>}
          {usedFilters.has("status") && <label className="text-xs dash-muted">Status or decision<input id="report_status" value={filters.status ?? ""} placeholder="For example Frozen, or Inseminated" onChange={set("status")} className={control} /></label>}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3" data-report-datasets>
        {datasets.map((d) => (
          <div key={d.key} className="dash-card flex flex-col" data-dataset={d.key}>
            <div className="flex items-center gap-2">
              <FileText className="h-4 w-4 dash-muted" aria-hidden />
              <h3 className="text-sm font-semibold dash-heading">{d.key.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}</h3>
            </div>
            <p className="mt-2 flex-1 text-xs leading-relaxed dash-muted">{d.description}</p>
            <p className="mt-2 text-[11px] text-[#3F4758]">Dates: {d.date_field}. Filters: {d.filters.map((f) => FILTER_LABEL[f] ?? f).join(", ") || "none"}.</p>
            <button type="button" disabled={busy !== null} onClick={() => download(d)}
              className="mt-3 inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] transition hover:bg-[#596070] disabled:opacity-40">
              <Download className="h-3.5 w-3.5" aria-hidden />{busy === d.key ? "Generating…" : "Download CSV"}
            </button>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {(["pdf", "json"] as const).map((format) => (
                <button key={format} type="button" disabled={busy !== null} onClick={() => download(d, format)} data-export-format={format}
                  className="inline-flex h-8 items-center justify-center gap-1 rounded-xl border border-[var(--border)] bg-white text-xs font-medium text-[#2E3645] hover:bg-black/[0.03] disabled:opacity-40">
                  {format.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      {datasets.length === 0 && !error && <p className="text-sm dash-muted">Loading…</p>}
      {busy && <Working label={`Preparing the ${busy.replace(/-/g, " ")} report from the records…`} />}

      <Panel title="Report templates" description="Predefined reports with their period and filters, run as CSV (SRS FR10.8). Each file names its template.">
        <ul className="divide-y divide-[var(--border)] text-sm" data-report-templates>
          {(templates.data?.templates ?? []).map((t) => (
            <li key={t.key} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span>{t.title}<span className="ml-2 text-xs text-[#3F4758]">{t.date_from ? `${fmtDate(t.date_from)} to ${fmtDate(t.date_to)}` : "every record"}</span></span>
              <button type="button" disabled={busy !== null} data-template={t.key} onClick={() => runTemplate(t)}
                className="h-8 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium disabled:opacity-40">Run</button>
            </li>
          ))}
        </ul>
        {templates.error && <p role="alert" className="text-xs text-[#9d3730]">{templates.error}</p>}
      </Panel>

      {admin && (
        <Panel title="Research export" description="For an outside research partner: the transfers of clients who consented (recorded on each client's page), with client, farm, staff and animal identifiers replaced by stable codes (SRS FR10.13).">
          <button type="button" disabled={busy !== null} data-research-export onClick={() => void run("research export", "/reports/research-export", { format: "csv" })}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-semibold disabled:opacity-40">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden />Download the anonymised research export
          </button>
        </Panel>
      )}

      <Panel title="Reports produced" description={admin ? "Every report produced in the organization, newest first, as the audit trail keeps it (SRS FR10.9)." : "The reports you produced, newest first (SRS FR10.9)."}>
        {admin && history.data?.client_reports && (
          <p className="mb-2 text-sm" data-reports-corrected>
            Client reports sent: {history.data.client_reports.sent}; corrected after sending: {history.data.client_reports.corrected_after_sending} (SRS FR10.16).
          </p>
        )}
        <div data-report-history>
        <DataTable caption="Reports produced" rows={history.data?.exports} loading={history.loading && !history.data} error={history.error}
          onRetry={history.reload} rowKey={(r) => r.audit_id} searchable={false} emptyTitle="No report produced yet"
          columns={[
            { key: "when", header: "Produced", value: (r) => r.produced_at, cell: (r) => fmtDate(r.produced_at) },
            { key: "report", header: "Report", value: (r) => r.report },
            { key: "format", header: "Format", value: (r) => (r.format ?? "").toUpperCase() },
            { key: "filters", header: "Filters", value: (r) => r.filters ?? "" },
            { key: "template", header: "Template", value: (r) => r.template ?? "" },
            { key: "rows", header: "Rows", align: "right", value: (r) => r.rows ?? "" },
            { key: "by", header: "By", value: (r) => r.by ?? "" },
          ]} />
        </div>
      </Panel>

      <div className="flex items-start gap-2 rounded-xl bg-[#f6faf7] px-3 py-2.5 text-[11px] leading-relaxed dash-muted">
        <Info className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden />
        <span>
          Pregnancy results are exported normalised the same way the app displays them, so an export cannot disagree with
          the screen. Raw values that do not resolve to Pregnant or Open are exported blank rather than guessed.
        </span>
      </div>
    </div>
  );
}
