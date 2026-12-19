import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingSkeleton } from "@/components/common/states";
import api from "@/lib/api";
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
