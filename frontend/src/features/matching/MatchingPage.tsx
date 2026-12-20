import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DataTable } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { InfoTip } from "@/components/common/InfoTip";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import Working from "@/components/common/Working";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";
import { useEmbryoNames } from "@/lib/embryoNames";

/**
 * Embryo-recipient matching (SRS Module 11, UC-12, UI-11; migration 056, DEC-152). It recommends and never decides: ranking is
 * offered only when the serving model clearly beat chance (FR11.12), the list of eligible recipients always; a choice is kept and
 * records no transfer (FR11.10).
 */

interface Status { available: boolean; reason: string; shortlist: number; evaluation_days: number; farms: string[]; breeds: string[] }
interface EmbryoChoice { embryo_id: number; label: string }
/** DEC-184: Matching opened from a client order: its embryos, its recipient breed, the recipients evaluated for it. */
interface ForOrder { order_id: number; code: string; status: string; recipient_breed: string | null; embryo_ids: number[]; recipient_ids: number[] }
interface Evaluation { date: string; days_before: number; current: boolean; cl_side: string | null; cl_mm: number | null; bcs: number | null; eligibility: string | null }
interface Candidate {
  recipient_id: number; tag: string; farm: string | null; breed: string | null; evaluation: Evaluation | null; protocol: string | null;
  protocol_started: string | null; history: { transfers: number; pregnant: number; with_result: number };
}
interface LeftOut { recipient_id: number; tag: string; reason: string }
interface Ranked {
  rank: number; recipient_id: number; tag: string; evidence: Candidate; timing: string[]; estimate: { percent: number; band: string };
  uncertainty: { level: string; note: string }; reasons: { input: string; value: string | null; raises: boolean }[]; missing: string[];
  out_of_distribution: boolean; ood_reasons: string[];
}
interface Recommendation {
  recommendation_id: number; embryo_id: number; embryo: string | null; planned_for: string; pool_size: number; left_out: LeftOut[]; ranked: Ranked[];
  limitations: string[]; created_at: string; created_by: string | null; status: "Suggested" | "Approved" | "Overridden" | "Declined";
  chosen_tag: string | null; chosen_recipient_id: number | null; choice_reason: string | null; decided_by: string | null; next_step: string;
}

const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const primary = "inline-flex h-9 items-center rounded-xl bg-[#2E3645] px-4 text-sm font-semibold text-[#EAF1F1] disabled:opacity-60";
const plain = "inline-flex h-9 items-center rounded-xl border border-[var(--border)] bg-white px-3 text-sm font-medium hover:bg-black/[0.03] disabled:opacity-60";
const TONE: Record<Recommendation["status"], [string, Tone]> = {
  Suggested: ["Waiting for a decision", "warning"], Approved: ["First one chosen", "info"], Overridden: ["Another chosen", "info"], Declined: ["None chosen", "neutral"],
};

function localToday(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** What is recorded about her, in one line: never an estimate. */
function recorded(c: Candidate): string {
  const e = c.evaluation;
  const seen = e
    ? `${e.cl_mm == null ? "CL size not recorded" : `CL ${e.cl_mm} mm${e.cl_side ? ` ${e.cl_side.toLowerCase()}` : ""}`}, body condition ${e.bcs ?? "not recorded"} (${fmtDate(e.date)}${e.current ? "" : ", an earlier cycle"})`
    : "no evaluation recorded";
  return `${seen}; ${c.protocol ?? "no protocol recorded"}; ${c.history.transfers ? `${c.history.pregnant} pregnant of ${c.history.with_result} earlier results` : "no earlier transfer"}`;
}

export default function MatchingPage() {
  const [search] = useSearchParams();
  const orderParam = search.get("order");
  const orderId = orderParam && /^\d+$/.test(orderParam) ? Number(orderParam) : null;
  const status = useApiQuery<Status>("matching/status", (signal) => api.get<Status>("/matching/status", { signal }).then((r) => r.data));
  const forOrder = useApiQuery<ForOrder>(orderId != null ? `matching/order:${orderId}` : null,
    (signal) => api.get<ForOrder>(`/matching/order/${orderId}`, { signal }).then((r) => r.data));
  const embryos = useApiQuery<EmbryoChoice[]>(`matching/embryos:${orderId ?? "all"}`,
    (signal) => api.get<EmbryoChoice[]>("/matching/embryos", { signal, params: orderId != null ? { order_id: orderId } : undefined }).then((r) => r.data));
  const past = useApiQuery<Recommendation[]>("matching/recommendations", (signal) => api.get<Recommendation[]>("/matching/recommendations", { signal }).then((r) => r.data));
  const [form, setForm] = useState({ embryo_id: "", on_date: localToday(), estrus_date: "", farm: "", breed: "", bcs_min: "", bcs_max: "", shortlist: "" });
  // How many to recommend: the owner asked for 5 to 10 (4 December 2026); Appendix F's value is the default.
  const shortlist = Number(form.shortlist) || status.data?.shortlist || 5;
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const [found, setFound] = useState<{ eligible: Candidate[]; left_out: LeftOut[] } | null>(null);
  const [shown, setShown] = useState<Recommendation | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  // From an order (DEC-184): its breed is chosen once, and the pool may be narrowed to the recipients evaluated for it.
  const [onlyPrepared, setOnlyPrepared] = useState(true);
  const prepared = forOrder.data?.recipient_ids ?? [];
  const narrowed = onlyPrepared && prepared.length > 0;
  const breedSet = useRef(false);
  useEffect(() => {
    if (breedSet.current || !forOrder.data) return;
    breedSet.current = true;
    if (forOrder.data.recipient_breed) setForm((f) => ({ ...f, breed: forOrder.data!.recipient_breed! }));
  }, [forOrder.data]);
  const breeds = [...(status.data?.breeds ?? []), ...(form.breed && !status.data?.breeds.includes(form.breed) ? [form.breed] : [])];
  const filters = () => ({ farm: form.farm || undefined, breed: form.breed || undefined, bcs_min: form.bcs_min ? Number(form.bcs_min) : undefined, bcs_max: form.bcs_max ? Number(form.bcs_max) : undefined,
    recipient_ids: narrowed ? prepared : undefined });

  const list = async (e: FormEvent) => {
    e.preventDefault();
    setBusy("Reading the recipients' records");
    setError("");
    setShown(null);
    try {
      // A list goes as recipient_ids=1&recipient_ids=2, as the server reads it.
      setFound((await api.get("/matching/candidates", { params: { embryo_id: form.embryo_id, on_date: form.on_date, ...filters() }, paramsSerializer: { indexes: null } })).data);
    } catch (err) {
      setFound(null);
      setError(apiErrorMessage(err));
    } finally {
      setBusy("");
    }
  };
  const rank = async () => {
    setBusy("Estimating each recipient with this embryo");
    setError("");
    try {
      const { data } = await api.post<Recommendation>("/matching/recommendations", {
        embryo_id: Number(form.embryo_id), planned_for: form.on_date, estrus_date: form.estrus_date || undefined, shortlist, ...filters() });
      setShown(data);
      past.reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Transfers" title="Matching" description="The recipients who may receive an embryo on a day, with what is recorded about each. It recommends; a person decides, and nothing is recorded from it." />
      {status.error && <p role="alert" className="text-sm text-[#9d3730]">{status.error}</p>}
      {orderId != null && (
        <Panel title={forOrder.data ? `For order ${forOrder.data.code}` : "For an order"}>
          {forOrder.error && <p role="alert" className="text-sm text-[#9d3730]">{forOrder.error}</p>}
          {forOrder.data && (
            <div className="space-y-2 text-sm text-[#2E3645]" data-matching-order={forOrder.data.order_id}>
              <p>
                Only this order's embryos are offered ({embryos.data?.length ?? 0} not yet reserved)
                {forOrder.data.recipient_breed ? `, and the breed is the order's: ${forOrder.data.recipient_breed}` : ""}.{" "}
                <Link className="font-semibold underline underline-offset-4" to={`/orders/${forOrder.data.order_id}`}>Back to the order</Link>
                {" · "}<Link className="font-semibold underline underline-offset-4" to="/matching">Every embryo</Link>
              </p>
              {prepared.length > 0 ? (
                <label className="flex items-center gap-2">
                  <input id="match_only_prepared" type="checkbox" checked={onlyPrepared} onChange={(e) => setOnlyPrepared(e.target.checked)} />
                  Only the {prepared.length} recipient{prepared.length === 1 ? "" : "s"} evaluated for this order
                </label>
              ) : (
                <p className="text-[#3F4758]">No recipient has been evaluated for this order yet: every eligible recipient is listed.</p>
              )}
            </div>
          )}
        </Panel>
      )}
      {/* Where ranking is offered, what its model scored is in the (i) beside its button, once (the owner, 20 December; DEC-197). */}
      {status.data && !status.data.available && (
        <Panel title="Ranking is not offered">
          <p className="max-w-[820px] text-sm text-[#2E3645]" data-matching="unavailable">{status.data.reason}</p>
        </Panel>
      )}

      <Panel title="Embryo and day" description={`A recipient's evaluation counts as this cycle's when it is at most ${status.data?.evaluation_days ?? 7} days before the day.`}>
        <form onSubmit={list} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" data-matching-form>
          <label className="text-sm lg:col-span-2">Embryo <span aria-hidden className="text-[#9d3730]">*</span>
            <select id="match_embryo" required className={control} value={form.embryo_id} onChange={set("embryo_id")}>
              <option value="">{embryos.loading ? "Loading…" : "Choose an embryo"}</option>
              {embryos.data?.map((x) => <option key={x.embryo_id} value={x.embryo_id}>{x.label}</option>)}
            </select>
          </label>
          <label className="text-sm">Day of the transfer <span aria-hidden className="text-[#9d3730]">*</span>
            <input id="match_day" type="date" required className={control} value={form.on_date} onChange={set("on_date")} />
          </label>
          <label className="text-sm">The group's observed heat
            <input id="match_heat" type="date" max={form.on_date} className={control} value={form.estrus_date} onChange={set("estrus_date")} />
          </label>
          <label className="text-sm">Farm
            <select id="match_farm" className={control} value={form.farm} onChange={set("farm")}>
              <option value="">Every farm</option>
              {status.data?.farms.map((f) => <option key={f}>{f}</option>)}
            </select>
          </label>
          <label className="text-sm">Breed
            <select id="match_breed" className={control} value={form.breed} onChange={set("breed")}>
              <option value="">Every breed</option>
              {breeds.map((b) => <option key={b}>{b}</option>)}
            </select>
          </label>
          <label className="text-sm">Body condition from
            <input id="match_bcs_min" type="number" min={1} max={5} step={0.25} className={control} value={form.bcs_min} onChange={set("bcs_min")} />
          </label>
          <label className="text-sm">to
            <input id="match_bcs_max" type="number" min={1} max={5} step={0.25} className={control} value={form.bcs_max} onChange={set("bcs_max")} />
          </label>
          {status.data?.available && (
            <label className="text-sm">Recipients to recommend
              <select id="match_shortlist" className={control} value={String(shortlist)} onChange={set("shortlist")}>
                {[5, 6, 7, 8, 9, 10].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          )}
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
            <button type="submit" className={primary} disabled={Boolean(busy) || !form.embryo_id}>List eligible recipients</button>
            {status.data?.available && (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-[#3F4758]">
                <button type="button" className={plain} disabled={Boolean(busy) || !form.embryo_id} onClick={() => void rank()}>Rank them (top {shortlist})</button>
                <span className="ml-1">Experimental</span>
                <InfoTip label="About the ranking"><span data-matching="available">{status.data.reason}</span></InfoTip>
              </span>
            )}
            {busy && <Working label={busy} />}
            {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
          </div>
        </form>
      </Panel>

      {shown && <Shortlist key={shown.recommendation_id} rec={shown} onDecided={(r) => { setShown(r); past.reload(); }} />}

      {found && !shown && (
        <Panel title={`Eligible recipients (${found.eligible.length})`} description="By tag, in no order of merit: only what is recorded, no estimate. To reserve the embryo for one, plan the transfer on Worklist.">
          <div data-eligible={found.eligible.length}>
            <DataTable caption="Eligible recipients" rows={found.eligible} rowKey={(r) => r.recipient_id} searchable pageSize={25}
              emptyTitle="No eligible recipient matches these filters"
              columns={[
                { key: "tag", header: "Recipient", value: (r) => r.tag, cell: (r) => <EntityLink mono to={paths.recipient(r.recipient_id)}>{r.tag}</EntityLink> },
                { key: "farm", header: "Farm", value: (r) => r.farm },
                { key: "breed", header: "Breed", value: (r) => r.breed },
                { key: "cl", header: "CL", value: (r) => r.evaluation?.cl_mm ?? null, cell: (r) => (r.evaluation?.cl_mm == null ? null : `${r.evaluation.cl_mm} mm ${r.evaluation.cl_side ?? ""}`) },
                { key: "bcs", header: "Body condition", value: (r) => r.evaluation?.bcs ?? null },
                { key: "seen", header: "Evaluated", value: (r) => r.evaluation?.date ?? null, cell: (r) => (r.evaluation ? `${fmtDate(r.evaluation.date)}${r.evaluation.current ? "" : " (an earlier cycle)"}` : null) },
                { key: "protocol", header: "Protocol", value: (r) => r.protocol },
                { key: "before", header: "Earlier transfers", value: (r) => r.history.transfers, cell: (r) => (r.history.transfers ? `${r.history.transfers} (${r.history.pregnant} pregnant of ${r.history.with_result} results)` : "none") },
              ]} />
          </div>
          <LeftOutList rows={found.left_out} />
        </Panel>
      )}

      <Panel title="Recommendations made" description="Each with what was chosen. A choice that differs is kept with its reason, as learning data.">
        <DataTable caption="Recommendations made" rows={past.data} loading={past.loading && !past.data} error={past.error} onRetry={past.reload} rowKey={(r) => r.recommendation_id}
          searchable={false} emptyTitle="None yet"
          columns={[
            { key: "when", header: "Made", value: (r) => r.created_at, cell: (r) => `${fmtDateTime(r.created_at)}${r.created_by ? `, ${r.created_by}` : ""}` },
            { key: "embryo", header: "Embryo", value: (r) => r.embryo_id, cell: (r) => <EmbryoLink id={r.embryo_id} /> },
            { key: "first", header: "Recommended first", value: (r) => r.ranked[0]?.tag ?? null },
            { key: "state", header: "State", value: (r) => r.status, cell: (r) => <StatusBadge tone={TONE[r.status][1]}>{TONE[r.status][0]}</StatusBadge> },
            { key: "chosen", header: "Chosen", value: (r) => r.chosen_tag, cell: (r) => (r.chosen_tag ? `${r.chosen_tag}${r.decided_by ? `, by ${r.decided_by}` : ""}` : null) },
            { key: "reason", header: "Reason given", value: (r) => r.choice_reason, className: "whitespace-normal" },
          ]} />
      </Panel>
    </div>
  );
}

function LeftOutList({ rows }: { rows: LeftOut[] }) {
  if (!rows.length) return null;
  return (
    <details className="mt-4 text-sm" data-left-out={rows.length}>
      <summary className="cursor-pointer font-medium text-[#2E3645]">Left out ({rows.length}), with the reason</summary>
      <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto text-[#3F4758]">
        {rows.map((r) => <li key={r.recipient_id}><EntityLink mono to={paths.recipient(r.recipient_id)}>{r.tag}</EntityLink>: {r.reason}</li>)}
      </ul>
    </details>
  );
}

/** The server's first two limits are true of every shortlist (the model's test, the uncertainty) and go in the (i); any that
 *  follow are about this one and stay on the page. `limitations()` in app/services/matching.py. */
const GENERAL_LIMITS = 2;

/** SRS FR11.4, BR11.4: what is recorded, the estimate and its uncertainty apart; FR11.5: nothing without the person's choice. */
function Shortlist({ rec, onDecided }: { rec: Recommendation; onDecided: (r: Recommendation) => void }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const open = rec.status === "Suggested";
  const choose = async (recipient: Ranked | null) => {
    if (recipient?.rank !== 1 && reason.trim().length < 3) { setError(recipient ? "Say why you choose another than the first." : "Say why none of them is chosen."); return; }
    if (!confirmAction(recipient ? `Choose ${recipient.tag} for embryo ${nameOf(rec.embryo_id)}? Nothing is planned or recorded.` : "Choose none of them? The recommendation is closed.")) return;
    setBusy(true);
    setError("");
    try {
      onDecided((await api.post<Recommendation>(`/matching/recommendations/${rec.recommendation_id}/choice`, { recipient_id: recipient?.recipient_id ?? null, reason: reason.trim() || undefined })).data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel title={`Shortlist for embryo ${nameOf(rec.embryo_id)}, ${fmtDate(rec.planned_for)}`} description={`${rec.ranked.length} of ${rec.pool_size} eligible recipients, the highest estimate first. Experimental: it recommends, a person decides.`}
      info={<span data-ai="shortlist-limits">{rec.limitations.slice(0, GENERAL_LIMITS).join(" ")}</span>}>
      {rec.limitations.length > GENERAL_LIMITS && (
        <ul className="mb-4 max-w-[860px] list-disc space-y-1 pl-5 text-sm text-[#2E3645]" aria-label="Limitations">
          {rec.limitations.slice(GENERAL_LIMITS).map((x) => <li key={x}>{x}</li>)}
        </ul>
      )}
      <ol className="grid gap-3 lg:grid-cols-2" data-shortlist>
        {rec.ranked.map((r) => (
          <li key={r.recipient_id} className="rounded-xl border border-[var(--border)] bg-white/70 p-4 text-sm" data-match={r.tag}>
            <p className="text-base font-semibold text-[#2E3645]">{r.rank}. <EntityLink mono to={paths.recipient(r.recipient_id)}>{r.tag}</EntityLink></p>
            {/* The match is the estimate of this pair, in a whole percent: never a separate compatibility score (DEC-152). */}
            <p className="mt-2 flex flex-wrap items-baseline gap-x-2" data-match-percent={Math.round(r.estimate.percent)}>
              <strong>Match:</strong>
              <span className="text-2xl font-semibold text-[#2E3645]">{Math.round(r.estimate.percent)}%</span>
              <span className="text-[#3F4758]">estimated chance of pregnancy with this embryo ({r.estimate.band})</span>
            </p>
            <p className="mt-1"><strong>Recorded:</strong> {recorded(r.evidence)}</p>
            <p className="mt-1"><strong>Uncertainty:</strong> {r.uncertainty.level}</p>
            {r.reasons.length > 0 && <p className="mt-1"><strong>Reasons:</strong> {r.reasons.map((f) => `${f.input} ${f.value ?? ""} ${f.raises ? "raises" : "lowers"} it`).join("; ")}</p>}
            {r.missing.length > 0 && <p className="mt-1"><strong>Not recorded:</strong> {r.missing.join(", ")}</p>}
            {r.timing.map((t) => <p key={t} className="mt-1 text-[#7a5a12]">{t}</p>)}
            {r.out_of_distribution && <p className="mt-1 text-[#7a5a12]">Unlike the cases the model learned from: {r.ood_reasons.slice(0, 2).join("; ")}</p>}
            {open && <button type="button" className={`mt-3 ${r.rank === 1 ? primary : plain}`} disabled={busy} onClick={() => void choose(r)}>Choose {r.tag}</button>}
          </li>
        ))}
      </ol>
      {open ? (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="min-w-[280px] flex-1 text-sm">Reason, when it is not the first
            <input id="match_reason" className={control} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <button type="button" className={plain} disabled={busy} onClick={() => void choose(null)}>None of these</button>
        </div>
      ) : (
        <p role="status" className="mt-4 text-sm text-[#2E3645]" data-match-decided={rec.status}>
          {rec.chosen_tag ? `${rec.chosen_tag} was chosen${rec.decided_by ? ` by ${rec.decided_by}` : ""}.` : "None was chosen."} {rec.next_step}{" "}
          {rec.chosen_recipient_id && <Link className="font-semibold underline underline-offset-4" to="/activity">Plan the transfer</Link>}
        </p>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-[#9d3730]">{error}</p>}
      <LeftOutList rows={rec.left_out} />
    </Panel>
  );
}
