import { useEffect, useState, type FormEvent } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { confirmAction } from "@/lib/confirmAction";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import Working from "@/components/common/Working";

type Document = { retracted_on?: string | null; retraction_note?: string | null; document_id: number; title: string; authors: string; year: number; source_url: string; source_kind: string; rights: string };
type Citation = Document & { passage: number; excerpt: string };
/** A passage kept from the model because it speaks to an AI system (FR9.12); shown as the source holds it. */
type Withheld = Citation & { reason: string };
type Answer = { answer: string; citations: Citation[]; withheld?: Withheld[]; corpus_size: number; limitations: string; mode: string;
  model: string | null; fallback_reason: string | null; notice?: string | null; link?: string | null;
  /** SRS FR9.15: when the papers point different ways, each side quoted with its citations. */
  sides?: { reports: string; quotes: { citation: number; title: string; year: number; sentence: string }[] }[]; sides_note?: string | null };
type RetractionCheck = { checked_on: string | null; papers: number; source?: string; notices: { paper: string; type: string }[] };

const MODE_LABEL: Record<string, string> = {
  generative_rag: "Evidence-grounded synthesis",
  extractive_retrieval: "Retrieved evidence",
  declined_case_question: "Not answered: a question about one animal or case (FR9.13)",
  no_collection: "No collection loaded",
};
const empty = { title: "", authors: "", year: new Date().getFullYear(), source_url: "", source_kind: "peer_reviewed", rights: "", content: "" };

export default function LiteraturePage() {
  const { user } = useAuth();
  const canCurate = ["admin", "organization_admin", "embryologist"].includes(user?.role ?? "");
  const [documents, setDocuments] = useState<Document[]>([]);
  const [checked, setChecked] = useState<RetractionCheck | null>(null);
  const [marking, setMarking] = useState<{ id: number; on: string; note: string } | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [draft, setDraft] = useState(empty);
  // SRS USE-12: a source typed and not saved (often a long text) is asked about before leaving, and kept as a draft.
  const unsavedWork = useUnsavedWork({ form: "literature-source-new", values: draft, initial: empty,
    onRestore: (v) => { setDraft(v); setAdding(true); } });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // SRS PER-6: what is running, shown while it runs (a search; the corpus being loaded).
  const [working, setWorking] = useState("");
  const [adding, setAdding] = useState(false);
  const [loading, setLoading] = useState(true);
  async function refresh() { const { data } = await api.get("/literature/documents"); setDocuments(data.items); setChecked(data.retraction_check ?? null); }
  /** SRS FR9.16: a retracted paper is marked with its notice, stays listed and answers nothing; a wrong mark is taken back. */
  async function retraction(id: number, on: string | null, note: string) {
    setBusy(true); setError("");
    try { await api.put(`/literature/documents/${id}/retraction`, { retracted_on: on, note }); setMarking(null); await refresh(); }
    catch (e) { showError(e); } finally { setBusy(false); }
  }
  function showError(e: unknown) {
    const detail = axios.isAxiosError(e) ? e.response?.data?.detail : null;
    setError(typeof detail === "string" ? detail : "The request failed. Check the fields and try again.");
  }
  useEffect(() => { refresh().catch(showError).finally(() => setLoading(false)); }, []);
  async function ask(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setAnswer(null);
    setWorking("Searching the papers for passages, then wording the answer from them (with the local model, about a minute)…");
    try { setAnswer((await api.post("/literature/query", { question })).data); }
    catch (e) { showError(e); } finally { setBusy(false); setWorking(""); }
  }
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { await api.post("/literature/documents", draft); unsavedWork.saved(); setDraft(empty); setAdding(false); await refresh(); }
    catch (e) { showError(e); } finally { setBusy(false); }
  }
  async function seed() {
    setBusy(true); setError(""); setWorking("Loading the 60 papers and indexing their passages…");
    try { await api.post("/literature/seed"); await refresh(); }
    catch (e) { showError(e); } finally { setBusy(false); setWorking(""); }
  }
  const inputClass = "mt-1 w-full rounded-lg border border-slate-400/40 bg-[var(--background)] p-3 text-[var(--foreground)]";
  return <div className="mx-auto max-w-5xl space-y-6 pb-10">
    <div><h1 className="text-3xl font-bold">Literature Intelligence</h1><p className="mt-2">Explore attributable evidence from your organization’s curated papers and approved SOPs.</p></div>
    {error && <p role="alert" className="rounded-lg border border-red-400 p-3">{error}</p>}
    <Card><CardHeader><CardTitle>Ask the evidence</CardTitle></CardHeader><CardContent>
      <p className="mb-3 text-sm text-[#3F4758]" data-notice="literature-limits">Answers come only from the papers and SOPs listed on this page, each claim citing its passages; a claim they do not support is not shown. Questions about one animal or case are not answered (use the pregnancy estimate), and nothing here is treatment advice: a dose in a paper is not a prescription. An answer can take up to two minutes.</p>
      <form onSubmit={ask} className="space-y-3"><label className="block">Your question *<textarea required minLength={3} maxLength={2000} className={inputClass} value={question} onChange={e => setQuestion(e.target.value)} placeholder="What evidence discusses progesterone and pregnancy after bovine embryo transfer?" /></label>
      <Button disabled={busy || loading} type="submit">{busy ? "Working…" : "Find evidence"}</Button></form>
      {working && <Working className="mt-3" label={working} />}
      <p className="mt-3 text-sm dash-muted">Cited evidence and local AI synthesis when enabled • Human review required</p>
    </CardContent></Card>
    {answer && <section aria-live="polite" aria-label="Answer" data-mode={answer.mode} className="space-y-4"><p className="text-sm font-medium">{MODE_LABEL[answer.mode] ?? answer.mode}{answer.mode === "generative_rag" && answer.model ? ` · ${answer.model}` : ""}</p>{answer.notice && <p role="note" data-note="treatment" className="rounded-lg border border-[#7a5a12]/40 bg-[#7a5a12]/5 p-3 text-sm font-medium text-[#7a5a12]">{answer.notice}</p>}<p className="whitespace-pre-line">{answer.answer}</p>{answer.link && <Link to={answer.link} className="inline-block text-sm font-semibold underline underline-offset-4">Open the pregnancy estimate</Link>}{answer.fallback_reason && <p role="status" className="text-sm">{answer.fallback_reason}</p>}{answer.mode !== "declined_case_question" && answer.mode !== "no_collection" && <p className="text-sm dash-muted">Searched {answer.corpus_size} documents. {answer.limitations}</p>}
      {(answer.sides?.length ?? 0) > 1 && <div data-literature-sides role="note" className="space-y-2 rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-3 text-sm text-[#5c440d]">
        <p className="font-semibold">{answer.sides_note}</p>
        {answer.sides!.map((side) => <div key={side.reports}><p className="font-medium">Reporting {side.reports}:</p><ul className="list-disc pl-5">{side.quotes.map((q) => <li key={`${q.citation}-${q.sentence.slice(0, 20)}`}>“{q.sentence}” [{q.citation}] {q.title}, {q.year}</li>)}</ul></div>)}
      </div>}
      {answer.citations.map((citation, i) => <Card key={`${citation.document_id}-${citation.passage}`}><CardHeader><CardTitle>[{i + 1}] {citation.title}</CardTitle><p>{citation.authors} · {citation.year} · {citation.source_kind === "approved_sop" ? "Approved SOP" : "Peer-reviewed source"} · Passage {citation.passage}</p></CardHeader><CardContent><blockquote className="border-l-4 border-amber-400 pl-4">{citation.excerpt}</blockquote><a className="mt-3 inline-block underline" href={citation.source_url} target="_blank" rel="noopener noreferrer">Open original source</a></CardContent></Card>)}
      {(answer.withheld?.length ?? 0) > 0 && <details aria-label="Passages kept from the model" className="rounded-lg border border-[var(--border)] p-3 text-sm"><summary className="cursor-pointer font-medium">{answer.withheld!.length} passage{answer.withheld!.length === 1 ? " was" : "s were"} kept from the model</summary>{answer.withheld!.map((w) => <div key={`${w.document_id}-${w.passage}`} className="mt-3"><p className="font-medium">{w.title} · {w.year} · Passage {w.passage}</p><p className="opacity-75">{w.reason}</p><blockquote className="mt-1 border-l-4 border-[var(--border)] pl-3">{w.excerpt}</blockquote></div>)}</details>}
    </section>}
    <Card><CardHeader><CardTitle>Curated corpus {loading ? "…" : `(${documents.length} / 50 minimum target)`}</CardTitle></CardHeader><CardContent className="space-y-4">
      {!loading && !documents.length && <p>No sources have been added. A curator can add licensed paper text, abstracts, or approved SOPs with attribution.</p>}
      {canCurate && <Button type="button" onClick={() => setAdding(!adding)}>{adding ? "Close form" : "Add evidence source"}</Button>}
      {canCurate && <Button type="button" disabled={busy} onClick={seed}>Load 60-paper licensed starter corpus</Button>}
      {canCurate && unsavedWork.banner}
      {adding && <form onSubmit={save} className="space-y-3">
        <label className="block">Title *<input required minLength={3} maxLength={500} className={inputClass} value={draft.title} onChange={e => setDraft({ ...draft, title: e.target.value })} /></label>
        <label className="block">Authors or SOP owner *<input required minLength={2} maxLength={1000} className={inputClass} value={draft.authors} onChange={e => setDraft({ ...draft, authors: e.target.value })} /></label>
        <label className="block">Publication year *<input required type="number" min={1900} max={2100} className={inputClass} value={draft.year} onChange={e => setDraft({ ...draft, year: Number(e.target.value) })} /></label>
        <label className="block">Source URL *<input required type="url" maxLength={2000} className={inputClass} value={draft.source_url} onChange={e => setDraft({ ...draft, source_url: e.target.value })} /></label>
        <label className="block">Evidence type<select className={inputClass} value={draft.source_kind} onChange={e => setDraft({ ...draft, source_kind: e.target.value })}><option value="peer_reviewed">Peer-reviewed paper</option><option value="approved_sop">Approved SOP</option></select></label>
        <label className="block">License or permission to use this text *<input required minLength={5} maxLength={1000} className={inputClass} value={draft.rights} onChange={e => setDraft({ ...draft, rights: e.target.value })} placeholder="Record the license or institutional permission" /></label>
        <label className="block">Source text (100–200,000 characters) *<textarea required minLength={100} maxLength={200000} rows={8} className={inputClass} value={draft.content} onChange={e => setDraft({ ...draft, content: e.target.value })} /></label>
        <p className="text-sm dash-muted">Only add text your organization is permitted to store. Verify its authorship and approval status before adding it.</p><Button type="submit" disabled={busy}>Save source</Button>
      </form>}
      <ul className="divide-y divide-slate-400/20">{documents.map(doc => <li key={doc.document_id} className="py-3"><a className="font-medium underline" href={doc.source_url} target="_blank" rel="noopener noreferrer">{doc.title}</a><p className="text-sm dash-muted">{doc.authors} · {doc.year} · {doc.rights}</p>
        {doc.retracted_on && <p data-retracted className="text-sm font-medium text-[#9d3730]">Retracted {doc.retracted_on}: {doc.retraction_note}. It answers nothing. {canCurate && <button type="button" disabled={busy} className="underline" onClick={() => { if (confirmAction(`Take back the retraction mark of “${doc.title}”?`)) void retraction(doc.document_id, null, "The mark was taken back"); }}>Take back</button>}</p>}
        {canCurate && !doc.retracted_on && marking?.id !== doc.document_id && <button type="button" className="text-xs underline" onClick={() => setMarking({ id: doc.document_id, on: "", note: "" })}>Mark as retracted</button>}
        {canCurate && marking?.id === doc.document_id && <form className="mt-2 flex flex-wrap items-end gap-2 text-xs" onSubmit={(e) => { e.preventDefault(); if (confirmAction(`Mark “${doc.title}” as retracted? It will answer nothing.`)) void retraction(doc.document_id, marking.on, marking.note); }}>
          <label>Retracted on *<input required type="date" className="mt-1 block h-8 rounded-lg border border-slate-400/40 px-2" value={marking.on} onChange={(e) => setMarking({ ...marking, on: e.target.value })} /></label>
          <label className="grow">The notice *<input required minLength={5} maxLength={2000} className="mt-1 block h-8 w-full rounded-lg border border-slate-400/40 px-2" value={marking.note} onChange={(e) => setMarking({ ...marking, note: e.target.value })} /></label>
          <Button type="submit" disabled={busy || !marking.on || marking.note.trim().length < 5}>Mark retracted</Button><Button type="button" variant="outline" onClick={() => setMarking(null)}>Cancel</Button></form>}
      </li>)}</ul>
      {checked?.checked_on && <p className="text-xs text-[#3F4758]" data-retraction-check>The starter collection's {checked.papers} papers were last checked for retraction notices on {checked.checked_on} ({checked.source}): {checked.notices.length === 0 ? "none found" : `${checked.notices.length} found`}.</p>}
    </CardContent></Card>
  </div>;
}
