import { useEffect, useState } from "react";
import axios from "axios";
import api from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import CanonicalEntry, { type CanonicalSchema } from "@/components/CanonicalEntry";
import Working from "@/components/common/Working";

type Created = { count: number; names: string[] };
type Difference = { field: string; recorded: unknown; in_file: unknown; updatable: boolean };
type Report = { total: number; accepted: number; rejected: number; duplicate: number; incomplete: number; unmapped_columns?: string[]; missing_by_field?: Record<string, number>; rows: { row: number; status: string; errors: string[]; warnings?: string[] }[];
  /** SRS FR2.36, FR2.30, FR2.44, FR2.34 (Phase 1 steps 25 and 26). */
  matches_existing?: number; date_format?: string | null;
  near_duplicates?: { row: number; field: string; value: string; matches: string[] }[];
  matching_records?: { row: number; et_number: number; transfer_id: number; differences: Difference[] }[];
  creates?: Record<string, Created>; updated?: Record<string, string[]>;
  /** SRS FR2.35 (Phase 2 step 27): the same file was imported before, and the person confirmed importing it again. */
  repeat_of?: { batch_id: string; filename: string; status: string; imported_by: string; imported_at: string | null } };
type Batch = { batch_id: string; filename: string; source_type: string; source_reference: string; status: string; checksum: string; created_by: string; report: Report };
type Inspection = { headers: string[]; fields: Record<string, { title: string }>; required: string[] };

export default function IntakePage() {
  const [text, setText] = useState("");
  const [filename, setFilename] = useState("");
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [sourceType, setSourceType] = useState("real_internal");
  const [reference, setReference] = useState("");
  const [batches, setBatches] = useState<Batch[]>([]);
  const [selected, setSelected] = useState<Batch | null>(null);
  const [busy, setBusy] = useState(false);
  // SRS PER-6: the step running, shown while it runs.
  const [working, setWorking] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [manual, setManual] = useState(false);
  // SRS FR2.34: how the file writes slashed dates; none means ISO only, so 3/4/2025 is refused, never guessed.
  const [dateFormat, setDateFormat] = useState("");
  // SRS FR2.30 and FR2.36: what the person decides on the preview before importing.
  const [confirmNear, setConfirmNear] = useState(false);
  const [updates, setUpdates] = useState<Record<string, string>>({});
  const inputClass = "mt-1 w-full rounded-lg border border-slate-400/40 bg-[var(--background)] p-2 text-[var(--foreground)]";
  function failure(e: unknown) { const detail = axios.isAxiosError(e) ? e.response?.data?.detail : null; setError(typeof detail === "string" ? detail : e instanceof Error ? e.message : "Request failed. Check your inputs and try again."); }
  async function refresh() { const { data } = await api.get("/intake/batches"); setBatches(data); return data as Batch[]; }
  useEffect(() => { refresh().catch(failure); }, []);
  async function inspect(file?: File) {
    if (!file) return;
    setBusy(true); setError(""); setSelected(null); setInspection(null); setMessage(""); setWorking("Reading the file…");
    try {
      if (file.size > 5000000) throw new Error("File too large");
      let csv: string;
      try { csv = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer()); }
      catch { throw new Error("CSV must use valid UTF-8 encoding. Export the file as UTF-8 and try again."); }
      const { data } = await api.post<Inspection>("/intake/inspect", { csv_text: csv });
      setText(csv); setFilename(file.name); setInspection(data);
      setMapping(Object.fromEntries(Object.keys(data.fields).filter(key => data.headers.includes(key)).map(key => [key, key])));
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  async function preview() {
    setBusy(true); setError(""); setMessage(""); setWorking("Checking every row against the records already kept…");
    try {
      const { data } = await api.post("/intake/preview", { filename, csv_text: text, mapping, source_type: sourceType, source_reference: reference,
        ...(dateFormat ? { date_format: dateFormat } : {}) });
      setConfirmNear(false); setUpdates({});
      const list = await refresh(); setSelected(list.find(batch => batch.batch_id === data.batch_id) ?? null);
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  async function commit() {
    if (!selected) return;
    setBusy(true); setError(""); setMessage(""); setWorking("Importing the rows, each checked again as it is saved…");
    try {
      const reasons = Object.fromEntries(Object.entries(updates).filter(([, reason]) => reason.trim()).map(([row, reason]) => [row, reason.trim()]));
      const { data } = await api.post(`/intake/batches/${selected.batch_id}/commit`, { confirm_near_duplicates: confirmNear, updates: reasons });
      const updatedRows = Object.keys(data.updated ?? {}).length;
      setMessage(data.message ?? `${data.inserted} validated records imported${updatedRows ? `; ${updatedRows} recorded transfer${updatedRows === 1 ? "" : "s"} updated with the reason given` : ""}.`);
      const list = await refresh(); setSelected(list.find(batch => batch.batch_id === selected.batch_id) ?? null);
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  async function template() {
    let schema: CanonicalSchema;
    try { schema = (await api.get<CanonicalSchema>("/intake/schema")).data; } catch (e) { failure(e); return; }
    const csv = Object.keys(schema.properties).join(",") + "\r\n";
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a"); a.href = url; a.download = "ovulite-et-collection-template.csv"; a.click(); URL.revokeObjectURL(url);
  }
  return <div className="mx-auto max-w-5xl space-y-6 pb-10"><h1 className="text-3xl font-bold">Data Import</h1>
    <Button type="button" variant="outline" onClick={() => setManual(!manual)}>{manual ? "Close manual form" : "Enter a case manually"}</Button>
    {manual && <Card><CardContent className="pt-6"><CanonicalEntry /></CardContent></Card>}
    <p>Map your columns, review validation, then import accepted rows. Original CSV text and provenance are retained.</p>
    {error && <p role="alert" className="rounded-lg border border-red-400 p-3">{error}</p>}{message && <p role="status">{message}</p>}
    {working && <Working label={working} />}
    <Card><CardHeader><CardTitle>1. Select and map a CSV</CardTitle></CardHeader><CardContent className="space-y-4">
      <Button type="button" onClick={template}>Download collection template</Button>
      <label className="block">CSV file (UTF-8, up to 5 MB / 10,000 rows)<input disabled={busy} className={inputClass} type="file" accept=".csv,text/csv" onChange={e => void inspect(e.target.files?.[0])} /></label>
      {inspection && <><div className="grid gap-3 md:grid-cols-2">{Object.entries(inspection.fields).map(([key, field]) => <label key={key}>{field.title}{inspection.required.includes(key) ? " *" : ""}<select className={inputClass} value={mapping[key] ?? ""} onChange={e => { const next = { ...mapping }; if (e.target.value) next[key] = e.target.value; else delete next[key]; setMapping(next); }}><option value="">Choose column</option>{inspection.headers.map(header => <option key={header}>{header}</option>)}</select></label>)}</div>
      <label className="block">Date format of slashed dates (SRS FR2.34)<select id="date_format" className={inputClass} value={dateFormat} onChange={e => setDateFormat(e.target.value)}><option value="">None: dates are YYYY-MM-DD only</option><option value="day/month">Day/month (3/4/2025 is 3 April)</option><option value="month/day">Month/day (3/4/2025 is 4 March)</option></select></label>
      <p className="text-sm dash-muted">Dates: YYYY-MM-DD, or slashed under the format chosen above; a two-digit year is refused. N/A, - and ? read as blank; 7.0 reads as 7; several values (7,8) or a range (6-7) is refused. BCS: 1–5 scale. CL: millimetres. Stage: 4–8. Grade: 1–4. Resolved pregnancy outcomes require the check date. ET numbers must be unique within your organization.</p>
      <label className="block">Data source<select className={inputClass} value={sourceType} onChange={e => setSourceType(e.target.value)}><option value="real_internal">Real internal observations</option><option value="external_collaboration">External collaboration</option><option value="public_dataset">Public dataset</option><option value="synthetic_demo">Synthetic demonstration (staging only)</option></select></label>
      {sourceType === "synthetic_demo" && <p role="note" data-synthetic className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">Synthetic data: these rows are invented for demonstration, not observations. They stay in this staging area; the records, dashboards, results pages and models never include them.</p>}
      <label className="block">Source reference / permission<input minLength={5} maxLength={1000} className={inputClass} value={reference} onChange={e => setReference(e.target.value)} /></label>
      <Button disabled={busy || reference.trim().length < 5 || inspection.required.some(key => !mapping[key])} onClick={preview}>Validate and save preview</Button></>}
    </CardContent></Card>
    {selected && <Card><CardHeader><CardTitle>2. Review: {selected.filename}</CardTitle></CardHeader><CardContent className="space-y-4">
      {selected.source_type === "synthetic_demo" && <p role="note" data-synthetic className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">Synthetic data: these rows are invented for demonstration, not observations. They stay in this staging area; the records, dashboards, results pages and models never include them.</p>}
      <p>{selected.source_type} · {selected.source_reference} · {selected.status}</p>
      {selected.report.repeat_of && <p role="note" data-repeat-of className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">This same file was imported before: {selected.report.repeat_of.filename}, {selected.report.repeat_of.status} on {selected.report.repeat_of.imported_at?.slice(0, 10) ?? "an unrecorded date"} by {selected.report.repeat_of.imported_by}. Importing it again was confirmed; rows already recorded are listed below as matching records and are not imported twice (SRS FR2.35).</p>}
      <p>Total: {selected.report.total} · Accepted: {selected.report.accepted} · Rejected: {selected.report.rejected} · Duplicate: {selected.report.duplicate} · Incomplete: {selected.report.incomplete}</p>
      {!!selected.report.unmapped_columns?.length && <p>Columns not mapped: {selected.report.unmapped_columns.join(", ")}. Their original values remain in the source CSV.</p>}
      {selected.report.missing_by_field && <details><summary className="cursor-pointer">Missing values by field</summary><dl className="mt-2 grid grid-cols-2 gap-2">{Object.entries(selected.report.missing_by_field).map(([key, count]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{count} / {selected.report.total}</dd></div>)}</dl></details>}
      {selected.report.creates && <div data-import-creates><p className="font-semibold">Importing would create (SRS FR2.44)</p><ul className="text-sm">{Object.entries(selected.report.creates).map(([kind, made]) => <li key={kind}>{made.count} new {kind}{made.count ? `: ${made.names.join(", ")}${made.count > made.names.length ? ", …" : ""}` : ""}</li>)}</ul></div>}
      {!!selected.report.near_duplicates?.length && <div data-near-duplicates className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm"><p className="font-semibold">Possible duplicate tags (SRS FR2.30)</p><ul>{selected.report.near_duplicates.map(f => <li key={`${f.row}-${f.field}`}>Row {f.row}: {f.field.replace("_", " ")} “{f.value}” may be {f.matches.map(m => `“${m}”`).join(", ")}</li>)}</ul>{selected.status === "preview" && <label className="mt-2 flex items-center gap-2"><input id="confirm_near" type="checkbox" checked={confirmNear} onChange={e => setConfirmNear(e.target.checked)} />These are different animals: import the tags as written (or correct the file and validate again)</label>}</div>}
      {!!selected.report.matching_records?.length && <div data-matching-records className="space-y-2 text-sm"><p className="font-semibold">Rows matching a recorded transfer (SRS FR2.36): skipped unless you give a reason to update</p>{selected.report.matching_records.map(m => <div key={m.row} className="rounded-lg border border-[var(--border)] bg-white p-2"><p>Row {m.row}: ET {m.et_number}{m.differences.length ? "" : ": no difference"}</p><ul className="ml-4 list-disc">{m.differences.map(d => <li key={d.field}>{d.field.replaceAll("_", " ")}: recorded {String(d.recorded ?? "blank")}, in the file {String(d.in_file ?? "blank")}{d.updatable ? "" : " (changed on the transfer's page, not by an import)"}</li>)}</ul>{selected.status === "preview" && m.differences.some(d => d.updatable) && <label className="mt-1 block">Reason to update ET {m.et_number} (leave blank to skip)<input data-update-row={m.row} className={inputClass} value={updates[String(m.row)] ?? ""} onChange={e => setUpdates({ ...updates, [String(m.row)]: e.target.value })} /></label>}{selected.report.updated?.[String(m.row)] && <p>Updated: {selected.report.updated[String(m.row)].join(", ")}</p>}</div>)}</div>}
      <div className="max-h-72 overflow-auto"><table className="w-full text-left"><thead><tr><th>CSV row</th><th>Status</th><th>Correction</th></tr></thead><tbody>{selected.report.rows.map(row => <tr key={row.row}><td className="p-2">{row.row}</td><td>{row.status.replace("_", " ")}</td><td>{[...row.errors, ...(row.warnings ?? [])].join("; ") || "Validated"}</td></tr>)}</tbody></table></div>
      <p className="break-all text-sm dash-muted">Uploaded by {selected.created_by} · SHA-256 {selected.checksum}</p>
      {selected.status === "preview" && <Button disabled={busy || (!selected.report.accepted && !Object.values(updates).some(r => r.trim())) || (!!selected.report.near_duplicates?.length && !confirmNear)} onClick={commit}>{selected.source_type === "synthetic_demo" ? "Keep demo in staging" : `Import ${selected.report.accepted} accepted rows${Object.values(updates).some(r => r.trim()) ? " and update the rows given a reason" : ""}`}</Button>}
    </CardContent></Card>}
    <Card><CardHeader><CardTitle>Import history</CardTitle></CardHeader><CardContent><ul className="space-y-3">{batches.map(batch => <li key={batch.batch_id}><button className="text-left underline" onClick={() => { setSelected(batch); setMessage(""); }}>{batch.filename} · {batch.source_type} · {batch.status}</button>{batch.source_type === "synthetic_demo" && <strong className="ml-2 rounded bg-[#f8f1e3] px-2 py-0.5 text-xs text-[#7a5a12]">Synthetic</strong>}</li>)}</ul>{!batches.length && <p>No saved imports yet.</p>}</CardContent></Card>
  </div>;
}
