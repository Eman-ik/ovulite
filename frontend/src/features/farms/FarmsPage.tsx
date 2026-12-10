import { Link } from "react-router-dom";
import { Building2, MapPin, Tractor } from "lucide-react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { RateValue } from "@/components/common/PregnancySummary";
import { StatusBadge } from "@/components/common/StatusBadge";
import { useAuth } from "@/contexts/auth";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { useFarmData, type LocationRow, type SiteRow } from "./farmData";

const rateCols = <T extends LocationRow | SiteRow>(): Column<T>[] => [
  { key: "transfers", header: "Transfers", align: "right", value: (r) => r.transfers.length },
  { key: "recipients", header: "Recipients", align: "right", value: (r) => r.recipients.length },
  { key: "opu", header: "OPU sessions", align: "right", value: (r) => r.opu.length },
  {
    key: "rate",
    header: "Pregnancy rate (PC1)",
    headerTitle: "Pregnant ÷ (pregnant + not pregnant) at the first check. No result yet is left out.",
    align: "right",
    value: (r) => (r.tally.resolved >= 5 ? r.tally.pregnant / r.tally.resolved : null),
    cell: (r) => <RateValue k={r.tally.pregnant} n={r.tally.resolved} />,
  },
  { key: "noResult", header: "No result yet", align: "right", value: (r) => r.tally.noResult, hidden: true },
  { key: "last", header: "Last activity", value: (r) => r.lastDate, cell: (r) => fmtDate(r.lastDate) },
];

const locationCols: Column<LocationRow>[] = [
  {
    key: "name",
    header: "Farm",
    value: (r) => r.name,
    cell: (r) => <EntityLink to={r.site && !r.transfers.length && !r.recipients.length && !r.opu.length ? paths.site(r.site.laboratory_id) : paths.farmLocation(r.name)}>{r.name}</EntityLink>,
  },
  { key: "registered", header: "Registered", value: (r) => (r.site ? "Yes" : "No"), headerTitle: "Whether the farm is in the register (Farms & clients › Sites), as a client's farm is when it is made" },
  ...rateCols<LocationRow>(),
];

const siteCols: Column<SiteRow>[] = [
  { key: "name", header: "Site", value: (r) => r.site.name, cell: (r) => <EntityLink to={paths.site(r.site.laboratory_id)}>{r.site.name}</EntityLink> },
  { key: "code", header: "Code", value: (r) => r.site.code, hidden: true },
  { key: "type", header: "Type", value: (r) => r.site.site_type },
  {
    key: "active",
    header: "Status",
    value: (r) => (r.site.active ? "Active" : "Inactive"),
    cell: (r) => <StatusBadge tone={r.site.active ? "info" : "neutral"}>{r.site.active ? "Active" : "Inactive"}</StatusBadge>,
  },
  ...rateCols<SiteRow>(),
];

/** OPU sessions are lab records; a veterinarian's list leaves the column out rather than showing 0 (DEC-82). */
const withoutLab = <T,>(cols: Column<T>[]) => cols.filter((c) => c.key !== "opu");

export default function FarmsPage() {
  const { user } = useAuth();
  const canManage = getPermissions(user?.role).canManageUsers;
  const d = useFarmData();

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Farm operations"
        title="Farms"
        description="Every farm known to the system: the farms in the register (a client's farm is registered when the client is made) and the farm names recorded on transfers, recipients and OPU sessions, one row per name as the server matches them."
        scope={{ farm: "Every farm is listed here; open one to see its records.", dates: true }}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="Farms" value={d.loading ? undefined : d.locations.length} loading={d.loading} icon={MapPin} detail="Registered farms and farm names on records" />
        <MetricCard label="Registered sites" value={d.loading ? undefined : d.sites.length} loading={d.loading} icon={Building2} detail="Labs, satellites, farms and customers" />
        <MetricCard
          label="Transfers without a farm"
          value={d.loading ? undefined : d.unplacedTransfers}
          loading={d.loading}
          icon={Tractor}
          detail={d.loading ? undefined : `of ${d.transfers.length.toLocaleString("en-GB")} transfers in range`}
        />
      </div>

      <Panel title="Farms" description="Every registered farm, a new client's farm too, and every farm name written on records. Counts and rates are computed from individual transfer records, not from client reports.">
        <DataTable
          caption="Farms"
          rows={d.loading ? undefined : d.locations}
          columns={d.labVisible ? locationCols : withoutLab(locationCols)}
          rowKey={(r) => r.name}
          rowHref={(r) => paths.farmLocation(r.name)}
          loading={d.loading}
          error={d.error}
          onRetry={d.reload}
          exportName="ovulite-farm-locations"
          initialSort={{ key: "transfers", dir: "desc" }}
          emptyTitle="No farms"
          emptyDescription="No farm is registered, and no transfer, recipient or OPU session in range has a farm recorded."
        />
      </Panel>

      <Panel
        title="Registered sites"
        description="Sites are what new records link to."
        actions={
          canManage ? (
            <Link to="/farms/sites" className="rounded-xl border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-black/[0.03]">
              Manage sites
            </Link>
          ) : undefined
        }
      >
        <DataTable
          caption="Registered sites"
          rows={d.loading ? undefined : d.sites}
          columns={d.labVisible ? siteCols : withoutLab(siteCols)}
          rowKey={(r) => r.site.laboratory_id}
          rowHref={(r) => paths.site(r.site.laboratory_id)}
          loading={d.loading}
          error={d.error}
          onRetry={d.reload}
          exportName="ovulite-sites"
          emptyTitle="No sites registered"
          emptyDescription={canManage ? "Add sites under Farms & clients → Sites." : "An administrator can register sites."}
        />
      </Panel>
    </div>
  );
}
