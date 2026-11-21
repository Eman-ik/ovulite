import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { fmtDateTime } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";

interface Voided {
  kind: string;
  id: number;
  label: string | null;
  voided_at: string;
  voided_by: string | null;
  reason: string | null;
}

const KIND_LABEL: Record<string, string> = {
  transfer: "Transfer", embryo: "Embryo", opu_session: "OPU session", ivf_batch: "IVF batch",
  treatment_log: "Treatment log", pregnancy_check: "Pregnancy check",
};

/**
 * SRS FR2.47 (Phase 4b): records voided as entered in error, for administrators. They are left out of every list,
 * count, statistic and export (migration 026); here they stay visible with who voided them, when and why.
 */
export function VoidedRecordsPanel() {
  const voided = useApiQuery<{ items: Voided[]; total: number }>("admin:voided", (signal) =>
    api.get<{ items: Voided[]; total: number }>("/admin/voided", { signal }).then((r) => r.data));
  return (
    <Panel title="Voided records" description="Entered in error and voided with a reason. Left out of every list, count, statistic and export; kept here.">
      <div data-voided-records>
        <DataTable
          caption="Voided records"
          rows={voided.data?.items}
          rowKey={(v) => `${v.kind}-${v.id}`}
          loading={voided.loading && !voided.data}
          error={voided.error}
          onRetry={voided.reload}
          emptyTitle="Nothing has been voided"
          columns={[
            { key: "kind", header: "Record", value: (v) => `${KIND_LABEL[v.kind] ?? v.kind} ${v.label ?? `#${v.id}`}` },
            { key: "voided_at", header: "Voided", value: (v) => v.voided_at, cell: (v) => fmtDateTime(v.voided_at) },
            { key: "voided_by", header: "By", value: (v) => v.voided_by ?? "not recorded" },
            { key: "reason", header: "Reason", value: (v) => v.reason ?? "" },
          ]}
        />
      </div>
    </Panel>
  );
}
