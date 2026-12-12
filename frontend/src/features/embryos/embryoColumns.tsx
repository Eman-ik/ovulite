import type { Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import type { Embryo } from "@/lib/types";
import { embryoName } from "@/lib/embryoNames";

/** Individually recorded embryos. Stage and grade are the codes as recorded (IETS stage 1–9, quality grade 1–3). */
export const embryoColumns = (
  names: { donorTag?: (id: number) => string | undefined; sireName?: (id: number) => string | undefined } = {},
  hide: string[] = []
): Column<Embryo>[] =>
  (
    [
      { key: "embryo", header: "Embryo", value: (e) => embryoName(e), cell: (e) => <EntityLink to={paths.embryo(e.embryo_id)}>{embryoName(e)}</EntityLink> },
      {
        key: "donor",
        header: "Donor",
        value: (e) => (e.donor_id ? names.donorTag?.(e.donor_id) ?? `#${e.donor_id}` : null),
        cell: (e) => (e.donor_id ? <EntityLink mono to={paths.donor(e.donor_id)}>{names.donorTag?.(e.donor_id) ?? `Donor #${e.donor_id}`}</EntityLink> : null),
      },
      {
        key: "sire",
        header: "Sire",
        value: (e) => (e.sire_id ? names.sireName?.(e.sire_id) ?? `#${e.sire_id}` : null),
        cell: (e) => (e.sire_id ? <EntityLink to={paths.sire(e.sire_id)}>{names.sireName?.(e.sire_id) ?? `Sire #${e.sire_id}`}</EntityLink> : null),
      },
      {
        key: "batch",
        header: "IVF batch",
        value: (e) => e.ivf_batch_id,
        cell: (e) => (e.ivf_batch_id ? <EntityLink to={paths.ivfBatch(e.ivf_batch_id)}>#{e.ivf_batch_id}</EntityLink> : null),
      },
      { key: "opu_date", header: "OPU date", value: (e) => e.opu_date, cell: (e) => (e.opu_date ? fmtDate(e.opu_date) : null) },
      { key: "stage", header: "Stage", align: "right", value: (e) => e.stage },
      { key: "grade", header: "Grade", align: "right", value: (e) => e.grade },
      { key: "fresh_or_frozen", header: "Fresh / frozen", value: (e) => e.fresh_or_frozen },
      { key: "freezing_date", header: "Frozen on", value: (e) => e.freezing_date, cell: (e) => (e.freezing_date ? fmtDate(e.freezing_date) : null), hidden: true },
      { key: "cane", header: "Cane", value: (e) => e.cane_number, hidden: true },
      { key: "ai_grade", header: "AI grade", headerTitle: "Grade suggested by the image model, if one was run", align: "right", value: (e) => e.ai_grade, hidden: true },
    ] satisfies Column<Embryo>[]
  ).filter((c) => !hide.includes(c.key));
