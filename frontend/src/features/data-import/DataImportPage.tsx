import { useEffect, useState } from "react";
import axios from "axios";
import api from "@/lib/api";
import { apiErrorDetail } from "@/lib/useApiQuery";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import CanonicalEntry from "@/components/CanonicalEntry";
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
  repeat_of?: { batch_id: string; filename: string; status: string; imported_by: string; imported_at: string | null };
  /** Phase 7b (DEC-139): FR2.41 units, FR2.39 second columns and their disagreements, FR2.40 values in the wrong column. */
  units?: Record<string, { column: string; unit: string; converted: string | null }>;
  unit_warnings?: string[];
  second_columns?: Record<string, string[]>;
  disagreements?: { row: number; field: string; columns: string[]; values: string[] }[];
  wrong_column?: { field: string; column: string; rows: number }[] };
type Batch = { batch_id: string; filename: string; source_type: string; source_reference: string; status: string; checksum: string; created_by: string; report: Report };
type Inspection = { headers: string[]; fields: Record<string, { title: string }>; required: string[];
  repeated_columns?: Record<string, string[]>; unit_fields?: Record<string, string[]>; header_units?: Record<string, Record<string, string>> };
type FileRead = { filename: string; csv_text: string; kind: string; encoding: string | null; sheets: string[]; sheet: string | null };
type EncodingQuestion = { file: File; message: string; samples: Record<string, string> };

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
  // Phase 7b (DEC-139): the file as read (FR2.42), the units declared (FR2.41), all or nothing (FR2.37).
  const [fileRead, setFileRead] = useState<FileRead | null>(null);
  const [encodingQuestion, setEncodingQuestion] = useState<EncodingQuestion | null>(null);
  const [units, setUnits] = useState<Record<string, string>>({});
  const [allOrNothing, setAllOrNothing] = useState(false);
  const inputClass = "mt-1 w-full rounded-lg border border-slate-400/40 bg-[var(--background)] p-2 text-[var(--foreground)]";
  function failure(e: unknown) { const detail = axios.isAxiosError(e) ? e.response?.data?.detail : null; setError(typeof detail === "string" ? detail : typeof detail?.message === "string" ? detail.message : apiErrorDetail(e) ?? (e instanceof Error ? e.message : "Request failed. Check your inputs and try again.")); }
  async function refresh() { const { data } = await api.get("/intake/batches"); setBatches(data); return data as Batch[]; }
  useEffect(() => { refresh().catch(failure); }, []);
  async function inspect(file?: File, encoding?: string, sheet?: string) {
    if (!file) return;
    setBusy(true); setError(""); setSelected(null); setInspection(null); setMessage(""); setEncodingQuestion(null); setWorking("Reading the file…");
    try {
      // SRS FR2.42: .csv, .xlsx or .ods, read on the server; a CSV that is not UTF-8 is asked about, never guessed.
      const form = new FormData();
      form.append("file", file);
      if (encoding) form.append("encoding", encoding);
      if (sheet) form.append("sheet", sheet);
      let read: FileRead;
      try { read = (await api.post<FileRead>("/intake/read", form, { headers: { "Content-Type": "multipart/form-data" } })).data; }
      catch (e) {
        const detail = axios.isAxiosError(e) ? e.response?.data?.detail : null;
        if (detail?.code === "encoding_unconfirmed") { setEncodingQuestion({ file, message: detail.message, samples: detail.samples ?? {} }); return; }
        throw e;
      }
      const { data } = await api.post<Inspection>("/intake/inspect", { csv_text: read.csv_text });
      setFileRead({ ...read, filename: file.name }); setText(read.csv_text); setFilename(file.name); setInspection(data); setUnits({});
      setMapping(Object.fromEntries(Object.keys(data.fields).filter(key => data.headers.includes(key)).map(key => [key, key])));
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  const [file, setFile] = useState<File | null>(null);
  /** FR2.41: the unit a mapped CL or BCS column's header names, or none (then it must be declared). */
  const headerUnit = (field: string) => (mapping[field] ? inspection?.header_units?.[mapping[field]]?.[field] : undefined);
  const unitMissing = Object.keys(inspection?.unit_fields ?? {}).some(field => mapping[field] && !headerUnit(field) && !units[field]);
  async function preview() {
    setBusy(true); setError(""); setMessage(""); setWorking("Checking every row against the records already kept…");
    try {
      const declared = Object.fromEntries(Object.entries(units).filter(([field, unit]) => unit && mapping[field]));
      const { data } = await api.post("/intake/preview", { filename, csv_text: text, mapping, source_type: sourceType, source_reference: reference,
        ...(dateFormat ? { date_format: dateFormat } : {}), ...(Object.keys(declared).length ? { units: declared } : {}) });
      setConfirmNear(false); setUpdates({}); setAllOrNothing(false);
      const list = await refresh(); setSelected(list.find(batch => batch.batch_id === data.batch_id) ?? null);
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  async function commit() {
    if (!selected) return;
    setBusy(true); setError(""); setMessage(""); setWorking("Importing the rows, each checked again as it is saved…");
    try {
      const reasons = Object.fromEntries(Object.entries(updates).filter(([, reason]) => reason.trim()).map(([row, reason]) => [row, reason.trim()]));
      const { data } = await api.post(`/intake/batches/${selected.batch_id}/commit`, { confirm_near_duplicates: confirmNear, updates: reasons, require_no_errors: allOrNothing });
      const updatedRows = Object.keys(data.updated ?? {}).length;
      setMessage(data.message ?? `${data.inserted} validated records imported${updatedRows ? `; ${updatedRows} recorded transfer${updatedRows === 1 ? "" : "s"} updated with the reason given` : ""}.`);
      const list = await refresh(); setSelected(list.find(batch => batch.batch_id === selected.batch_id) ?? null);
    } catch (e) { failure(e); } finally { setBusy(false); setWorking(""); }
  }
  async function template() {
    // SRS FR2.25: the blank template comes from the definition the import checks rows against.
    let made: { filename: string; csv_text: string };
    try { made = (await api.get<{ filename: string; csv_text: string }>("/intake/template")).data; } catch (e) { failure(e); return; }
    const url = URL.createObjectURL(new Blob([made.csv_text], { type: "text/csv" }));
    const a = document.createElement("a"); a.href = url; a.download = made.filename; a.click(); URL.revokeObjectURL(url);
  }
  const repeated = Object.entries(inspection?.repeated_columns ?? {});
  const report = selected?.report;
  return <div className="mx-auto max-w-5xl space-y-6 pb-10"><h1 className="text-3xl font-bold">Data Import</h1>
    <Button type="button" variant="outline" onClick={() => setManual(!manual)}>{manual ? "Close manual form" : "Enter a case manually"}</Button>
    {manual && <Card><CardContent className="pt-6"><CanonicalEntry /></CardContent></Card>}
    <p>Map your columns, review validation, then import accepted rows. Original CSV text and provenance are retained.</p>
    {error && <p role="alert" className="rounded-lg border border-red-400 p-3">{error}</p>}{message && <p role="status">{message}</p>}
    {working && <Working label={working} />}
    <Card><CardHeader><CardTitle>1. Select and map a file</CardTitle></CardHeader><CardContent className="space-y-4">
      <Button type="button" onClick={template}>Download a blank template</Button>
      <label className="block">File: .csv, .xlsx or .ods (up to 20 MB and 20,000 rows)<input id="import_file" disabled={busy} className={inputClass} type="file" accept=".csv,.xlsx,.ods,text/csv" onChange={e => { const chosen = e.target.files?.[0] ?? null; setFile(chosen); void inspect(chosen ?? undefined); }} /></label>
      {encodingQuestion && <div role="alert" data-encoding-question className="space-y-2 rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm text-[#2E3645]">
        <p className="font-semibold">{encodingQuestion.message} (SRS FR2.42)</p>
        {Object.entries(encodingQuestion.samples).map(([encoding, sample]) => <div key={encoding} className="rounded border border-[var(--border)] bg-white p-2">
          <pre className="whitespace-pre-wrap text-xs">{sample}</pre>
          <Button type="button" variant="outline" data-encoding={encoding} onClick={() => void inspect(encodingQuestion.file, encoding)}>The text reads correctly: use {encoding}</Button>
        </div>)}
      </div>}
      {fileRead && fileRead.sheets.length > 1 && <label className="block">Sheet<select id="import_sheet" className={inputClass} value={fileRead.sheet ?? ""} onChange={e => void inspect(file ?? undefined, undefined, e.target.value)}>{fileRead.sheets.map(name => <option key={name}>{name}</option>)}</select></label>}
      {fileRead && <p className="text-sm dash-muted" data-file-read>Read as {fileRead.kind === "csv" ? `CSV (${fileRead.encoding})` : `${fileRead.kind}, sheet “${fileRead.sheet}”: identifiers as the sheet shows them, dates as YYYY-MM-DD`}.</p>}
      {inspection && <>{repeated.length > 0 && <p role="note" data-repeated-columns className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm">The file repeats a column name: {repeated.map(([name, columns]) => `${name} (${columns.join(", ")})`).join("; ")}. Map the one to keep; each row where the other says something else is flagged in the preview (SRS FR2.39).</p>}
      <div className="grid gap-3 md:grid-cols-2">{Object.entries(inspection.fields).map(([key, field]) => <label key={key}>{field.title}{inspection.required.includes(key) ? " *" : ""}<select className={inputClass} value={mapping[key] ?? ""} onChange={e => { const next = { ...mapping }; if (e.target.value) next[key] = e.target.value; else delete next[key]; setMapping(next); }}><option value="">Choose column</option>{inspection.headers.map(header => <option key={header}>{header}</option>)}</select></label>)}</div>
      {Object.entries(inspection.unit_fields ?? {}).filter(([field]) => mapping[field]).map(([field, allowed]) => <label key={field} className="block">Unit of “{mapping[field]}” ({field.replaceAll("_", " ")}){headerUnit(field) ? `: the column's name says ${headerUnit(field)}` : " *"}
        <select id={`unit_${field}`} className={inputClass} value={units[field] ?? headerUnit(field) ?? ""} onChange={e => setUnits({ ...units, [field]: e.target.value })}>
          {!headerUnit(field) && <option value="">Declare the unit (SRS FR2.41)</option>}
          {allowed.map(unit => <option key={unit} value={unit}>{unit === "cm" ? "cm (converted to mm)" : unit === "1-9" ? "1–9 scale (converted to 1–5)" : unit === "1-5" ? "1–5 scale" : unit}</option>)}
        </select></label>)}
      <label className="block">Date format of slashed dates (SRS FR2.34)<select id="date_format" className={inputClass} value={dateFormat} onChange={e => setDateFormat(e.target.value)}><option value="">None: dates are YYYY-MM-DD only</option><option value="day/month">Day/month (3/4/2025 is 3 April)</option><option value="month/day">Month/day (3/4/2025 is 4 March)</option></select></label>
      <p className="text-sm dash-muted">Dates: YYYY-MM-DD, or slashed under the format chosen above; a two-digit year is refused. N/A, - and ? read as blank; 7.0 reads as 7; several values (7,8), a range (6-7) or text in a number field is refused. CL in mm or cm and BCS on the 1–5 or 1–9 scale, as declared or named by the column. Stage: 4–8. Grade: 1–4. Resolved pregnancy outcomes require the check date. ET numbers must be unique within your organization.</p>
      <label className="block">Data source<select className={inputClass} value={sourceType} onChange={e => setSourceType(e.target.value)}><option value="real_internal">Real internal observations</option><option value="external_collaboration">External collaboration</option><option value="public_dataset">Public dataset</option><option value="synthetic_demo">Synthetic demonstration (staging only)</option></select></label>
      {sourceType === "synthetic_demo" && <p role="note" data-synthetic className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">Synthetic data: these rows are invented for demonstration, not observations. They stay in this staging area; the records, dashboards, results pages and models never include them.</p>}
      <label className="block">Source reference / permission *<input minLength={5} maxLength={1000} className={inputClass} value={reference} onChange={e => setReference(e.target.value)} /></label>
      <Button disabled={busy || reference.trim().length < 5 || unitMissing || inspection.required.some(key => !mapping[key])} onClick={preview}>Validate and save preview</Button></>}
    </CardContent></Card>
    {selected && report && <Card><CardHeader><CardTitle>2. Review: {selected.filename}</CardTitle></CardHeader><CardContent className="space-y-4">
      {selected.source_type === "synthetic_demo" && <p role="note" data-synthetic className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">Synthetic data: these rows are invented for demonstration, not observations. They stay in this staging area; the records, dashboards, results pages and models never include them.</p>}
      <p>{selected.source_type} · {selected.source_reference} · {selected.status}</p>
      {report.repeat_of && <p role="note" data-repeat-of className="rounded-lg border-2 border-[#7a5a12]/60 bg-[#f8f1e3] p-3 text-sm font-semibold text-[#7a5a12]">This same file was imported before: {report.repeat_of.filename}, {report.repeat_of.status} on {report.repeat_of.imported_at?.slice(0, 10) ?? "an unrecorded date"} by {report.repeat_of.imported_by}. Importing it again was confirmed; rows already recorded are listed below as matching records and are not imported twice (SRS FR2.35).</p>}
      <p>Total: {report.total} · Accepted: {report.accepted} · Rejected: {report.rejected} · Duplicate: {report.duplicate} · Incomplete: {report.incomplete}</p>
      {!!report.unmapped_columns?.length && <p>Columns not mapped: {report.unmapped_columns.join(", ")}. Their original values remain in the source CSV.</p>}
      {report.units && Object.keys(report.units).length > 0 && <ul data-import-units className="text-sm">{Object.entries(report.units).map(([field, u]) => <li key={field}>{field.replaceAll("_", " ")} from “{u.column}” in {u.unit}{u.converted ? `, ${u.converted}` : ""} (SRS FR2.41)</li>)}</ul>}
      {!!report.unit_warnings?.length && <ul role="note" className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm">{report.unit_warnings.map(w => <li key={w}>{w}</li>)}</ul>}
      {!!report.wrong_column?.length && <div data-wrong-column className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm"><p className="font-semibold">Values that look written in the wrong column (SRS FR2.40)</p><ul>{report.wrong_column.map(w => <li key={w.field}>{w.field.replaceAll("_", " ")} from “{w.column}”: {w.rows} row{w.rows === 1 ? "" : "s"}; check the mapping</li>)}</ul></div>}
      {!!report.disagreements?.length && <div data-disagreements className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm"><p className="font-semibold">Two columns for one field disagree (SRS FR2.39)</p><ul>{report.disagreements.slice(0, 50).map(d => <li key={`${d.row}-${d.field}-${d.columns[1]}`}>Row {d.row}: {d.field.replaceAll("_", " ")}: “{d.columns[0]}” says {d.values[0]}, “{d.columns[1]}” says {d.values[1]}</li>)}</ul>{report.disagreements.length > 50 && <p>…and {report.disagreements.length - 50} more, listed by row below.</p>}</div>}
      {report.missing_by_field && <details><summary className="cursor-pointer">Missing values by field</summary><dl className="mt-2 grid grid-cols-2 gap-2">{Object.entries(report.missing_by_field).map(([key, count]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{count} / {report.total}</dd></div>)}</dl></details>}
      {report.creates && <div data-import-creates><p className="font-semibold">Importing would create (SRS FR2.44)</p><ul className="text-sm">{Object.entries(report.creates).map(([kind, made]) => <li key={kind}>{made.count} new {kind}{made.count ? `: ${made.names.join(", ")}${made.count > made.names.length ? ", …" : ""}` : ""}</li>)}</ul></div>}
      {!!report.near_duplicates?.length && <div data-near-duplicates className="rounded-lg border border-[#7a5a12]/40 bg-white p-3 text-sm"><p className="font-semibold">Possible duplicate tags (SRS FR2.30)</p><ul>{report.near_duplicates.map(f => <li key={`${f.row}-${f.field}`}>Row {f.row}: {f.field.replace("_", " ")} “{f.value}” may be {f.matches.map(m => `“${m}”`).join(", ")}</li>)}</ul>{selected.status === "preview" && <label className="mt-2 flex items-center gap-2"><input id="confirm_near" type="checkbox" checked={confirmNear} onChange={e => setConfirmNear(e.target.checked)} />These are different animals: import the tags as written (or correct the file and validate again)</label>}</div>}
      {!!report.matching_records?.length && <div data-matching-records className="space-y-2 text-sm"><p className="font-semibold">Rows matching a recorded transfer (SRS FR2.36): skipped unless you give a reason to update</p>{report.matching_records.map(m => <div key={m.row} className="rounded-lg border border-[var(--border)] bg-white p-2"><p>Row {m.row}: ET {m.et_number}{m.differences.length ? "" : ": no difference"}</p><ul className="ml-4 list-disc">{m.differences.map(d => <li key={d.field}>{d.field.replaceAll("_", " ")}: recorded {String(d.recorded ?? "blank")}, in the file {String(d.in_file ?? "blank")}{d.updatable ? "" : " (changed on the transfer's page, not by an import)"}</li>)}</ul>{selected.status === "preview" && m.differences.some(d => d.updatable) && <label className="mt-1 block">Reason to update ET {m.et_number} (leave blank to skip)<input data-update-row={m.row} className={inputClass} value={updates[String(m.row)] ?? ""} onChange={e => setUpdates({ ...updates, [String(m.row)]: e.target.value })} /></label>}{report.updated?.[String(m.row)] && <p>Updated: {report.updated[String(m.row)].join(", ")}</p>}</div>)}</div>}
      <div className="max-h-72 overflow-auto"><table className="w-full text-left"><thead><tr><th>CSV row</th><th>Status</th><th>Correction</th></tr></thead><tbody>{report.rows.map(row => <tr key={row.row}><td className="p-2">{row.row}</td><td>{row.status.replace("_", " ")}</td><td>{[...row.errors, ...(row.warnings ?? [])].join("; ") || "Validated"}</td></tr>)}</tbody></table></div>
      <p className="break-all text-sm dash-muted">Uploaded by {selected.created_by} · SHA-256 {selected.checksum}</p>
      {selected.status === "preview" && selected.source_type !== "synthetic_demo" && <label className="flex items-center gap-2 text-sm"><input id="all_or_nothing" type="checkbox" checked={allOrNothing} onChange={e => setAllOrNothing(e.target.checked)} />Import nothing unless every row is valid (SRS FR2.37); otherwise the valid rows are imported and the others listed</label>}
      {selected.status === "preview" && <Button disabled={busy || (allOrNothing && (report.rejected > 0 || report.duplicate > 0)) || (!report.accepted && !Object.values(updates).some(r => r.trim())) || (!!report.near_duplicates?.length && !confirmNear)} onClick={commit}>{selected.source_type === "synthetic_demo" ? "Keep demo in staging" : allOrNothing && (report.rejected > 0 || report.duplicate > 0) ? `Nothing can be imported: ${report.rejected + report.duplicate} ${report.rejected + report.duplicate === 1 ? "row is" : "rows are"} not valid` : `Import ${report.accepted} accepted rows${Object.values(updates).some(r => r.trim()) ? " and update the rows given a reason" : ""}`}</Button>}
    </CardContent></Card>}
    <Card><CardHeader><CardTitle>Import history</CardTitle></CardHeader><CardContent><ul className="space-y-3">{batches.map(batch => <li key={batch.batch_id}><button className="text-left underline" onClick={() => { setSelected(batch); setMessage(""); }}>{batch.filename} · {batch.source_type} · {batch.status}</button>{batch.source_type === "synthetic_demo" && <strong className="ml-2 rounded bg-[#f8f1e3] px-2 py-0.5 text-xs text-[#7a5a12]">Synthetic</strong>}</li>)}</ul>{!batches.length && <p>No saved imports yet.</p>}</CardContent></Card>
  </div>;
}
