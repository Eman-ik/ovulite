import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { animalPath, type AnimalKind } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllDonors, useAllRecipients, useAllSires, useAllTransfers } from "@/lib/resources";
import { cn } from "@/lib/utils";
import { AnimalStatusBadge } from "./AnimalStatusPanel";

/**
 * Donors, sires and recipients are separate tables. A donor and a recipient
 * with the same tag are two rows here: nothing in the data says they are one
 * animal, so the registry does not merge them.
 */

interface AnimalRow {
  key: string;
  kind: AnimalKind;
  id: number;
  label: string;
  breed: string | null;
  farm: string | null;
  detail: string | null;
  transfers: number;
  lastTransfer: string | null;
  status: string;  // SRS FR2.27: Active, Sold or moved, Died or Culled
}

const KIND: Record<AnimalKind, { label: string; tone: Tone }> = {
  donor: { label: "Donor", tone: "info" },
  sire: { label: "Sire", tone: "neutral" },
  recipient: { label: "Recipient", tone: "positive" },
};

const FILTERS: Array<{ key: "all" | AnimalKind; label: string }> = [
  { key: "all", label: "All" },
  { key: "donor", label: "Donors" },
  { key: "sire", label: "Sires" },
  { key: "recipient", label: "Recipients" },
];

const columns: Column<AnimalRow>[] = [
  {
    key: "label",
    header: "Tag / name",
    value: (r) => r.label,
    cell: (r) => <EntityLink mono={r.kind !== "sire"} to={animalPath(r.kind, r.id)}>{r.label}</EntityLink>,
  },
  { key: "kind", header: "Role", value: (r) => KIND[r.kind].label, cell: (r) => <StatusBadge tone={KIND[r.kind].tone}>{KIND[r.kind].label}</StatusBadge> },
  { key: "status", header: "Status", headerTitle: "Active, sold or moved, died or culled (SRS FR2.27)", value: (r) => r.status, cell: (r) => <AnimalStatusBadge status={r.status} /> },
  { key: "breed", header: "Breed", value: (r) => r.breed },
  { key: "farm", header: "Farm", headerTitle: "Recorded for recipients only; donors and sires carry no farm", value: (r) => r.farm },
  { key: "detail", header: "Status / type", headerTitle: "Recipient: reproductive status or cow/heifer. Sire: semen type.", value: (r) => r.detail },
  { key: "transfers", header: "Transfers", headerTitle: "Transfers this animal took part in, in its role", align: "right", value: (r) => r.transfers },
  { key: "last", header: "Last transfer", value: (r) => r.lastTransfer, cell: (r) => (r.lastTransfer ? fmtDate(r.lastTransfer) : null) },
];

export default function AnimalsPage() {
  const { user } = useAuth();
  const permissions = getPermissions(user?.role);
  const canRegister = permissions.canEnterLabData || permissions.canEnterETData;
  const { farm } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const kind = (FILTERS.find((f) => f.key === params.get("kind"))?.key ?? "all") as "all" | AnimalKind;

  const donors = useAllDonors();
  const sires = useAllSires();
  const recipients = useAllRecipients();
  const transfers = useAllTransfers();
  const queries = [donors, sires, recipients, transfers];
  const loading = queries.some((q) => q.loading && !q.data);
  const error = queries.find((q) => q.error)?.error ?? null;

  const rows = useMemo<AnimalRow[]>(() => {
    const byDonor = new Map<string, string[]>();
    const bySire = new Map<string, string[]>();
    const byRecipient = new Map<number, string[]>();
    const push = <K,>(m: Map<K, string[]>, k: K | null | undefined, d: string) => {
      if (k == null) return;
      const list = m.get(k) ?? [];
      list.push(d);
      m.set(k, list);
    };
    for (const t of transfers.data ?? []) {
      push(byDonor, t.donor_tag, t.et_date);
      push(bySire, t.sire_name, t.et_date);
      push(byRecipient, t.recipient_id, t.et_date);
    }
    const last = (dates?: string[]) => (dates?.length ? [...dates].sort().at(-1)! : null);

    return [
      ...(donors.data ?? []).map((d) => ({
        key: `donor-${d.donor_id}`, kind: "donor" as const, id: d.donor_id, label: d.tag_id, breed: d.breed, farm: null, detail: null,
        transfers: byDonor.get(d.tag_id)?.length ?? 0, lastTransfer: last(byDonor.get(d.tag_id)), status: d.status ?? "Active",
      })),
      ...(sires.data ?? []).map((s) => ({
        key: `sire-${s.sire_id}`, kind: "sire" as const, id: s.sire_id, label: s.name, breed: s.breed, farm: null, detail: s.semen_type,
        transfers: bySire.get(s.name)?.length ?? 0, lastTransfer: last(bySire.get(s.name)), status: s.status ?? "Active",
      })),
      ...(recipients.data ?? [])
        .filter((r) => !farm || r.farm_location === farm)
        .map((r) => ({
          key: `recipient-${r.recipient_id}`, kind: "recipient" as const, id: r.recipient_id, label: r.tag_id, breed: r.breed ?? null, farm: r.farm_location,
          detail: r.reproductive_status ?? r.cow_or_heifer, transfers: byRecipient.get(r.recipient_id)?.length ?? 0, lastTransfer: last(byRecipient.get(r.recipient_id)),
          status: r.status ?? "Active",
        })),
    ];
  }, [donors.data, sires.data, recipients.data, transfers.data, farm]);

  const counts = useMemo(() => {
    const c = { all: rows.length, donor: 0, sire: 0, recipient: 0 };
    for (const r of rows) c[r.kind] += 1;
    return c;
  }, [rows]);
  const shown = kind === "all" ? rows : rows.filter((r) => r.kind === kind);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Farm operations"
        title="Animal Registry"
        description="Donors, sires and recipients. Identifiers are shown exactly as recorded, leading zeros and punctuation included; the same tag on two farms is two animals."
        scope={{ farm: "Farm applies to recipients only; donors and sires carry no farm.", dates: "Animals are listed regardless of the date range." }}
        actions={
          canRegister ? (
            <Link to="/animals/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">
              <Plus className="h-4 w-4" aria-hidden /> Register animal
            </Link>
          ) : undefined
        }
      />
      <Panel>
        <DataTable
          caption="Animal registry"
          rows={loading ? undefined : shown}
          columns={columns}
          rowKey={(r) => r.key}
          rowHref={(r) => animalPath(r.kind, r.id)}
          loading={loading}
          error={error}
          onRetry={() => queries.forEach((q) => q.reload())}
          searchPlaceholder="Search tag, name, breed or farm"
          exportName={`ovulite-animals-${kind}`}
          initialSort={{ key: "label", dir: "asc" }}
          emptyTitle="No animals registered"
          toolbar={
            <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by role">
              {FILTERS.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  aria-pressed={kind === f.key}
                  onClick={() =>
                    setParams((p) => {
                      const n = new URLSearchParams(p);
                      if (f.key === "all") n.delete("kind");
                      else n.set("kind", f.key);
                      return n;
                    }, { replace: true })
                  }
                  className={cn(
                    "h-9 rounded-xl border px-3 text-xs font-medium",
                    kind === f.key ? "border-[#2E3645] bg-[#2E3645] text-[#EAF1F1]" : "border-[var(--border)] bg-white text-[var(--foreground)] hover:bg-black/[0.03]"
                  )}
                >
                  {f.label} {!loading && <span className="opacity-80">({counts[f.key].toLocaleString("en-GB")})</span>}
                </button>
              ))}
            </div>
          }
        />
      </Panel>
    </div>
  );
}
