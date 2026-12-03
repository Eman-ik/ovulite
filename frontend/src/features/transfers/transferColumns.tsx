import type { Column } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { PregnancyBadge, StatusBadge } from "@/components/common/StatusBadge";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import type { ETTransferDetail } from "@/lib/types";
import { etLabel } from "@/lib/etNumber";

/**
 * Lookups that turn a transfer's donor tag or sire name into a link. Both
 * keys are unique per organisation and come from the transfer's embryo, so
 * the link is a verified join, not a name match on free text.
 */
export interface TransferLinkMaps {
  donorIdByTag?: Map<string, number>;
  sireIdByName?: Map<string, number>;
}

/**
 * Unresolved data-quality issues on a transfer: stored values that break an entry rule (data_issues), questions an
 * import recorded instead of resolving (open_questions) and timing that cannot be right (timing_flags, SRS FR3.14).
 * Servers without these fields report none.
 */
export function transferIssues(t: Pick<ETTransferDetail, "data_issues" | "open_questions" | "timing_flags">) {
  const rules = t.data_issues ?? [];
  const questions = t.open_questions ?? 0;
  const timing = t.timing_flags ?? [];
  const parts = [
    rules.length ? `breaks ${rules.length === 1 ? "an entry rule" : `${rules.length} entry rules`}` : null,
    questions ? `${questions} open question${questions === 1 ? "" : "s"}` : null,
    timing.length ? "implausible timing" : null,
  ].filter(Boolean);
  return { rules, questions, timing, any: rules.length > 0 || questions > 0 || timing.length > 0,
    summary: parts.length ? parts.join("; ") : null };
}

export function transferColumns(
  maps: TransferLinkMaps = {},
  { hide = [] as string[] }: { hide?: string[] } = {}
): Column<ETTransferDetail>[] {
  const cols: Column<ETTransferDetail>[] = [
    {
      key: "transfer_id",
      header: "ET",
      headerTitle: "ET number on the transfer register",
      value: (t) => t.et_number,
      cell: (t) => <EntityLink to={paths.transfer(t.transfer_id)}>{etLabel(t)}</EntityLink>,
    },
    {
      key: "issues",
      header: "Data",
      headerTitle: "Unresolved data-quality issues: stored values that break an entry rule, open questions from the import, and implausible timing (FR3.14)",
      value: (t) => transferIssues(t).summary,
      cell: (t) => {
        const issues = transferIssues(t);
        if (!issues.any) return null;
        return (
          <span className="inline-flex flex-wrap gap-1">
            {issues.rules.length > 0 && <StatusBadge tone="danger" title={issues.rules.join("\n")}>Entry rule</StatusBadge>}
            {issues.questions > 0 && (
              <StatusBadge tone="warning" title="Questions the source records leave open; see the transfer page">
                {issues.questions} open
              </StatusBadge>
            )}
            {issues.timing.length > 0 && (
              <span data-issue="timing">
                <StatusBadge tone="warning" title={issues.timing.join("\n")}>Timing</StatusBadge>
              </span>
            )}
          </span>
        );
      },
    },
    { key: "et_date", header: "Date", value: (t) => t.et_date, cell: (t) => fmtDate(t.et_date) },
    { key: "farm", header: "Farm", value: (t) => t.farm_location, cell: (t) => (t.farm_location ? <FarmClientLink to={paths.farmLocation(t.farm_location)}>{t.farm_location}</FarmClientLink> : null) },
    {
      key: "recipient",
      header: "Recipient",
      value: (t) => t.recipient_tag,
      cell: (t) => <EntityLink mono to={t.recipient_id ? paths.recipient(t.recipient_id) : null}>{t.recipient_tag}</EntityLink>,
    },
    {
      key: "donor",
      header: "Donor",
      value: (t) => t.donor_tag,
      cell: (t) => {
        const id = t.donor_tag ? maps.donorIdByTag?.get(t.donor_tag) : undefined;
        return <EntityLink mono to={id ? paths.donor(id) : null}>{t.donor_tag}</EntityLink>;
      },
    },
    {
      key: "sire",
      header: "Sire",
      value: (t) => t.sire_name,
      cell: (t) => {
        const id = t.sire_name ? maps.sireIdByName?.get(t.sire_name) : undefined;
        return <EntityLink to={id ? paths.sire(id) : null}>{t.sire_name}</EntityLink>;
      },
    },
    // Stage and grade are two things (owner, 3 December): two columns, the stage linking to the embryo's record.
    {
      key: "embryo",
      header: "Stage",
      headerTitle: "The embryo's IETS stage (1 to 9); opens the embryo's record",
      align: "right",
      value: (t) => t.embryo_stage,
      cell: (t) =>
        t.embryo_id && t.embryo_stage != null ? <EmbryoLink id={t.embryo_id}>{t.embryo_stage}</EmbryoLink> : t.embryo_stage,
    },
    {
      key: "embryo_grade",
      header: "Grade",
      headerTitle: "The embryo's quality grade: 1 good, 2 fair, 3 poor",
      align: "right",
      value: (t) => t.embryo_grade,
    },
    { key: "fresh_or_frozen", header: "Fresh / frozen", value: (t) => t.fresh_or_frozen },
    { key: "technician", header: "Technician", value: (t) => t.technician_name },
    { key: "assistant", header: "Assistant", value: (t) => t.assistant_name, hidden: true },
    {
      key: "cl",
      header: "CL",
      headerTitle: "Corpus luteum side and size at transfer",
      value: (t) => (t.cl_measure_mm != null ? Number(t.cl_measure_mm) : null),
      cell: (t) => [t.cl_side, t.cl_measure_mm != null ? `${Number(t.cl_measure_mm)} mm` : null].filter(Boolean).join(" · ") || null,
    },
    { key: "protocol", header: "Protocol", value: (t) => t.protocol_name, hidden: true },
    { key: "customer", header: "Client", value: (t) => t.customer_id, hidden: true },
    {
      key: "pc1",
      header: "PC1",
      headerTitle: "First pregnancy check, interpreted (recorded value shown beside it)",
      value: (t) => readPregnancy(t.pc1_result).label,
      cell: (t) => <PregnancyBadge value={t.pc1_result} />,
    },
    { key: "pc1_date", header: "PC1 date", value: (t) => t.pc1_date, cell: (t) => (t.pc1_date ? fmtDate(t.pc1_date) : null), hidden: true },
    {
      key: "pc2",
      header: "PC2",
      headerTitle: "Second pregnancy check, as recorded on the transfer",
      value: (t) => (t.pc2_result ? readPregnancy(t.pc2_result).label : null),
      cell: (t) => (t.pc2_result ? <PregnancyBadge value={t.pc2_result} /> : null),
      hidden: true,
    },
  ];
  return cols.filter((c) => !hide.includes(c.key));
}

export function linkMaps(
  donors: Array<{ donor_id: number; tag_id: string }> | undefined,
  sires: Array<{ sire_id: number; name: string }> | undefined
): TransferLinkMaps {
  return {
    donorIdByTag: new Map((donors ?? []).map((d) => [d.tag_id, d.donor_id])),
    sireIdByName: new Map((sires ?? []).map((s) => [s.name, s.sire_id])),
  };
}
