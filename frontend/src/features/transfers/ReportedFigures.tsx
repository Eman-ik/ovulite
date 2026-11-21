import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { fmtDate } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";

export interface ReportedFigure {
  reported_figure_id: number;
  source: "client_report" | "summary_sheet";
  source_key: string;
  report: string | null;
  report_date: string | null;
  client_name: string | null;
  label: string | null;
  value_as_written: string | null;
  matches_record: boolean | null;
  differences: string | null;
}

/**
 * SRS FR2.50 (Phase 4b, migration 046): what a client report wrote about this transfer, as it wrote it. A view of the
 * record, never a second record: nothing here is counted, and the register's own values above are the ones used.
 */
export function ReportedFigures({ transferId }: { transferId: number }) {
  const figures = useApiQuery<ReportedFigure[]>(`reported-figures:transfer:${transferId}`, (signal) =>
    api.get<ReportedFigure[]>("/reported-figures/", { params: { transfer_id: transferId }, signal }).then((r) => r.data));
  if (!figures.data || figures.data.length === 0) return null;
  return (
    <Panel title="Reported to the client" description="As the client's report wrote it. Not counted: the register's values above are the record.">
      <ul className="space-y-2 text-sm" data-reported-figures>
        {figures.data.map((f) => (
          <li key={f.reported_figure_id} className="rounded-xl border border-[var(--border)] bg-white px-3 py-2">
            <p className="font-medium text-[#2E3645]">
              {f.report ?? f.source_key}{f.report_date ? `, ${fmtDate(f.report_date)}` : ""}
            </p>
            <p className="text-[#3F4758]">
              {f.label ? `${f.label}: ` : ""}{f.value_as_written ?? "no result written"}
            </p>
            {f.matches_record === true && <p className="text-xs text-[#3F4758]">Matches the register.</p>}
            {f.matches_record === false && (
              <p className="text-xs text-[#7a5a12]" data-reported-differs>Differs from the register: {f.differences ?? "not said how"}</p>
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}
