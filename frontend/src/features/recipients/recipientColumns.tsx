import type { Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { paths } from "@/lib/entityPaths";
import type { Recipient } from "@/lib/types";

/**
 * Recipient tags are strings: "007" and "7" are different animals, and the
 * same tag on two farms is two animals (the API's unique key is organisation
 * + farm + tag). Tags are shown as recorded, in monospace.
 */
export const recipientColumns = (hide: string[] = []): Column<Recipient>[] =>
  (
    [
      {
        key: "tag",
        header: "Tag",
        value: (r) => r.tag_id,
        cell: (r) => <EntityLink mono to={paths.recipient(r.recipient_id)}>{r.tag_id}</EntityLink>,
      },
      { key: "farm", header: "Farm", value: (r) => r.farm_location },
      { key: "type", header: "Cow / heifer", value: (r) => r.cow_or_heifer },
      { key: "breed", header: "Breed", value: (r) => r.breed ?? null },
      { key: "age", header: "Age (years)", align: "right", value: (r) => (r.age_years != null ? Number(r.age_years.toFixed(1)) : null) },
      { key: "parity", header: "Parity", align: "right", value: (r) => r.parity ?? null, hidden: true },
      { key: "status", header: "Reproductive status", value: (r) => r.reproductive_status ?? null },
      { key: "prev_et", header: "Previous ETs", headerTitle: "As recorded on the recipient, before this system", align: "right", value: (r) => r.previous_et_count ?? null, hidden: true },
    ] satisfies Column<Recipient>[]
  ).filter((c) => !hide.includes(c.key));
