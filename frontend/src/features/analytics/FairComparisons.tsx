import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingSkeleton } from "@/components/common/states";
import api from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * SRS FR7.13 to FR7.15, FR7.17, FR7.25 and FR7.27 (Phase 7e, DEC-143). Administrators and researchers only. Every step that
 * the records cannot support says so and shows no number; a person is never ranked, and "worth reviewing" is not blame.
 */
function usePart<T>(name: string) {
  return useApiQuery<T>(`research:${name}`, (signal) => api.get<T>(`/research/${name}`, { signal }).then((r) => r.data));
}

const interval = (low: number | null, high: number | null) => (low == null || high == null ? null : `${low.toFixed(1)} to ${high.toFixed(1)}%`);
const rate = (value: number | null) => (value == null ? null : `${value.toFixed(1)}%`);

function Failed({ error }: { error: string | null }) {
  return error ? <p role="alert" className="text-sm text-[#9d3730]">{error}</p> : null;
}
function Note({ children }: { children: string }) {
  return <p className="mt-3 text-xs leading-relaxed text-[#3F4758]">{children}</p>;
}

// ── FR7.27: technicians ──────────────────────────────────────────────────────

type Tech = { technician: string; n: number; pregnant: number; raw_pct: number | null; raw_low_pct: number | null; raw_high_pct: number | null;
  expected_pct: number | null; difference_points: number | null; difference_low: number | null; difference_high: number | null;
  worth_reviewing: string | null; reason: string | null };
type TechAnswer = { minimum: number; programme_pct: number | null; rows: Tech[]; hidden_below_minimum: number; caution: string | null; note: string };

export function TechnicianFairUse() {
  const q = usePart<TechAnswer>("technicians");
  const d = q.data;
  return (
    <Panel title="Technicians, beside what their own cases predict" description="Adjusted for the cases each technician had; sample sizes shown; a technician with too few results is not shown (SRS FR7.27).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={4} label="Comparing technicians with their cases" /> : d && (
        <div data-technicians>
          {d.caution && <p role="note" className="mb-3 rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-2 text-sm text-[#5c440d]">{d.caution}</p>}
          <DataTable caption="Technicians and their cases" rows={d.rows} rowKey={(r) => r.technician} searchable={false} initialSort={{ key: "n", dir: "desc" }}
            emptyTitle={`No technician has ${d.minimum} results yet`}
            columns={[
              { key: "technician", header: "Technician", value: (r) => r.technician },
              { key: "n", header: "With a result", align: "right", value: (r) => r.n },
              { key: "raw", header: "Recorded rate", align: "right", value: (r) => r.raw_pct, cell: (r) => `${rate(r.raw_pct)} (${interval(r.raw_low_pct, r.raw_high_pct)})` },
              { key: "expected", header: "Their cases predict", align: "right", value: (r) => r.expected_pct, cell: (r) => rate(r.expected_pct) ?? "Cannot be compared" },
              { key: "difference", header: "Difference (points)", align: "right", value: (r) => r.difference_points,
                cell: (r) => (r.difference_points == null ? null : `${r.difference_points > 0 ? "+" : ""}${r.difference_points.toFixed(1)} (${r.difference_low!.toFixed(1)} to ${r.difference_high!.toFixed(1)})`) },
              { key: "review", header: "", value: (r) => r.worth_reviewing ?? r.reason ?? "", className: "whitespace-normal",
                cell: (r) => (r.reason ? <span className="text-xs text-[#3F4758]">{r.reason}</span>
                  : r.worth_reviewing === "no" ? <StatusBadge tone="neutral">No clear difference</StatusBadge>
                    : <StatusBadge tone="warning">{`Worth reviewing: ${r.worth_reviewing}`}</StatusBadge>) },
            ] satisfies Column<Tech>[]} />
          <p className="mt-2 text-xs text-[#3F4758]">{d.hidden_below_minimum} technician{d.hidden_below_minimum === 1 ? " has" : "s have"} fewer than {d.minimum} results and {d.hidden_below_minimum === 1 ? "is" : "are"} not shown.</p>
          <Note>{d.note}</Note>
        </div>
      )}
    </Panel>
  );
}

// ── FR7.15: technician x protocol ────────────────────────────────────────────

type Cell = { technician: string; protocol: string; n: number; pregnant: number; raw_pct: number | null; low_pct: number | null; high_pct: number | null };
type Interaction = { cells: Cell[]; hidden_below_minimum: number; minimum: number; available: boolean; reason?: string; p_value: number | null; conclusion?: string; note: string };

export function TechnicianProtocolPanel() {
  const q = usePart<Interaction>("technician-protocol");
  const d = q.data;
  return (
    <Panel title="Technician and protocol together" description="Does a protocol's result depend on who did the transfer? Only where enough cases allow it (SRS FR7.15, FR7.27).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={3} label="Testing the interaction" /> : d && (
        <div data-interaction>
          <p className="mb-2 text-sm">{d.available ? `${d.conclusion} (p = ${d.p_value}).` : d.reason}</p>
          <DataTable caption="Technician and protocol" rows={d.cells} rowKey={(r) => `${r.technician}-${r.protocol}`} searchable={false} emptyTitle={`No pair has ${d.minimum} results`}
            columns={[
              { key: "technician", header: "Technician", value: (r) => r.technician },
              { key: "protocol", header: "Protocol", value: (r) => r.protocol },
              { key: "n", header: "With a result", align: "right", value: (r) => r.n },
              { key: "raw", header: "Recorded rate", align: "right", value: (r) => r.raw_pct, cell: (r) => `${rate(r.raw_pct)} (${interval(r.low_pct, r.high_pct)})` },
            ] satisfies Column<Cell>[]} />
          <p className="mt-2 text-xs text-[#3F4758]">{d.hidden_below_minimum} pair{d.hidden_below_minimum === 1 ? "" : "s"} with fewer than {d.minimum} results not shown.</p>
          <Note>{d.note}</Note>
        </div>
      )}
    </Panel>
  );
}

// ── FR7.14: the protocol ladder ──────────────────────────────────────────────

type Estimate = { rate_pct: number; low_pct: number; high_pct: number };
type LadderRow = { protocol: string; n: number; baseline: boolean; raw_pct: number | null; raw_low_pct: number | null; raw_high_pct: number | null;
  ipw: Estimate | null; aipw: Estimate | null; ipw_reason: string | null; aipw_reason: string | null; conclusion_raw: string | null;
  conclusion_adjusted: string | null; conclusion_changes: boolean; too_few: boolean };
type Ladder = { available: boolean; reason?: string; baseline?: string; cases?: number; rows?: LadderRow[];
  confounding?: { cramers_v_period: number | null; strong: boolean; note: string };
  factors?: { factor: string; odds_ratio: number; low: number; high: number; clear: boolean }[]; factors_reason?: string | null;
  conclusion_changes?: string[]; note?: string };

const step = (e: Estimate | null, reason: string | null) => (e ? `${e.rate_pct.toFixed(1)}% (${e.low_pct.toFixed(1)} to ${e.high_pct.toFixed(1)})` : reason ?? "Cannot be estimated");

export function ProtocolLadderPanel() {
  const q = usePart<Ladder>("protocol-ladder");
  const d = q.data;
  return (
    <Panel title="Protocols, step by step" description="Raw rates, then a check of confounding by period, then rates adjusted for the cases. A step the records cannot support says so (SRS FR7.14).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={5} label="Working through the ladder" /> : d && !d.available ? <p className="text-sm">{d.reason}</p> : d && d.rows && (
        <div data-protocol-ladder>
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            <li>Raw rates with their 95% intervals.</li>
            <li data-confounding>Confounding by period: {d.confounding!.note}</li>
            <li>Weighted rates (IPW) and (4) doubly robust rates (AIPW), adjusting for the cases and the period.</li>
            <li>The factors behind the outcome model, below.</li>
          </ol>
          {(d.conclusion_changes ?? []).length > 0 && <p role="alert" className="mt-2 rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-2 text-sm text-[#5c440d]">Adjustment changes the conclusion for {d.conclusion_changes!.join(", ")}.</p>}
          <DataTable caption="Protocols on the ladder" rows={d.rows} rowKey={(r) => r.protocol} searchable={false} initialSort={{ key: "n", dir: "desc" }}
            columns={[
              { key: "protocol", header: "Protocol", value: (r) => r.protocol, cell: (r) => `${r.protocol}${r.baseline ? " (compared with)" : ""}`, className: "whitespace-normal" },
              { key: "n", header: "With a result", align: "right", value: (r) => r.n },
              { key: "raw", header: "1. Raw", value: (r) => r.raw_pct, cell: (r) => `${rate(r.raw_pct)} (${interval(r.raw_low_pct, r.raw_high_pct)})${r.too_few ? ": few results" : ""}` },
              { key: "ipw", header: "3. Weighted", value: (r) => r.ipw?.rate_pct ?? null, cell: (r) => step(r.ipw, r.ipw_reason), className: "whitespace-normal" },
              { key: "aipw", header: "4. Doubly robust", value: (r) => r.aipw?.rate_pct ?? null, cell: (r) => step(r.aipw, r.aipw_reason), className: "whitespace-normal" },
              { key: "verdict", header: "Against the one compared with", value: (r) => r.conclusion_raw ?? "",
                cell: (r) => (r.baseline ? "" : `${r.conclusion_raw ?? "Too few results"}${r.conclusion_adjusted ? ` (adjusted: ${r.conclusion_adjusted})` : " (no adjusted answer)"}`), className: "whitespace-normal" },
            ] satisfies Column<LadderRow>[]} />
          <h3 className="mt-5 text-sm font-semibold">5. Factors behind the outcome model</h3>
          {d.factors_reason ? <p className="text-sm">{d.factors_reason}</p> : (
            <DataTable caption="Factors of the outcome model" rows={d.factors} rowKey={(r) => r.factor} searchable={false} emptyTitle="No factor varies"
              columns={[
                { key: "factor", header: "Factor", value: (r) => r.factor },
                { key: "odds", header: "Odds ratio", align: "right", value: (r) => r.odds_ratio },
                { key: "ci", header: "95% interval", align: "right", value: (r) => r.low, cell: (r) => `${r.low} to ${r.high}` },
                { key: "clear", header: "", value: (r) => (r.clear ? "Clear" : "Not clear") },
              ]} />
          )}
          <Note>{d.note!}</Note>
        </div>
      )}
    </Panel>
  );
}

// ── FR7.13: bands ────────────────────────────────────────────────────────────

type Band = { band: string; n: number; pregnant: number; rate_pct: number | null; low_pct: number | null; high_pct: number | null; too_few: boolean };
type Bands = { cl: Band[]; cl_recorded: number; cl_missing: number; p4: Band[] | null; p4_reason: string | null; note: string };

function BandTable({ caption, rows }: { caption: string; rows: Band[] }) {
  return <DataTable caption={caption} rows={rows} rowKey={(r) => r.band} searchable={false} emptyTitle="Nothing recorded"
    columns={[
      { key: "band", header: "Band", value: (r) => r.band },
      { key: "n", header: "With a result", align: "right", value: (r) => r.n },
      { key: "pregnant", header: "Pregnant", align: "right", value: (r) => r.pregnant },
      { key: "rate", header: "Rate", align: "right", value: (r) => r.rate_pct, cell: (r) => `${rate(r.rate_pct)}${r.too_few ? " (few results)" : ""}` },
      { key: "ci", header: "95% interval", align: "right", value: (r) => r.low_pct, cell: (r) => interval(r.low_pct, r.high_pct) },
    ]} />;
}

export function BandsPanel() {
  const q = usePart<Bands>("bands");
  const d = q.data;
  return (
    <Panel title="PC1 pregnancy rate by CL size" description="Every transfer with a result and a CL size; not limited by the topbar (SRS FR7.13).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={3} label="Counting by CL size" /> : d && (
        <div data-bands>
          <BandTable caption="PC1 pregnancy rate by CL size" rows={d.cl} />
          <p className="mt-2 text-xs text-[#3F4758]">CL size recorded for {d.cl_recorded.toLocaleString("en-GB")} of the transfers with a result; {d.cl_missing.toLocaleString("en-GB")} have none.</p>
          {d.p4 ? <div className="mt-4"><BandTable caption="PC1 pregnancy rate by progesterone" rows={d.p4} /></div> : <p className="mt-2 text-xs text-[#3F4758]" data-no-p4>{d.p4_reason}</p>}
          <Note>{d.note}</Note>
        </div>
      )}
    </Panel>
  );
}

// ── FR7.17: trends ───────────────────────────────────────────────────────────

type OperatorRow = { technician: string; quarter: string; n: number; pregnant: number; raw_pct: number | null; low_pct: number | null; high_pct: number | null };
type BatchRow = { ivf_batch_id: number; ivf_date: string; cleaved: number; blastocysts: number; rate_pct: number | null; low_pct: number | null; high_pct: number | null; rolling_pct: number | null };
type Trends = { operators: { rows: OperatorRow[]; hidden_below_minimum: number; minimum: number; note: string };
  batches: { rows: BatchRow[]; batches_without_counts: number; window: number; note: string }; embryologists: { reason: string } };

export function TrendsPanel() {
  const q = usePart<Trends>("trends");
  const d = q.data;
  return (
    <Panel title="Success over time, by operator and by batch" description="Subject to the fair use of staff data (SRS FR7.17, FR7.27).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={4} label="Building the trends" /> : d && (
        <div data-trends className="space-y-5">
          <div>
            <h3 className="mb-2 text-sm font-semibold">By operator and quarter</h3>
            <DataTable caption="Operators by quarter" rows={d.operators.rows} rowKey={(r) => `${r.technician}-${r.quarter}`} searchable={false} emptyTitle={`No operator has ${d.operators.minimum} results in a quarter`}
              columns={[
                { key: "technician", header: "Technician", value: (r) => r.technician },
                { key: "quarter", header: "Quarter", value: (r) => r.quarter },
                { key: "n", header: "With a result", align: "right", value: (r) => r.n },
                { key: "rate", header: "Recorded rate", align: "right", value: (r) => r.raw_pct, cell: (r) => `${rate(r.raw_pct)} (${interval(r.low_pct, r.high_pct)})` },
              ]} />
            <p className="mt-2 text-xs text-[#3F4758]">{d.operators.hidden_below_minimum} quarter{d.operators.hidden_below_minimum === 1 ? "" : "s"} with fewer than {d.operators.minimum} results not shown. {d.operators.note} {d.embryologists.reason}</p>
          </div>
          <div>
            <h3 className="mb-2 text-sm font-semibold">Blastocysts by IVF batch</h3>
            <DataTable caption="IVF batches" rows={d.batches.rows} rowKey={(r) => r.ivf_batch_id} searchable={false} emptyTitle="No batch records both counts" initialSort={{ key: "date", dir: "desc" }}
              columns={[
                { key: "date", header: "IVF date", value: (r) => r.ivf_date, cell: (r) => fmtDate(r.ivf_date) },
                { key: "cleaved", header: "Cleaved", align: "right", value: (r) => r.cleaved },
                { key: "blast", header: "Blastocysts", align: "right", value: (r) => r.blastocysts },
                { key: "rate", header: "Rate", align: "right", value: (r) => r.rate_pct, cell: (r) => `${rate(r.rate_pct)} (${interval(r.low_pct, r.high_pct)})` },
                { key: "rolling", header: "Last ten, pooled", align: "right", value: (r) => r.rolling_pct, cell: (r) => rate(r.rolling_pct) },
              ]} />
            <p className="mt-2 text-xs text-[#3F4758]">{d.batches.batches_without_counts} batch{d.batches.batches_without_counts === 1 ? "" : "es"} without both counts left out. {d.batches.note}</p>
          </div>
        </div>
      )}
    </Panel>
  );
}

// ── FR7.25: completeness ─────────────────────────────────────────────────────

type CompletenessRow = { label: string; n: number; missing_pct: Record<string, number | null> };
type Completeness = { fields: { key: string; label: string }[]; overall: CompletenessRow | null; by_month: CompletenessRow[]; by_farm: CompletenessRow[];
  by_technician: CompletenessRow[]; technicians_hidden: number; minimum: number; note: string };

function CompletenessTable({ caption, first, rows, fields }: { caption: string; first: string; rows: CompletenessRow[]; fields: Completeness["fields"] }) {
  return <DataTable caption={caption} rows={rows} rowKey={(r) => r.label} searchable={false} emptyTitle="Nothing recorded"
    columns={[
      { key: "label", header: first, value: (r) => r.label },
      { key: "n", header: "Transfers", align: "right" as const, value: (r) => r.n },
      ...fields.map((f) => ({ key: f.key, header: f.label, align: "right" as const, value: (r: CompletenessRow) => r.missing_pct[f.key] ?? null,
        cell: (r: CompletenessRow) => (r.missing_pct[f.key] == null ? "" : `${r.missing_pct[f.key]!.toFixed(1)}%`) })),
    ]} />;
}

export function CompletenessPanel() {
  const q = usePart<Completeness>("completeness");
  const d = q.data;
  return (
    <Panel title="How much is missing" description="The percentage of transfers with no value for each important field, over time, by technician and by farm (SRS FR7.25).">
      <Failed error={q.error} />
      {q.loading && !d ? <LoadingSkeleton rows={5} label="Counting what is missing" /> : d && (
        <div data-completeness className="space-y-5">
          {d.overall && <CompletenessTable caption="Missing overall" first="" rows={[d.overall]} fields={d.fields} />}
          <CompletenessTable caption="Missing by month" first="Month" rows={d.by_month} fields={d.fields} />
          <CompletenessTable caption="Missing by farm" first="Farm" rows={d.by_farm} fields={d.fields} />
          <CompletenessTable caption="Missing by technician" first="Technician" rows={d.by_technician} fields={d.fields} />
          <p className="text-xs text-[#3F4758]">{d.technicians_hidden} technician{d.technicians_hidden === 1 ? "" : "s"} with fewer than {d.minimum} transfers not shown. {d.note}</p>
        </div>
      )}
    </Panel>
  );
}
