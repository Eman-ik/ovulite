import { useEffect, useState } from "react";
import { goneOn } from "@/lib/animalStatus";
import { useParams, useSearchParams } from "react-router-dom";
import { Syringe } from "lucide-react";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { CycleLinks } from "./CycleLinks";
import { CycleCalving } from "./CycleCalving";
import { SortedSexSelect } from "@/components/common/SortedSexSelect";
import { FindInList } from "@/components/common/FindInList";
import { ofOrderBreed } from "@/lib/orderBreed";
import { useFind } from "@/lib/useFind";
import { useAllClients, useAllProtocols, useAllRecipients, useAllSires, useAllTechnicians } from "@/lib/resources";

/**
 * Artificial insemination (SRS FR4.30–FR4.36, FR7.29; DEC-106): the worklist of checks due, every cycle with its
 * treatment steps, follicle check and decision, the record of an insemination and its pregnancy checks, and the
 * insemination rate, kept apart from every embryo-transfer figure.
 */

interface Cycle {
  cycle_id: number;
  code: string | null;
  animal_tag: string;
  client_id?: number | null;
  client: string | null;
  farm_id?: number | null;
  farm?: string | null;
  decision: string;
  decision_reason: string | null;
  insemination_date: string | null;
  insemination_time: string | null;
  sire: string | null;
  semen_type: string | null;
  /** SRS FR4.31, DR-7 (migration 047). */
  sorted_sex?: string | null;
  straw_batch: string | null;
  technician: string | null;
  status: string;
  days_since: number | null;
  due: boolean;
  overdue: boolean;
}

interface ScheduleStep {
  step_id: number; step_name: string; day_offset: number; due_date: string; days_from_today: number;
  state: string; done_on: string | null; treatment: string | null;
}

interface CycleDetail extends Cycle {
  protocol_id: number | null;
  protocol_name: string | null;
  /** SRS FR4.33: the protocol template's steps from its start date, done or still to give. */
  schedule: ScheduleStep[];
  protocol_start_date: string | null;
  follicle_check_date: string | null;
  follicle_side: string | null;
  follicle_size_mm: number | null;
  follicle_finding: string | null;
  notes: string | null;
  source_reference: string | null;
  treatments: { step: number; treatment_date: string; treatment_time: string | null; treatment: string; protocol_step_id: number | null }[];
  checks: { check_id: number; check_date: string | null; result: string; notes: string | null }[];
  /** SRS FR4.32 (migration 047): the calving or loss, once recorded. */
  calving?: Calving | null;
}

export interface Calving {
  calving_id: number; outcome: string; calving_date: string | null; date_basis: string; recorded_as: string | null;
  calf_sex: string | null; gestation_days: number | null; notes: string | null;
}

/** How a straw's semen reads: "Sexed · sorted to female", "Conventional · not sorted". */
function semenText(type: string | null, sex: string | null | undefined): string | null {
  if (!type) return null;
  if (!sex) return type;
  return `${type} · ${sex === "Not sorted" ? "not sorted" : `sorted to ${sex.toLowerCase()}`}`;
}

interface CycleList { items: Cycle[]; total: number; awaiting: number; overdue: number }
interface Rate { inseminations: number; with_result: number; pregnant: number; awaiting: number; rate_pct: number | null; statement: string }

type Tab = "worklist" | "all" | "new";
const DECISIONS = ["Inseminated", "Not inseminated", "Protocol stopped", "Natural breeding observed"] as const;
const RESULTS = ["Pregnant", "Open", "Recheck", "Lost"] as const;
const input = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return err instanceof Error ? err.message : "Request failed";
}

function localToday(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function statusTone(c: Cycle): string {
  if (c.overdue) return "bg-[#f7e3e1] text-[#9d3730]";
  if (c.status === "Pregnant") return "bg-[#e3f1e6] text-[#2f6b3c]";
  if (c.status === "Awaiting check" || c.status === "Recheck") return "bg-[#fbf1dc] text-[#8a6116]";
  return "bg-black/[0.05] dash-muted-strong";
}

export default function InseminationPage() {
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;
  // /insemination/12 opens the page on that cycle.
  const { inseminationId } = useParams<{ inseminationId: string }>();
  const linked = inseminationId && /^\d+$/.test(inseminationId) ? Number(inseminationId) : null;
  // DEC-181: an insemination order's start opens the form filled from its order line and planned day.
  const [search, setSearch] = useSearchParams();
  const fromOrder = canWrite && search.get("new") === "1" && /^\d+$/.test(search.get("order") ?? "") && /^\d+$/.test(search.get("line") ?? "")
    ? { order: Number(search.get("order")), line: Number(search.get("line")), day: search.get("day") ?? "" } : null;
  const [tab, setTab] = useState<Tab>(fromOrder ? "new" : linked != null ? "all" : "worklist");
  const [list, setList] = useState<CycleList | null>(null);
  const [rate, setRate] = useState<Rate | null>(null);
  const [selected, setSelected] = useState<number | null>(linked);
  const [reloadKey, setReloadKey] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    if (tab === "new") return;
    let stale = false;
    Promise.all([
      api.get<CycleList>("/inseminations/", { params: { view: tab === "worklist" ? "awaiting" : undefined } }),
      api.get<Rate>("/inseminations/rate"),
    ]).then(([l, r]) => { if (!stale) { setList(l.data); setRate(r.data); setError(""); } })
      .catch((err: unknown) => { if (!stale) setError(errorText(err)); });
    return () => { stale = true; };
  }, [tab, reloadKey]);
  const reload = () => setReloadKey((k) => k + 1);

  const tabs: [Tab, string][] = [
    ["worklist", `Worklist (${list?.awaiting ?? "…"} awaiting, ${list?.overdue ?? "…"} overdue)`],
    ["all", "All cycles"],
    ...(canWrite ? ([["new", "Record a cycle"]] as [Tab, string][]) : []),
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold dash-heading"><Syringe className="h-6 w-6" />Artificial Insemination</h1>
        <p className="mt-1 text-sm dash-muted">
          Insemination cycles, their checks, and the insemination pregnancy rate. Kept apart from embryo transfer: no
          figure here enters an ET count or rate.
        </p>
      </div>

      {rate && (
        <div className="dash-card p-4" aria-label="Insemination rate">
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Insemination pregnancy rate</p>
          <p className="mt-1 text-3xl font-semibold dash-heading">{rate.rate_pct != null ? `${rate.rate_pct}%` : "—"}</p>
          <p className="mt-1 text-sm dash-muted">{rate.statement}</p>
        </div>
      )}

      <div className="flex gap-1 rounded-xl bg-black/[0.04] p-1" role="tablist">
        {tabs.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium ${tab === key ? "bg-[var(--card)] dash-heading shadow-sm" : "dash-muted-strong"}`}>
            {label}
          </button>
        ))}
      </div>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}

      {tab === "new" ? (
        fromOrder
          ? <OrderInsemination {...fromOrder} onCreated={(id) => { setSearch({}, { replace: true }); setSelected(id); setTab("all"); reload(); }} />
          : <NewCycleForm onCreated={(id) => { setSelected(id); setTab("all"); reload(); }} />
      ) : (
        <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
          <div className="dash-card overflow-x-auto p-0">
            {list && list.items.length === 0 && (
              <p className="p-4 text-sm dash-muted">{tab === "worklist" ? "No insemination is awaiting a check." : "No cycles recorded."}</p>
            )}
            {list && list.items.length > 0 && (
              <table className="w-full min-w-[640px] text-sm" aria-label="Insemination cycles">
                <thead>
                  <tr className="text-left text-xs dash-muted">
                    {["Cow", "Client", "Inseminated", "Sire / semen", "Status", "Days"].map((h) => <th key={h} className="px-3 py-2 font-semibold">{h}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {list.items.map((c) => (
                    <tr key={c.cycle_id} data-cycle-id={c.cycle_id} onClick={() => setSelected(c.cycle_id)}
                      className={`cursor-pointer border-t border-[var(--border)] hover:bg-black/[0.03] ${selected === c.cycle_id ? "bg-black/[0.04]" : ""}`}>
                      <td className="px-3 py-2 font-medium dash-heading">{c.animal_tag}{c.code ? <span className="ml-1 text-xs dash-muted">{c.code}</span> : null}</td>
                      <td className="px-3 py-2 dash-muted-strong">{c.client ?? <span className="dash-muted">Client not recorded</span>}</td>
                      <td className="whitespace-nowrap px-3 py-2">{c.insemination_date ?? <span className="dash-muted">{c.decision}</span>}</td>
                      <td className="px-3 py-2 dash-muted-strong">{[c.sire, c.semen_type].filter(Boolean).join(" · ") || "—"}</td>
                      <td className="whitespace-nowrap px-3 py-2">
                        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${statusTone(c)}`}>
                          {c.overdue ? `${c.status}, overdue` : c.due ? `${c.status}, due` : c.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 dash-muted">{c.days_since ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div>
            {selected != null ? (
              <CyclePanel cycleId={selected} canWrite={canWrite} onChanged={reload} />
            ) : (
              <p className="dash-card p-4 text-sm dash-muted">Choose a cycle to see its treatment, follicle check and pregnancy checks.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function CyclePanel({ cycleId, canWrite, onChanged }: { cycleId: number; canWrite: boolean; onChanged: () => void }) {
  const [cycle, setCycle] = useState<CycleDetail | null>(null);
  const blankCheck = () => ({ check_date: localToday(), result: "", notes: "" });
  const [form, setForm] = useState(blankCheck);
  // SRS USE-12: a check typed and not saved is asked about before leaving, and kept as a draft for its cycle.
  const unsavedWork = useUnsavedWork({ form: `insemination-check-${cycleId}`, values: form, initial: blankCheck(),
    onRestore: setForm, ready: cycle !== null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // SRS FR4.33: a step of the protocol given, and the decision that ends a running cycle. Nothing chosen in advance.
  const blankStep = () => ({ protocol_step_id: "", treatment_date: "" });
  const [stepForm, setStepForm] = useState(blankStep);
  const stepUnsaved = useUnsavedWork({ form: `insemination-step-${cycleId}`, values: stepForm, initial: blankStep(),
    onRestore: setStepForm, ready: cycle !== null });
  const blankDecision = () => ({ decision: "", insemination_date: "", sire_id: "", semen_type: "", sorted_sex: "", straw_batch: "", decision_reason: "" });
  const [decision, setDecision] = useState(blankDecision);
  const decisionUnsaved = useUnsavedWork({ form: `insemination-decision-${cycleId}`, values: decision, initial: blankDecision(),
    onRestore: setDecision, ready: cycle !== null });
  const sires = useAllSires();

  useEffect(() => {
    let stale = false;
    api.get<CycleDetail>(`/inseminations/${cycleId}`)
      .then(({ data }) => { if (!stale) { setCycle(data); setError(""); } })
      .catch((err: unknown) => { if (!stale) setError(errorText(err)); });
    return () => { stale = true; };
  }, [cycleId]);

  const record = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<CycleDetail>(`/inseminations/${cycleId}/checks`,
        { check_date: form.check_date, result: form.result, notes: form.notes.trim() || null });
      setCycle(data);
      unsavedWork.saved();
      setForm(blankCheck());
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const recordStep = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<CycleDetail>(`/inseminations/${cycleId}/treatments`,
        { protocol_step_id: Number(stepForm.protocol_step_id), treatment_date: stepForm.treatment_date });
      setCycle(data);
      stepUnsaved.saved();
      setStepForm(blankStep());
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const recordDecision = async () => {
    setBusy(true);
    setError("");
    const inseminated = decision.decision === "Inseminated";
    try {
      const { data } = await api.post<CycleDetail>(`/inseminations/${cycleId}/decision`, {
        decision: decision.decision, decision_reason: decision.decision_reason.trim() || null,
        insemination_date: inseminated ? decision.insemination_date || null : null,
        sire_id: inseminated && decision.sire_id ? Number(decision.sire_id) : null,
        semen_type: inseminated && decision.semen_type ? decision.semen_type : null,
        sorted_sex: inseminated && decision.semen_type && decision.sorted_sex ? decision.sorted_sex : null,
        straw_batch: inseminated ? decision.straw_batch.trim() || null : null,
      });
      setCycle(data);
      decisionUnsaved.saved();
      setDecision(blankDecision());
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (!cycle) return <p className="dash-card p-4 text-sm dash-muted">{error || "Loading…"}</p>;
  const running = cycle.decision === "Not recorded" && cycle.protocol_id != null;
  const toGive = cycle.schedule.filter((s) => s.state !== "Done");
  const facts: [string, string | number | null][] = [
    ["Decision", cycle.decision + (cycle.decision_reason ? `: ${cycle.decision_reason}` : "")],
    ["Inseminated", cycle.insemination_date ? `${cycle.insemination_date}${cycle.insemination_time ? ` ${cycle.insemination_time}` : ""}` : null],
    ["Sire", cycle.sire], ["Semen", semenText(cycle.semen_type, cycle.sorted_sex)], ["Straw batch", cycle.straw_batch], ["Technician", cycle.technician],
    ["Client", cycle.client ?? "Client not recorded"],
    ["Farm", cycle.farm ?? "Farm not recorded"],
    ["Protocol", cycle.protocol_name ? `${cycle.protocol_name}${cycle.protocol_start_date ? `, from ${cycle.protocol_start_date}` : ""}` : null],
    ["Follicle check", cycle.follicle_check_date ? [cycle.follicle_check_date, cycle.follicle_side, cycle.follicle_size_mm != null ? `${cycle.follicle_size_mm} mm` : null, cycle.follicle_finding].filter(Boolean).join(" · ") : null],
    ["Notes", cycle.notes], ["Source", cycle.source_reference],
  ];
  return (
    <div className="dash-card space-y-3 p-4 text-sm" aria-label="Insemination cycle">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold dash-heading">{cycle.animal_tag}{cycle.code ? ` · ${cycle.code}` : ""}</h2>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${statusTone(cycle)}`}>{cycle.status}</span>
      </div>
      <dl className="grid grid-cols-[110px_1fr] gap-x-2 gap-y-1">
        {facts.filter(([, v]) => v != null && v !== "").map(([k, v]) => (
          <div key={k} className="contents"><dt className="dash-muted">{k}</dt><dd className="dash-heading">{v}</dd></div>
        ))}
      </dl>
      {/* SRS FR2.52, FR4.30: the client and farm, linked once known. */}
      {canWrite && <CycleLinks key={`${cycle.cycle_id}-${cycle.client_id}-${cycle.farm_id}`} cycle={cycle}
        onSaved={(updated) => { setCycle(updated); onChanged(); }} />}
      {cycle.schedule.length > 0 && (
        <div data-cycle-schedule>
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Protocol schedule</p>
          <ul className="mt-1 space-y-0.5">
            {cycle.schedule.map((s) => (
              <li key={s.step_id}>
                Day {s.day_offset} ({s.due_date}): {s.step_name}{s.treatment && s.treatment !== s.step_name ? ` · ${s.treatment}` : ""}{" "}
                <span className="font-semibold">{s.state === "Done" ? `done ${s.done_on}` : s.state.toLowerCase()}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {canWrite && running && toGive.length > 0 && (
        <div className="rounded-xl bg-[#f6faf7] p-3" aria-label="Record a protocol step">
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record a step given</p>
          {stepUnsaved.banner && <div className="mt-2">{stepUnsaved.banner}</div>}
          <div className="mt-2 grid grid-cols-2 gap-2">
            <label className="text-[11px] dash-muted">Step
              <select id="step_id" value={stepForm.protocol_step_id} onChange={(e) => setStepForm({ ...stepForm, protocol_step_id: e.target.value })} className={input}>
                <option value="" disabled>Choose the step</option>
                {toGive.map((s) => <option key={s.step_id} value={s.step_id}>Day {s.day_offset}: {s.step_name}</option>)}
              </select>
            </label>
            <label className="text-[11px] dash-muted">Given on<input id="step_date" type="date" value={stepForm.treatment_date} onChange={(e) => setStepForm({ ...stepForm, treatment_date: e.target.value })} className={input} /></label>
          </div>
          <button id="stepSaveBtn" type="button" disabled={busy || !stepForm.protocol_step_id || !stepForm.treatment_date} onClick={() => void recordStep()}
            className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
            {busy ? "Saving…" : "Record step"}
          </button>
        </div>
      )}
      {canWrite && running && (
        <div className="rounded-xl bg-[#f6faf7] p-3" aria-label="Record the decision">
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record the decision</p>
          {decisionUnsaved.banner && <div className="mt-2">{decisionUnsaved.banner}</div>}
          <div className="mt-2 grid grid-cols-2 gap-2">
            <label className="text-[11px] dash-muted">Decision
              <select id="dec_decision" value={decision.decision} onChange={(e) => setDecision({ ...decision, decision: e.target.value })} className={input}>
                <option value="" disabled>Choose the decision</option>
                {DECISIONS.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </label>
            {decision.decision === "Inseminated" ? (
              <label className="text-[11px] dash-muted">Date<input id="dec_date" type="date" value={decision.insemination_date} onChange={(e) => setDecision({ ...decision, insemination_date: e.target.value })} className={input} /></label>
            ) : (
              <label className="text-[11px] dash-muted">Reason<input id="dec_reason" value={decision.decision_reason} onChange={(e) => setDecision({ ...decision, decision_reason: e.target.value })} className={input} /></label>
            )}
            {decision.decision === "Inseminated" && (
              <>
                <label className="text-[11px] dash-muted">Sire
                  <select id="dec_sire" value={decision.sire_id} onChange={(e) => setDecision({ ...decision, sire_id: e.target.value })} className={input}>
                    <option value="">Not recorded</option>
                    {(sires.data ?? []).map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
                  </select>
                </label>
                <label className="text-[11px] dash-muted">Semen
                  <select id="dec_semen" value={decision.semen_type} onChange={(e) => setDecision({ ...decision, semen_type: e.target.value, sorted_sex: "" })} className={input}>
                    <option value="">Not recorded</option><option>Conventional</option><option>Sexed</option>
                  </select>
                </label>
                <label className="text-[11px] dash-muted">Sorted to
                  <SortedSexSelect id="dec_sorted_sex" semenType={decision.semen_type} value={decision.sorted_sex}
                    onChange={(v) => setDecision({ ...decision, sorted_sex: v })} className={input} />
                </label>
              </>
            )}
          </div>
          <button id="decSaveBtn" type="button" disabled={busy || !decision.decision} onClick={() => void recordDecision()}
            className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
            {busy ? "Saving…" : "Record decision"}
          </button>
        </div>
      )}
      {cycle.treatments.length > 0 && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Treatment steps</p>
          <ol className="mt-1 space-y-0.5">
            {cycle.treatments.map((t) => <li key={t.step}>{t.step}. {t.treatment_date}{t.treatment_time ? ` ${t.treatment_time}` : ""}: {t.treatment}</li>)}
          </ol>
        </div>
      )}
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Pregnancy checks</p>
        {cycle.checks.length === 0 ? <p className="mt-1 dash-muted">None recorded.</p> : (
          <ul className="mt-1 space-y-0.5" aria-label="Checks">
            {cycle.checks.map((c) => <li key={c.check_id}>{c.check_date ?? "date not recorded"}: <span className="font-semibold">{c.result}</span>{c.notes ? ` (${c.notes})` : ""}</li>)}
          </ul>
        )}
      </div>
      {canWrite && cycle.decision === "Inseminated" && (
        <div className="rounded-xl bg-[#f6faf7] p-3">
          <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Record a check</p>
          {unsavedWork.banner && <div className="mt-2">{unsavedWork.banner}</div>}
          <div className="mt-2 grid grid-cols-2 gap-2">
            <label className="text-[11px] dash-muted">Date<input id="chk_date" type="date" value={form.check_date} onChange={(e) => setForm({ ...form, check_date: e.target.value })} className={input} /></label>
            <label className="text-[11px] dash-muted">Result
              <select id="chk_result" value={form.result} onChange={(e) => setForm({ ...form, result: e.target.value })} className={input}>
                <option value="" disabled>Choose the result</option>
                {RESULTS.map((r) => <option key={r} value={r}>{r === "Open" ? "Open (not pregnant)" : r}</option>)}
              </select>
            </label>
          </div>
          <input aria-label="Check notes" placeholder="Notes (optional)" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={input} />
          <button id="chkSaveBtn" type="button" disabled={busy || !form.result} onClick={() => void record()}
            className="mt-2 h-9 w-full rounded-xl bg-[var(--primary)] text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
            {busy ? "Saving…" : "Record check"}
          </button>
        </div>
      )}
      {/* SRS FR4.32: the calving or loss, by the rules a transfer's follows. */}
      {cycle.decision === "Inseminated" && (
        <CycleCalving cycleId={cycle.cycle_id} calving={cycle.calving ?? null} canWrite={canWrite}
          onSaved={(updated) => { setCycle(updated as CycleDetail); onChanged(); }} />
      )}
      {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}

interface OrderForCycle {
  order_id: number; code: string | null; client_id: number; client_name: string | null; status: string;
  sire_breed?: string | null; recipient_breed?: string | null;
  lines: { line_id: number; line_number: number | null; sire_id: number | null; semen_type: string | null; sorted_sex: string | null }[];
}

/** The insemination of an order's line (DEC-181): the form with the order's client, the line's sire and semen and the
 *  planned day filled in; the cycle serves that line. The cow is chosen here. */
function OrderInsemination({ order, line, day, onCreated }: { order: number; line: number; day: string; onCreated: (cycleId: number) => void }) {
  const q = useApiQuery<OrderForCycle>(`insemination:order:${order}`, (signal) => api.get<OrderForCycle>(`/orders/${order}`, { signal }).then((r) => r.data));
  if (q.error) return <p role="alert" className="text-sm text-[#9d3730]">{q.error}</p>;
  if (!q.data) return <p className="text-sm dash-muted">Loading the order…</p>;
  const o = q.data;
  const l = o.lines.find((x) => x.line_id === line);
  if (!l) return <p role="alert" className="text-sm text-[#9d3730]">That line is not on order {o.code ?? o.order_id}.</p>;
  const semen = l.semen_type === "Conventional" || l.semen_type === "Sexed" ? l.semen_type : "";
  const start = {
    client_id: String(o.client_id), sire_id: l.sire_id != null ? String(l.sire_id) : "", semen_type: semen,
    sorted_sex: semen && l.sorted_sex ? l.sorted_sex : "", insemination_date: /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : localToday(),
  };
  return (
    <div className="space-y-2">
      <p className="dash-card p-3 text-sm" data-insemination-for-order={o.order_id}>
        For order <strong>{o.code ?? `Order ${o.order_id}`}</strong>, line {l.line_number ?? l.line_id}{o.client_name ? ` (${o.client_name})` : ""}: the client,
        sire, semen and planned day are filled from the order. Choose the cow.
      </p>
      <NewCycleForm key={line} start={start} orderLineId={line} sireBreed={o.sire_breed} cowBreed={o.recipient_breed} onCreated={onCreated} />
    </div>
  );
}

function NewCycleForm({ onCreated, start, orderLineId, sireBreed, cowBreed }: {
  onCreated: (cycleId: number) => void; start?: Record<string, string>; orderLineId?: number; sireBreed?: string | null; cowBreed?: string | null;
}) {
  const recipients = useAllRecipients();
  const clients = useAllClients();
  const sires = useAllSires();
  const technicians = useAllTechnicians();
  const protocols = useAllProtocols();
  const blankCycle = () => ({
    recipient_id: "", client_id: "", protocol_id: "", protocol_start_date: "",
    decision: "Inseminated", decision_reason: "", insemination_date: localToday(),
    insemination_time: "", sire_id: "", semen_type: "", sorted_sex: "", straw_batch: "", technician_id: "", follicle_check_date: "",
    follicle_side: "", follicle_size_mm: "", follicle_finding: "", notes: "",
    ...start,
  });
  const [form, setForm] = useState(blankCycle);
  const [steps, setSteps] = useState<{ treatment_date: string; treatment: string }[]>([]);
  // SRS USE-12: the cycle and its treatment steps are asked about before leaving, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: orderLineId ? `insemination-order-line-${orderLineId}` : "insemination-new", values: { form, steps }, initial: { form: blankCycle(), steps: [] },
    onRestore: (v) => { setForm(v.form); setSteps(v.steps); } });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const inseminated = form.decision === "Inseminated";
  // DEC-198: an order that asks for a breed is offered only that breed's sires and cows.
  const sireChoice = ofOrderBreed(sires.data ?? [], sireBreed, "sire", (s) => String(s.sire_id) === form.sire_id);
  const cowChoice = ofOrderBreed(recipients.data ?? [], cowBreed, "cow", (r) => String(r.recipient_id) === form.recipient_id);
  const findCow = useFind(cowChoice.offered, (r) => r.tag_id, (r) => String(r.recipient_id) === form.recipient_id);  // DEC-185

  const save = async () => {
    setBusy(true);
    setError("");
    const num = (v: string) => (v ? Number(v) : null);
    try {
      const { data } = await api.post<{ cycle_id: number }>("/inseminations/", {
        recipient_id: Number(form.recipient_id), client_id: num(form.client_id), decision: form.decision,
        protocol_id: num(form.protocol_id), protocol_start_date: form.protocol_id ? form.protocol_start_date || null : null,
        decision_reason: form.decision_reason.trim() || null,
        insemination_date: inseminated ? form.insemination_date : null,
        insemination_time: inseminated && form.insemination_time ? form.insemination_time : null,
        sire_id: inseminated ? num(form.sire_id) : null, semen_type: inseminated && form.semen_type ? form.semen_type : null,
        sorted_sex: inseminated && form.semen_type && form.sorted_sex ? form.sorted_sex : null,
        straw_batch: inseminated ? form.straw_batch.trim() || null : null, technician_id: num(form.technician_id),
        follicle_check_date: form.follicle_check_date || null, follicle_side: form.follicle_side || null,
        follicle_size_mm: form.follicle_size_mm ? Number(form.follicle_size_mm) : null,
        follicle_finding: form.follicle_finding.trim() || null, notes: form.notes.trim() || null,
        treatments: steps.filter((s) => s.treatment_date && s.treatment.trim()),
        order_line_id: orderLineId ?? null,
      });
      unsavedWork.saved();
      onCreated(data.cycle_id);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="dash-card space-y-4 p-4 text-sm" aria-label="Record an insemination cycle">
      {unsavedWork.banner}
      <div className="grid gap-3 md:grid-cols-3">
        <label className="text-[11px] dash-muted">Cow
          <FindInList id="ins_recipient_find" query={findCow.query} onQuery={findCow.setQuery}
            shown={findCow.shown.length} total={findCow.total} what="cow" />
          <select id="ins_recipient" value={form.recipient_id} onChange={set("recipient_id")} className={input}>
            <option value="" disabled>Choose the cow</option>
            {findCow.shown.map((r) => { const gone = goneOn(r, form.insemination_date); return <option key={r.recipient_id} value={r.recipient_id} disabled={gone !== null}>{r.tag_id}{gone ? ` (${gone})` : ""}</option>; })}
          </select>
          {cowChoice.note && <span className="mt-1 block text-xs text-[#3F4758]" data-note="order-breed">{cowChoice.note}</span>}
        </label>
        <label className="text-[11px] dash-muted">Client (optional)
          <select id="ins_client" value={form.client_id} onChange={set("client_id")} className={input}>
            <option value="">Not known</option>
            {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
          </select>
        </label>
        <label className="text-[11px] dash-muted">Technician
          <select id="ins_technician" value={form.technician_id} onChange={set("technician_id")} className={input}>
            <option value="">Not recorded</option>
            {(technicians.data ?? []).filter((t) => t.active).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
          </select>
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        <label className="text-[11px] dash-muted">Protocol (optional)
          <select id="ins_protocol" value={form.protocol_id} onChange={set("protocol_id")} className={input}>
            <option value="">None</option>
            {(protocols.data ?? []).filter((p) => p.active !== false).map((p) => <option key={p.protocol_id} value={p.protocol_id}>{p.name}</option>)}
          </select>
        </label>
        {form.protocol_id && (
          <label className="text-[11px] dash-muted">Protocol start date
            <input id="ins_protocol_start" type="date" value={form.protocol_start_date} onChange={set("protocol_start_date")} className={input} />
          </label>
        )}
        {form.protocol_id && (
          <p className="text-[11px] dash-muted">
            The protocol's steps are scheduled from its start date and listed on the worklist until the decision is recorded (FR4.33).
          </p>
        )}
      </div>

      <div>
        <p className="text-xs font-semibold uppercase tracking-wide dash-muted">Treatment steps</p>
        {steps.map((s, i) => (
          <div key={i} className="mt-1 grid grid-cols-[160px_1fr_auto] gap-2">
            <input type="date" aria-label={`Step ${i + 1} date`} value={s.treatment_date} className={input}
              onChange={(e) => setSteps(steps.map((x, j) => (j === i ? { ...x, treatment_date: e.target.value } : x)))} />
            <input aria-label={`Step ${i + 1} treatment`} placeholder="Treatment (for example GnRH, CIDR in)" value={s.treatment} className={input}
              onChange={(e) => setSteps(steps.map((x, j) => (j === i ? { ...x, treatment: e.target.value } : x)))} />
            <button type="button" className="mt-1 px-2 text-xs dash-muted" onClick={() => setSteps(steps.filter((_, j) => j !== i))}>Remove</button>
          </div>
        ))}
        <button type="button" className="mt-1 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]"
          onClick={() => setSteps([...steps, { treatment_date: "", treatment: "" }])}>Add a treatment step</button>
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <label className="text-[11px] dash-muted">Follicle check<input type="date" value={form.follicle_check_date} onChange={set("follicle_check_date")} className={input} /></label>
        <label className="text-[11px] dash-muted">Side
          <select value={form.follicle_side} onChange={set("follicle_side")} className={input}><option value="">—</option><option>Left</option><option>Right</option></select>
        </label>
        <label className="text-[11px] dash-muted">Size (mm)<input type="number" step="0.1" min="0" value={form.follicle_size_mm} onChange={set("follicle_size_mm")} className={input} /></label>
        <label className="text-[11px] dash-muted">Finding<input value={form.follicle_finding} onChange={set("follicle_finding")} className={input} /></label>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        <label className="text-[11px] dash-muted">Decision
          <select id="ins_decision" value={form.decision} onChange={set("decision")} className={input}>
            {form.protocol_id && <option value="Not recorded">Not yet: running the protocol</option>}
            {DECISIONS.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        {form.decision !== "Inseminated" && form.decision !== "Not recorded" && (
          <label className="text-[11px] dash-muted md:col-span-2">Reason{form.decision === "Not inseminated" ? " (required)" : ""}
            <input id="ins_reason" value={form.decision_reason} onChange={set("decision_reason")} placeholder="For example, follicle too small" className={input} />
          </label>
        )}
      </div>

      {inseminated && (
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-[11px] dash-muted">Date<input id="ins_date" type="date" value={form.insemination_date} onChange={set("insemination_date")} className={input} /></label>
          <label className="text-[11px] dash-muted">Time<input id="ins_time" type="time" value={form.insemination_time} onChange={set("insemination_time")} className={input} /></label>
          <label className="text-[11px] dash-muted">Sire
            <select id="ins_sire" value={form.sire_id} onChange={set("sire_id")} className={input}>
              <option value="">Not recorded</option>
              {sireChoice.offered.map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
            </select>
            {sireChoice.note && <span className="mt-1 block text-xs text-[#3F4758]" data-note="order-breed">{sireChoice.note}</span>}
          </label>
          <label className="text-[11px] dash-muted">Semen
            <select id="ins_semen" value={form.semen_type} onChange={(e) => setForm({ ...form, semen_type: e.target.value, sorted_sex: "" })} className={input}>
              <option value="">Not recorded</option><option>Conventional</option><option>Sexed</option>
            </select>
          </label>
          {/* SRS FR4.31, DR-7: Female or Male for sexed semen, Not sorted for conventional. */}
          <label className="text-[11px] dash-muted">Sorted to
            <SortedSexSelect id="ins_sorted_sex" semenType={form.semen_type} value={form.sorted_sex}
              onChange={(v) => setForm({ ...form, sorted_sex: v })} className={input} />
          </label>
          <label className="text-[11px] dash-muted">Straw batch<input id="ins_straw" value={form.straw_batch} onChange={set("straw_batch")} className={input} /></label>
        </div>
      )}
      <label className="block text-[11px] dash-muted">Notes<input value={form.notes} onChange={set("notes")} className={input} /></label>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <button id="insSaveBtn" type="button" disabled={busy || !form.recipient_id} onClick={() => void save()}
        className="h-9 rounded-xl bg-[var(--primary)] px-5 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40">
        {busy ? "Saving…" : "Save the cycle"}
      </button>
      <p className="text-[11px] dash-muted">
        A cow that may be pregnant, from a transfer or an earlier insemination, is not inseminated: the server says which
        record holds her.
      </p>
    </div>
  );
}
