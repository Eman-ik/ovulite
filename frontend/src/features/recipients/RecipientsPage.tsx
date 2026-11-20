import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { DataTable, type Column } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { PregnancyBadge } from "@/components/common/StatusBadge";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { readPregnancy } from "@/lib/pregnancy";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllRecipients, useAllTransfers, useEnrollments } from "@/lib/resources";
import type { ETTransferDetail, Recipient } from "@/lib/types";
import { AnimalStatusBadge } from "@/features/animals/AnimalStatusPanel";
import { recipientColumns } from "./recipientColumns";

interface Row {
  r: Recipient;
  transfers: number;
  last: ETTransferDetail | null;
  activeProtocol: string | null;
}

export default function RecipientsPage() {
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;
  const { farm } = useWorkspace();
  const recipients = useAllRecipients();
  const transfers = useAllTransfers();
  const active = useEnrollments("Active");

  const rows = useMemo<Row[]>(() => {
    const byRecipient = new Map<number, ETTransferDetail[]>();
    for (const t of transfers.data ?? []) {
      if (t.recipient_id == null) continue;
      const list = byRecipient.get(t.recipient_id) ?? [];
      list.push(t);
      byRecipient.set(t.recipient_id, list);
    }
    const protocol = new Map((active.data ?? []).map((e) => [e.recipient_id, e.protocol_name]));
    return (recipients.data ?? [])
      .filter((r) => !farm || r.farm_location === farm)
      .map((r) => {
        const list = byRecipient.get(r.recipient_id) ?? [];
        const last = list.length ? list.reduce((a, b) => (b.et_date > a.et_date || (b.et_date === a.et_date && b.transfer_id > a.transfer_id) ? b : a)) : null;
        return { r, transfers: list.length, last, activeProtocol: protocol.get(r.recipient_id) ?? null };
      });
  }, [recipients.data, transfers.data, active.data, farm]);

  const base = recipientColumns();
  const columns: Column<Row>[] = [
    ...base.map((c) => ({ ...c, value: c.value ? (x: Row) => c.value!(x.r) : undefined, cell: c.cell ? (x: Row) => c.cell!(x.r) : undefined })),
    { key: "status", header: "Status", headerTitle: "Active, sold or moved, died or culled (SRS FR2.27)", value: (x) => x.r.status ?? "Active", cell: (x) => <AnimalStatusBadge status={x.r.status} /> },
    { key: "protocol", header: "Active protocol", value: (x) => x.activeProtocol },
    { key: "transfers", header: "Transfers", align: "right", value: (x) => x.transfers },
    { key: "last", header: "Last transfer", value: (x) => x.last?.et_date ?? null, cell: (x) => (x.last ? fmtDate(x.last.et_date) : null) },
    {
      key: "lastResult",
      header: "Last result (PC1)",
      value: (x) => (x.last ? readPregnancy(x.last.pc1_result).label : null),
      cell: (x) => (x.last ? <PregnancyBadge value={x.last.pc1_result} /> : null),
    },
  ];
  const loading = (recipients.loading && !recipients.data) || (transfers.loading && !transfers.data);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical"
        title="Recipients"
        description="The recipient roster. Each transfer attempt counts separately; a recipient with three transfers has had three attempts, not one."
        scope={{ farm: true, dates: "The roster is not limited by date." }}
        actions={
          canWrite ? (
            <Link to="/animals/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">
              <Plus className="h-4 w-4" aria-hidden /> Register recipient
            </Link>
          ) : undefined
        }
      />
      <Panel>
        <DataTable
          caption="Recipients"
          rows={loading ? undefined : rows}
          columns={columns}
          rowKey={(x) => x.r.recipient_id}
          rowHref={(x) => paths.recipient(x.r.recipient_id)}
          loading={loading}
          error={recipients.error ?? transfers.error}
          onRetry={() => {
            recipients.reload();
            transfers.reload();
          }}
          exportName="ovulite-recipients"
          searchPlaceholder="Search tag, farm, breed or status"
          initialSort={{ key: "last", dir: "desc" }}
          emptyTitle="No recipients recorded"
        />
      </Panel>
    </div>
  );
}
