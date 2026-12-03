import { useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import { Building2, ClipboardList, Dna, HeartPulse, MapPin, PawPrint } from "lucide-react";
import { DataTable } from "@/components/common/DataTable";
import { MetricCard } from "@/components/common/MetricCard";
import { OutcomeByMonthChart } from "@/components/common/OutcomeByMonthChart";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { SectionTabs } from "@/components/common/SectionTabs";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/common/states";
import { StatusBadge } from "@/components/common/StatusBadge";
import { parseFarmId, paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { useAllDonors, useAllIvfBatches, useAllSires } from "@/lib/resources";
import { ivfColumns, opuColumns } from "@/features/lab/labColumns";
import { recipientColumns } from "@/features/recipients/recipientColumns";
import { linkMaps, transferColumns } from "@/features/transfers/transferColumns";
import { useFarmData, type FarmRecords } from "./farmData";

export default function FarmDetailPage() {
  const { farmId } = useParams();
  const ref = parseFarmId(farmId);
  const d = useFarmData();
  const donors = useAllDonors();
  const sires = useAllSires();
  const ivf = useAllIvfBatches(d.labVisible);
  const maps = useMemo(() => linkMaps(donors.data, sires.data), [donors.data, sires.data]);

  const site = ref?.kind === "site" ? d.sites.find((s) => s.site.laboratory_id === ref.id) : undefined;
  const location = ref?.kind === "location" ? d.locations.find((l) => l.name === ref.name) : undefined;
  const records: FarmRecords | undefined = site ?? location;

  const batches = useMemo(() => {
    if (!records) return [];
    const opuIds = new Set(records.opu.map((o) => o.opu_id));
    return (ivf.data ?? []).filter((b) => opuIds.has(b.opu_id));
  }, [records, ivf.data]);

  if (!ref) return <ErrorState title="This is not a farm address" message="Farm links look like /farms/site-12 or /farms/loc-<name>." />;
  if (d.error) return <ErrorState message={d.error} onRetry={d.reload} />;
  if (d.loading) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading farm" /></div>;
  if (!records) {
    return (
      <div className="dash-card">
        <EmptyState
          title={ref.kind === "site" ? "No site with this id" : `No records mention "${ref.name}"`}
          description={ref.kind === "location" ? "Check the topbar date range: it may exclude every record for this farm." : undefined}
          action={<Link to="/farms" className="text-sm font-medium underline underline-offset-4">All farms</Link>}
        />
      </div>
    );
  }

  const title = site ? site.site.name : location!.name;
  const transferCols = transferColumns(maps, { hide: ["farm"] });

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow={site ? `Registered site · ${site.site.site_type ?? "type not set"}` : "Farm name recorded on records"}
        title={title}
        description={
          site
            ? "Records linked to this site by their site field."
            : "Records whose farm field reads exactly this name. A registered site with a similar name is not included."
        }
        actions={site && !site.site.active ? <StatusBadge tone="neutral">Inactive site</StatusBadge> : undefined}
        scope={{ farm: "This page is already one farm.", dates: true }}
      />

      <SectionTabs
        label="Farm sections"
        tabs={[
          {
            key: "overview",
            label: "Overview",
            content: () => (
              <div className="space-y-5">
                <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                  <MetricCard label="Recipients" value={records.recipients.length} icon={PawPrint} detail="Recorded at this farm" />
                  <MetricCard label="Transfers" value={records.transfers.length} icon={HeartPulse} detail={`${fmtDate(records.firstDate)} – ${fmtDate(records.lastDate)}`} />
                  {d.labVisible && (
                    <>
                      <MetricCard label="OPU sessions" value={records.opu.length} icon={Dna} />
                      <MetricCard label="IVF batches" value={ivf.loading ? undefined : batches.length} loading={ivf.loading} icon={Building2} detail="From this farm's OPU sessions" />
                    </>
                  )}
                </div>
                <Panel title="Pregnancy outcomes" description="From each transfer's first pregnancy check.">
                  <PregnancySummary results={records.transfers.map((t) => t.pc1_result)} />
                </Panel>
                <Panel title="Transfers per month" description="Stacked by first-check result. Counts, not rates.">
                  <OutcomeByMonthChart transfers={records.transfers} />
                </Panel>
                {site && (
                  <Panel title="Site details">
                    <DetailList
                      items={[
                        { label: "Code", value: site.site.code },
                        { label: "Type", value: site.site.site_type },
                        { label: "Address", value: [site.site.address, site.site.city, site.site.country].filter(Boolean).join(", ") },
                        { label: "Contact", value: site.site.contact_name },
                        { label: "Phone", value: site.site.contact_phone },
                        { label: "Email", value: site.site.contact_email },
                        { label: "Notes", value: site.site.notes },
                      ]}
                    />
                  </Panel>
                )}
              </div>
            ),
          },
          {
            key: "animals",
            label: "Animals",
            count: records.recipients.length,
            content: () => (
              <Panel title="Recipients at this farm" description="Donors and sires carry no farm in the registry; see OPU & Lab for donors collected here.">
                <DataTable
                  caption={`Recipients at ${title}`}
                  rows={records.recipients}
                  columns={recipientColumns(["farm"])}
                  rowKey={(r) => r.recipient_id}
                  rowHref={(r) => `/recipients/${r.recipient_id}`}
                  exportName={`ovulite-recipients-${title}`}
                  emptyTitle="No recipients recorded at this farm"
                />
              </Panel>
            ),
          },
          {
            key: "lab",
            label: "OPU & Lab",
            count: records.opu.length,
            content: () => (
              <div className="space-y-5">
                <Panel title="OPU sessions">
                  <DataTable caption="OPU sessions" rows={records.opu} columns={opuColumns(["farm"])} rowKey={(o) => o.opu_id} rowHref={(o) => `/opu/${o.opu_id}`} exportName={`ovulite-opu-${title}`} emptyTitle="No OPU sessions at this farm" initialSort={{ key: "date", dir: "desc" }} />
                </Panel>
                <Panel title="IVF batches" description="Batches made from this farm's OPU sessions.">
                  <DataTable caption="IVF batches" rows={ivf.loading ? undefined : batches} loading={ivf.loading} error={ivf.error} columns={ivfColumns()} rowKey={(b) => b.ivf_batch_id} rowHref={(b) => `/lab/batches/${b.ivf_batch_id}`} emptyTitle="No IVF batches from this farm's sessions" />
                </Panel>
              </div>
            ),
          },
          {
            key: "transfers",
            label: "Transfers",
            count: records.transfers.length,
            content: () => (
              <Panel title="Embryo transfers" description="One row per transfer. A recipient with several attempts has several rows.">
                <DataTable
                  caption={`Transfers at ${title}`}
                  rows={records.transfers}
                  columns={transferCols}
                  rowKey={(t) => t.transfer_id}
                  rowHref={(t) => `/transfers/${t.transfer_id}`}
                  exportName={`ovulite-transfers-${title}`}
                  initialSort={{ key: "et_date", dir: "desc" }}
                  emptyTitle="No transfers at this farm"
                />
              </Panel>
            ),
          },
          {
            key: "pregnancy",
            label: "Pregnancy",
            content: () => (
              <div className="space-y-5">
                <Panel>
                  <PregnancySummary results={records.transfers.map((t) => t.pc1_result)} />
                </Panel>
                <Panel title="Results by transfer" description="PC2 is shown where it was recorded on the transfer.">
                  <DataTable
                    caption="Pregnancy results by transfer"
                    rows={records.transfers}
                    columns={transferCols.map((c) => (c.key === "pc2" || c.key === "pc1_date" ? { ...c, hidden: false } : c)).filter((c) => !["sire", "embryo", "embryo_grade", "technician", "fresh_or_frozen"].includes(c.key))}
                    rowKey={(t) => t.transfer_id}
                    rowHref={(t) => `/pregnancy/${t.transfer_id}`}
                    initialSort={{ key: "et_date", dir: "desc" }}
                  />
                </Panel>
              </div>
            ),
          },
          {
            key: "orders",
            label: "Orders",
            content: () => (
              // SRS AIG-4 (Phase 4e): orders belong to clients (DEC-108); this said no orders existed after they did.
              <div className="dash-card space-y-2 p-4 text-sm" data-farm-orders>
                {(() => {
                  const clients = new Map<number, string>();
                  for (const t of records.transfers) {
                    if (t.client_id != null) clients.set(t.client_id, t.client_name ?? `Client #${t.client_id}`);
                  }
                  if (site?.site.client_id != null && !clients.has(site.site.client_id)) {
                    clients.set(site.site.client_id, `Client #${site.site.client_id} (the farm's owner)`);
                  }
                  return clients.size === 0 ? (
                    <EmptyState
                      icon={ClipboardList}
                      title="No client named here"
                      description="Orders belong to clients, and no transfer at this farm names its client, so no order can be linked to it. Transfers are not orders, and are not counted as one."
                      action={<Link to="/orders" className="text-sm font-medium underline underline-offset-4">Client orders</Link>}
                    />
                  ) : (
                    <>
                      <p>Orders belong to clients. The clients of this farm's records, whose pages list their orders:</p>
                      <ul className="list-disc pl-5">
                        {[...clients].map(([id, name]) => <li key={id}><Link to={paths.client(id)} className="underline underline-offset-4">{name}</Link></li>)}
                      </ul>
                    </>
                  );
                })()}
              </div>
            ),
          },
        ].filter((tab) => d.labVisible || tab.key !== "lab")}
      />
      <p className="flex items-center gap-1.5 text-xs text-[#3F4758]">
        <MapPin className="h-3.5 w-3.5" aria-hidden /> Transfer and OPU counts follow the topbar date range; recipients do not.
      </p>
    </div>
  );
}
