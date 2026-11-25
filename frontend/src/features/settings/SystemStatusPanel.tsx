import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";

interface Part { name: string; what: string; state: string; detail: string }
const TONE: Record<string, Tone> = { working: "info", off: "neutral", "not installed": "warning", "not reachable": "danger", "not known": "warning" };

/** SRS REL-12: what is working just now, so an administrator knows which functions are available. */
export function SystemStatusPanel() {
  const q = useApiQuery<{ parts: Part[]; working: number; of: number }>("admin/system-status",
    (signal) => api.get<{ parts: Part[]; working: number; of: number }>("/admin/system-status", { signal }).then((r) => r.data));
  return (
    <Panel title="What is working now" description={q.data ? `${q.data.working} of ${q.data.of} parts are working.` : "The database, the models and what they need."}>
      <div data-system-status={q.data?.working ?? ""}>
        <DataTable caption="Parts of the system" rows={q.data?.parts} loading={q.loading && !q.data} error={q.error} onRetry={q.reload} rowKey={(p) => p.name} searchable={false}
          columns={[
            { key: "name", header: "Part", value: (p) => p.name },
            { key: "state", header: "State", value: (p) => p.state, cell: (p) => <StatusBadge tone={TONE[p.state] ?? "neutral"}>{p.state}</StatusBadge> },
            { key: "what", header: "Needed for", value: (p) => p.what },
            { key: "detail", header: "Detail", value: (p) => p.detail, className: "whitespace-normal" },
          ]} />
      </div>
    </Panel>
  );
}
