import { useMemo, useState } from "react";
import { DataTable } from "./DataTable";
import { EntityLink } from "./EntityLink";
import { GroupRateChart } from "./GroupRateChart";
import { StatusBadge, type Tone } from "./StatusBadge";
import { verdict, wilson, type Role } from "@/lib/chartPalette";
import { tallyPregnancy } from "@/lib/pregnancy";

/** Below this many resolved transfers a group is flagged as a small sample, as the dashboard fades it. */
export const SMALL_SAMPLE = 20;

export interface RateGroup {
  key: string;
  label: string;
  href?: string | null;
  /** First-check results of every transfer in the group, as recorded. */
  results: Array<string | null | undefined>;
}

const VERDICT: Record<Extract<Role, "positive" | "negative" | "volume">, { label: string; tone: Tone }> = {
  positive: { label: "Clearly higher", tone: "positive" },
  negative: { label: "Clearly lower", tone: "negative" },
  volume: { label: "No clear difference", tone: "neutral" },
};

/**
 * Pregnancy rate per group with its 95% Wilson interval and the dashboard's
 * verdict: a group is "clearly" higher or lower only when its whole interval
 * sits above or below the programme rate. Sorted by number of results, not by
 * rate, so a 3-for-3 group does not top the table.
 */
export function GroupRateTable({
  groups,
  groupHeader,
  caption,
  exportName,
  loading,
  error,
}: {
  groups: RateGroup[];
  groupHeader: string;
  caption: string;
  exportName?: string;
  loading?: boolean;
  error?: string | null;
}) {
  const rows = useMemo(() => {
    const all = tallyPregnancy(groups.flatMap((g) => g.results));
    const programme = all.rate;
    return {
      programme,
      programmeN: all.resolved,
      rows: groups.map((g) => {
        const t = tallyPregnancy(g.results);
        const ci = wilson(t.pregnant, t.resolved);
        const v = t.resolved > 0 ? (verdict(t.pregnant, t.resolved, programme) as "positive" | "negative" | "volume") : null;
        return { ...g, t, ci, v };
      }),
    };
  }, [groups]);
  const [showTable, setShowTable] = useState(false);

  return (
    <div>
      <p className="mb-3 text-sm text-[#3F4758]">
        Programme rate for these transfers:{" "}
        <strong className="text-[var(--foreground)]">{rows.programme != null ? `${(rows.programme * 100).toFixed(1)}%` : "— (no data)"}</strong> of{" "}
        {rows.programmeN.toLocaleString("en-GB")} with a first-check result. A group is called clearly higher or lower only when its whole 95% interval sits on
        one side of that rate.
      </p>
      {!loading && !error && (
        <GroupRateChart
          groupHeader={groupHeader}
          programme={rows.programme}
          rows={rows.rows.map((r) => ({ key: r.key, label: r.label, href: r.href, pregnant: r.t.pregnant, resolved: r.t.resolved, noResult: r.t.noResult, ci: r.ci, v: r.v }))}
        />
      )}
      {!loading && !error && rows.rows.length > 0 && (
        <button
          type="button"
          aria-expanded={showTable}
          onClick={() => setShowTable((v) => !v)}
          className="mb-2 rounded-full border border-[#D5DDE6] bg-white px-3 py-1 text-xs font-medium text-[var(--foreground)] hover:bg-[#F1F4F8]"
        >
          {showTable ? "Hide the table" : "Show the table (and export)"}
        </button>
      )}
      {/* Kept in the page when folded, so the browser checks can still read its rows. */}
      <div hidden={!(loading || error || showTable)}>
      <DataTable
        caption={caption}
        rows={loading ? undefined : rows.rows}
        loading={loading}
        error={error}
        rowKey={(r) => r.key}
        exportName={exportName}
        initialSort={{ key: "resolved", dir: "desc" }}
        emptyTitle="No groups in range"
        columns={[
          { key: "group", header: groupHeader, value: (r) => r.label, cell: (r) => <EntityLink to={r.href}>{r.label}</EntityLink> },
          { key: "transfers", header: "Transfers", align: "right", value: (r) => r.results.length },
          { key: "resolved", header: "With a result", headerTitle: "Pregnant + not pregnant at the first check: the rate's denominator", align: "right", value: (r) => r.t.resolved },
          { key: "pregnant", header: "Pregnant", align: "right", value: (r) => r.t.pregnant },
          {
            key: "rate",
            header: "Rate",
            align: "right",
            value: (r) => (r.t.resolved ? r.t.pregnant / r.t.resolved : null),
            cell: (r) => (r.t.resolved ? `${((r.t.pregnant / r.t.resolved) * 100).toFixed(1)}%` : "— (no data)"),  // FR7.21
          },
          {
            key: "ci",
            header: "95% interval",
            align: "right",
            value: (r) => (r.ci ? r.ci[1] - r.ci[0] : null),
            cell: (r) => (r.ci ? `${(r.ci[0] * 100).toFixed(0)}–${(r.ci[1] * 100).toFixed(0)}%` : null),
          },
          {
            key: "verdict",
            header: "Against programme",
            value: (r) => (r.v ? VERDICT[r.v].label : null),
            cell: (r) =>
              r.v ? (
                <span className="inline-flex items-center gap-1.5">
                  <StatusBadge tone={VERDICT[r.v].tone}>{VERDICT[r.v].label}</StatusBadge>
                  {r.t.resolved < SMALL_SAMPLE && <span className="text-xs text-[#3F4758]">few results</span>}
                </span>
              ) : null,
          },
          { key: "noResult", header: "No result yet", align: "right", value: (r) => r.t.noResult, hidden: true },
        ]}
      />
      </div>
    </div>
  );
}
