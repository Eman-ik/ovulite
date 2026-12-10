import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { HeartPulse, MapPin, Users } from "lucide-react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink } from "@/components/common/EntityLink";
import { MetricCard } from "@/components/common/MetricCard";
import { OutcomeByMonthChart } from "@/components/common/OutcomeByMonthChart";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { PregnancySummary, RateValue } from "@/components/common/PregnancySummary";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/common/states";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, inDateRange } from "@/lib/format";
import { tallyPregnancy, type PregnancyTally } from "@/lib/pregnancy";
import { useAllClients, useAllDonors, useAllSires, useAllTransfers } from "@/lib/resources";
import type { ETTransferDetail } from "@/lib/types";
import { linkMaps, transferColumns } from "@/features/transfers/transferColumns";
import { ClientOrdersPanel, ClientReportButtons } from "@/features/orders/OrdersPages";
import { ClientHistoryPanel } from "./ClientHistoryPanel";
import { ResearchConsentPanel } from "./ResearchConsentPanel";
import { ClientForm } from "./ClientForm";
import { DetailList } from "@/components/common/Panel";
import { useAuth } from "@/contexts/auth";
import { normalizeRole } from "@/lib/roleRoutes";

/**
 * A client is a client record (migration 023) that a transfer links to. It is
 * not the register's customer column (customer_id), which is shown as recorded.
 * These pages count individual transfers and their recorded results; what a
 * client ordered is on its orders (/orders, DEC-107 step 7), whose panel the
 * client's page shows. Clients that may be
 * another client are separate records until the review answers merge them.
 */

interface ClientRow {
  id: string;
  name: string;
  note: string | null;
  customers: string[];
  transfers: ETTransferDetail[];
  farms: string[];
  tally: PregnancyTally;
  first: string | null;
  last: string | null;
}

function useClientTransfers() {
  const { farm, dateFrom, dateTo } = useWorkspace();
  const q = useAllTransfers();
  const rows = useMemo(
    () => (q.data ?? []).filter((t) => inDateRange(t.et_date, dateFrom, dateTo) && (!farm || t.farm_location === farm)),
    [q.data, farm, dateFrom, dateTo]
  );
  return { ...q, rows };
}

function summarise(id: string, name: string, note: string | null, transfers: ETTransferDetail[]): ClientRow {
  const dates = transfers.map((t) => t.et_date).filter(Boolean).sort();
  return {
    id,
    name,
    note,
    customers: [...new Set(transfers.map((t) => t.customer_id).filter((c): c is string => Boolean(c)))].sort(),
    transfers,
    farms: [...new Set(transfers.map((t) => t.farm_location).filter((f): f is string => Boolean(f)))].sort(),
    tally: tallyPregnancy(transfers.map((t) => t.pc1_result)),
    first: dates[0] ?? null,
    last: dates[dates.length - 1] ?? null,
  };
}

const columns: Column<ClientRow>[] = [
  { key: "client", header: "Client", value: (r) => r.name, cell: (r) => <EntityLink to={paths.client(r.id)}>{r.name}</EntityLink> },
  { key: "transfers", header: "Transfers", align: "right", value: (r) => r.transfers.length },
  { key: "farms", header: "Farms", value: (r) => r.farms.join(", ") },
  {
    key: "rate",
    header: "Pregnancy rate (PC1)",
    headerTitle: "Pregnant ÷ (pregnant + not pregnant) at the first check, from individual transfers",
    align: "right",
    value: (r) => (r.tally.resolved >= 5 ? r.tally.pregnant / r.tally.resolved : null),
    cell: (r) => <RateValue k={r.tally.pregnant} n={r.tally.resolved} />,
  },
  { key: "pending", header: "No result yet", align: "right", value: (r) => r.tally.noResult },
  { key: "first", header: "First transfer", value: (r) => r.first, cell: (r) => fmtDate(r.first), hidden: true },
  { key: "last", header: "Last transfer", value: (r) => r.last, cell: (r) => fmtDate(r.last) },
  { key: "customer", header: "Customer (as recorded)", value: (r) => r.customers.join(", "), hidden: true },
  { key: "note", header: "Note", value: (r) => r.note },
];

export function ClientsPage() {
  const q = useClientTransfers();
  const records = useAllClients();
  const { user } = useAuth();
  const admin = normalizeRole(user?.role) === "admin";  // clients are added and changed by administrators (FR2.51)
  const [adding, setAdding] = useState(false);
  // SRS FR2.51 (Phase 4c): every client on record, those with no transfer in range too, with the farms that are
  // its in the farms register (FR2.33) and those its transfers name.
  const clients = useMemo(() => {
    const groups = new Map<number, ETTransferDetail[]>();
    for (const t of q.rows) {
      if (t.client_id == null) continue;
      const list = groups.get(t.client_id) ?? [];
      list.push(t);
      groups.set(t.client_id, list);
    }
    return (records.data ?? []).map((c) => {
      const row = summarise(String(c.client_id), c.name, c.notes, groups.get(c.client_id) ?? []);
      return { ...row, farms: [...new Set([...(c.farms ?? []), ...row.farms])].sort() };
    });
  }, [q.rows, records.data]);
  const withoutClient = q.rows.filter((t) => t.client_id == null).length;
  const loading = (q.loading && !q.data) || (records.loading && !records.data);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Farm operations"
        title="Clients"
        actions={admin ? (
          <button type="button" onClick={() => setAdding((a) => !a)} data-new-client
            className="inline-flex h-10 items-center rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">
            {adding ? "Close" : "+ Create client"}
          </button>
        ) : undefined}
        description="The client each transfer was done for. Counts are individual transfers with their recorded results; they are not orders and not client-reported pregnancy totals. Clients that may be another client stay separate until the review answers are applied."
        scope={{ farm: true, dates: true }}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="Clients on record" value={loading ? undefined : clients.length} loading={loading} icon={Users} />
        <MetricCard label="Transfers with a client" value={loading ? undefined : q.rows.length - withoutClient} loading={loading} icon={HeartPulse} detail={loading ? undefined : `of ${q.rows.length.toLocaleString("en-GB")} in range`} />
        <MetricCard label="Transfers without a client" value={loading ? undefined : withoutClient} loading={loading} icon={MapPin} />
      </div>
      {admin && adding && (
        <Panel title="Create client" description="A client that may be another stays a separate record until the review answers say otherwise.">
          <ClientForm onSaved={() => { setAdding(false); records.reload(); }} onCancel={() => setAdding(false)} />
        </Panel>
      )}
      <Panel title="Clients">
        <DataTable
          caption="Clients"
          rows={loading ? undefined : clients}
          columns={columns}
          rowKey={(r) => r.id}
          rowHref={(r) => paths.client(r.id)}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          exportName="ovulite-clients"
          initialSort={{ key: "transfers", dir: "desc" }}
          emptyTitle="No client on record"
        />
      </Panel>
    </div>
  );
}

export function ClientDetailPage() {
  const { clientId } = useParams();
  const { user } = useAuth();
  const admin = normalizeRole(user?.role) === "admin";  // the client report is for administrators (FR10.14)
  const id = clientId ? decodeURIComponent(clientId) : "";
  const q = useClientTransfers();
  const records = useAllClients();
  const donors = useAllDonors();
  const sires = useAllSires();
  const maps = useMemo(() => linkMaps(donors.data, sires.data), [donors.data, sires.data]);
  const record = records.data?.find((c) => String(c.client_id) === id);
  const [editing, setEditing] = useState(false);
  const client = useMemo(
    () => summarise(id, record?.name ?? `Client #${id}`, record?.notes ?? null, q.rows.filter((t) => String(t.client_id) === id)),
    [q.rows, id, record]
  );

  if (q.error) return <ErrorState message={q.error} onRetry={q.reload} />;
  if (q.loading && !q.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading client" /></div>;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Client"
        title={client.name}
        description={[client.note, client.customers.length ? `Customer as recorded: ${client.customers.join(", ")}.` : null].filter(Boolean).join(" ") || undefined}
        scope={{ farm: true, dates: true }}
        actions={admin && record ? (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setEditing((e) => !e)} data-edit-client
              className="inline-flex h-10 items-center rounded-xl border border-[var(--border)] bg-white px-4 text-sm font-medium">
              {editing ? "Close" : "Edit client"}
            </button>
            <ClientReportButtons path={`/reports/client/${record.client_id}`} />
          </div>
        ) : undefined}
      />
      {admin && record && editing && (
        <Panel title="Edit client">
          <ClientForm client={record} onSaved={() => { setEditing(false); records.reload(); }} onCancel={() => setEditing(false)} />
        </Panel>
      )}
      {record && (
        <Panel title="Client record" description="Contact details are shown to administrators only (DATA_PROTECTION).">
          <DetailList items={[
            { label: "Code", value: record.code },
            { label: "Also recorded as", value: record.also_recorded_as },
            { label: "Farms in the register", value: record.farms?.length ? record.farms.join(", ") : "None linked" },
            ...(admin ? [
              { label: "Contact", value: record.contact_name },
              { label: "Phone", value: record.contact_phone },
              { label: "Email", value: record.contact_email },
            ] : []),
          ]} />
        </Panel>
      )}
      {/* The client's orders are not limited by the topbar's farm or dates: an order is the client's as a whole. */}
      {record && <ClientOrdersPanel clientId={record.client_id} />}
      {admin && record && <ClientHistoryPanel clientId={record.client_id} />}
      {admin && record && <ResearchConsentPanel client={record} onSaved={records.reload} />}
      {client.transfers.length === 0 ? (
        <div className="dash-card">
          <EmptyState
            title="No transfers for this client in range"
            description="The topbar farm or date range may exclude them."
            action={<Link to="/clients" className="text-sm font-medium underline underline-offset-4">All clients</Link>}
          />
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <MetricCard label="Transfers" value={client.transfers.length} icon={HeartPulse} detail={`${fmtDate(client.first)} – ${fmtDate(client.last)}`} />
            <MetricCard label="Farms" value={client.farms.length} icon={MapPin} detail={client.farms.join(", ") || undefined} />
            <MetricCard label="No result yet" value={client.tally.noResult} icon={Users} detail="Transfers with no first-check result" />
          </div>
          <Panel title="Pregnancy outcomes">
            <PregnancySummary results={client.transfers.map((t) => t.pc1_result)} />
          </Panel>
          <Panel title="Transfers per month">
            <OutcomeByMonthChart transfers={client.transfers} />
          </Panel>
          <Panel title="Transfers">
            <DataTable
              caption={`Transfers for ${client.name}`}
              rows={client.transfers}
              columns={transferColumns(maps)}
              rowKey={(t) => t.transfer_id}
              rowHref={(t) => paths.transfer(t.transfer_id)}
              exportName={`ovulite-client-${id}`}
              initialSort={{ key: "et_date", dir: "desc" }}
            />
          </Panel>
        </>
      )}
    </div>
  );
}
