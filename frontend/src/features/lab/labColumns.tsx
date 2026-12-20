import type { Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { paths } from "@/lib/entityPaths";
import { fmtDate, fmtFraction } from "@/lib/format";
import type { IVFBatch, OPUSession } from "@/lib/types";
import { NeedsReview } from "@/components/common/NeedsReview";


/**
 * Columns for OPU sessions and IVF batches. Both are batch-level totals: an
 * OPU session's oocyte count is never expanded into individual oocyte rows,
 * and a batch's blastocyst count is not a list of embryos. The API returns
 * every rate here as a 0–1 fraction, or null when a count is missing.
 */

const rate = (v: number | null | undefined) => (v == null ? null : fmtFraction(v));

export const opuColumns = (hide: string[] = []): Column<OPUSession>[] =>
  (
    [
      // SRS FR2.49, REL-10: a session that breaks a rule is listed and counted all the same, marked beside its number with
      // the rule it breaks. The owner removed the mostly empty Review column (CHANGES_WANTED #88, DEC-167).
      { key: "opu_id", header: "OPU", value: (o) => o.opu_id, cell: (o) => <><EntityLink to={paths.opu(o.opu_id)}>#{o.opu_id}</EntityLink>{o.data_issues?.length ? <span className="block"><NeedsReview issues={o.data_issues} correctedWith="canRecordOPU" /></span> : null}</> },
      { key: "date", header: "Date", value: (o) => o.opu_date, cell: (o) => fmtDate(o.opu_date) },
      {
        key: "donor",
        header: "Donor",
        value: (o) => o.donor_tag,
        cell: (o) => (o.donor_id != null
          ? <EntityLink mono to={paths.donor(o.donor_id)}>{o.donor_tag ?? `Donor #${o.donor_id}`}</EntityLink>
          : <span className="font-mono">{o.donor_tag}</span>),
      },
      { key: "farm", header: "Farm", value: (o) => o.farm_location },
      // Hidden, never exported: searching "Needs review" still finds these sessions (FR2.49).
      { key: "review", header: "Review", hidden: true, value: (o) => (o.data_issues?.length ? "Needs review" : "") },
      { key: "technician", header: "Operator", value: (o) => o.technician_name },
      { key: "follicles", header: "Follicles", align: "right", value: (o) => o.total_follicles },
      { key: "recovered", header: "Oocytes recovered", align: "right", value: (o) => o.oocytes_recovered },
      { key: "viable", header: "Viable", align: "right", value: (o) => o.viable_oocytes },
      {
        key: "recovery",
        header: "Recovery",
        headerTitle: "Oocytes recovered ÷ follicles aspirated",
        align: "right",
        value: (o) => o.recovery_rate,
        cell: (o) => rate(o.recovery_rate),
      },
    ] satisfies Column<OPUSession>[]
  ).filter((c) => !hide.includes(c.key));

export const ivfColumns = (hide: string[] = []): Column<IVFBatch>[] =>
  (
    [
      // SRS FR2.49, REL-10: marked beside its number; the Review column was removed (CHANGES_WANTED #42, DEC-167).
      { key: "batch", header: "Batch", value: (b) => b.ivf_batch_id, cell: (b) => <><EntityLink to={paths.ivfBatch(b.ivf_batch_id)}>#{b.ivf_batch_id}</EntityLink>{b.data_issues?.length ? <span className="block"><NeedsReview issues={b.data_issues} correctedWith="canEnterLabData" /></span> : null}</> },
      { key: "date", header: "IVF date", value: (b) => b.ivf_date, cell: (b) => fmtDate(b.ivf_date) },
      // Hidden, never exported: searching "Needs review" still finds these batches (FR2.49).
      { key: "review", header: "Review", hidden: true, value: (b) => (b.data_issues?.length ? "Needs review" : "") },
      {
        key: "opu",
        header: "From OPU",
        value: (b) => b.opu_id,
        cell: (b) => (
          <EntityLink to={paths.opu(b.opu_id)}>
            #{b.opu_id}
            {b.opu_donor_tag ? ` · ${b.opu_donor_tag}` : ""}
          </EntityLink>
        ),
      },
      { key: "sire", header: "Sire", value: (b) => b.sire_name, cell: (b) => <EntityLink to={b.sire_id ? paths.sire(b.sire_id) : null}>{b.sire_name}</EntityLink> },
      { key: "embryologist", header: "Embryologist", value: (b) => b.embryologist_name },
      { key: "used", header: "Oocytes used", align: "right", value: (b) => b.oocytes_used },
      { key: "mature", header: "Mature", align: "right", value: (b) => b.mature_oocytes, hidden: true },
      { key: "cleaved", header: "Cleaved", align: "right", value: (b) => b.cleaved_embryos },
      { key: "blast", header: "Blastocysts", align: "right", value: (b) => b.blastocysts },
      { key: "cleavage_rate", header: "Cleavage", headerTitle: "Cleaved ÷ oocytes used", align: "right", value: (b) => b.cleavage_rate, cell: (b) => rate(b.cleavage_rate) },
      { key: "blast_rate", header: "Blastocyst", headerTitle: "Blastocysts ÷ oocytes used", align: "right", value: (b) => b.blastocyst_rate, cell: (b) => rate(b.blastocyst_rate) },
      { key: "media", header: "Culture media", value: (b) => b.culture_media, hidden: true },
    ] satisfies Column<IVFBatch>[]
  ).filter((c) => !hide.includes(c.key));
