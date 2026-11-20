import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { fmtDate } from "@/lib/format";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * SRS MAINT-8 (Phase 1 step 24): every configurable value of SRS Appendix F, its default, who changes it, where the
 * code keeps it and its value in the running system, and every change recorded since. Read only: a value is changed by
 * a release or a deployment setting, never here. Administrators only.
 */

interface ConfigValue {
  label: string;
  requirement: string;
  default: string;
  changed_by: string;
  where: string;
  value: unknown;
  note: string;
}
interface ConfigChange {
  recorded_at: string;
  release: string;
  first: boolean;
  changed: { label: string; before: unknown; after: unknown }[];
}

function shown(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.join(" / ");
  if (typeof value === "object") return Object.entries(value as Record<string, unknown>).map(([k, v]) => `${k} ${v}`).join(", ");
  return String(value);
}

export function ConfigurationPanel() {
  const q = useApiQuery<{ values: ConfigValue[]; changes: ConfigChange[] }>("admin/configuration",
    (signal) => api.get<{ values: ConfigValue[]; changes: ConfigChange[] }>("/admin/configuration", { signal }).then((r) => r.data));
  return (
    <Panel
      title="Configuration"
      description="Every configurable value of SRS Appendix F (MAINT-8): its default, who changes it, where the code keeps it and its value now. Values are changed by a release or a deployment setting, never on this page; each change is recorded the first time the application starts with it."
    >
      <DataTable
        caption="Configurable values"
        rows={q.data?.values}
        loading={q.loading && !q.data}
        error={q.error}
        onRetry={q.reload}
        rowKey={(v) => v.label}
        searchable
        pageSize={50}
        columns={[
          { key: "label", header: "Value", value: (v) => v.label, className: "whitespace-normal", cell: (v) => <span className="block min-w-[12rem] max-w-[18rem]">{v.label}</span> },
          { key: "now", header: "In use", value: (v) => shown(v.value) },
          { key: "default", header: "Default (SRS)", value: (v) => v.default, className: "whitespace-normal" },
          { key: "by", header: "Changed by", value: (v) => v.changed_by, className: "whitespace-normal" },
          { key: "req", header: "Requirement", value: (v) => v.requirement },
          { key: "note", header: "Note", value: (v) => v.note || null, className: "whitespace-normal",
            cell: (v) => (v.note ? <span className="block min-w-[14rem] max-w-[22rem] text-xs">{v.note}</span> : null) },
        ]}
      />
      <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-[#3F4758]">Changes recorded</p>
      {q.data && q.data.changes.length === 0 && <p className="mt-1 text-sm text-[#3F4758]">None recorded yet: the first record is kept when the application next starts.</p>}
      <ul className="mt-1 space-y-1 text-sm text-[#2E3645]" data-configuration-changes>
        {(q.data?.changes ?? []).map((c) => (
          <li key={`${c.recorded_at}-${c.release}`}>
            {fmtDate(c.recorded_at)}, release {c.release}:{" "}
            {c.first ? "first record of every value" : c.changed.map((x) => `${x.label} ${shown(x.before)} → ${shown(x.after)}`).join("; ")}
          </li>
        ))}
      </ul>
    </Panel>
  );
}
