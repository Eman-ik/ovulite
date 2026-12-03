import { Link } from "react-router-dom";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { AvailabilityBadge } from "@/components/common/StatusBadge";
import { canSee, NAV_SECTIONS } from "@/app/navigation";
import { useAuth } from "@/contexts/auth";
import { getPermissions, getRoleDisplayName } from "@/lib/roleRoutes";
import { useApiQuery } from "@/lib/useApiQuery";
import { ControlledListsPanel } from "./ControlledListsPanel";
import { TechniciansPanel } from "./TechniciansPanel";
import { OneHistoryPanel } from "./OneHistoryPanel";
import { PublicVisitsPanel } from "./PublicVisitsPanel";
import { ViewAsPanel } from "./ViewAsPanel";

interface Organization { name: string; organization_type: string | null; country: string | null; time_zone?: string | null; primary_species?: string | null }



export default function SettingsPage() {
  const { user } = useAuth();
  const permissions = getPermissions(user?.role);
  const org = useApiQuery<Organization>("organizations/me", (signal) => api.get<Organization>("/organizations/me", { signal }).then((r) => r.data));

  const features = NAV_SECTIONS.flatMap((s) => s.items.map((i) => ({ ...i, section: s.label, visible: canSee(permissions, i) })));

  return (
    <div className="space-y-5">
      <PageHeader title="Settings" description="Your account, your organisation, and which parts of OVULITE are live." />

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Your account" description="Your name and email are changed by an administrator. Your password is yours to change.">
          <DetailList
            items={[
              { label: "Name", value: user?.full_name },
              { label: "Username", value: user?.username },
              { label: "Role", value: getRoleDisplayName(user?.role) },
              { label: "Email", value: user?.email },
            ]}
          />
          <Link to="/change-password" className="mt-4 mr-4 inline-block text-sm font-medium underline underline-offset-4">Change your password</Link>
          {permissions.canManageUsers && (
            <Link to="/settings/users" className="mt-4 inline-block text-sm font-medium underline underline-offset-4">Manage users and sites</Link>
          )}
        </Panel>
        <Panel title="Organisation">
          <DetailList
            items={[
              { label: "Name", value: org.data?.name ?? (org.error ? "Not available" : undefined) },
              { label: "Type", value: org.data?.organization_type },
              { label: "Country", value: org.data?.country },
              { label: "Time zone", value: org.data?.time_zone },
              { label: "Species", value: org.data?.primary_species },
            ]}
          />
        </Panel>
      </div>

      {/* SRS FR8.16 (Phase 7f): a renamed operator's, or merged media lots', history is one. */}
      {permissions.canManageUsers && <OneHistoryPanel />}
      {/* SRS FR7.34 (Phase 7e): the administrator's counts. */}
      {permissions.canManageUsers && <PublicVisitsPanel />}
      {permissions.canManageUsers && <ViewAsPanel />}
      {/* SRS FR2.12 (Phase 4a): the roles that write laboratory records keep the lists their forms choose from. */}
      {permissions.canEnterLabData && <ControlledListsPanel />}
      {permissions.canEnterETData && <TechniciansPanel />}

      <Panel title="What is live" description="Every module, whether it reads the live API, and whether your role can open it.">
        <DataTable
          caption="Feature availability"
          rows={features}
          rowKey={(f) => f.path}
          rowHref={(f) => (f.visible ? f.path : null)}
          searchable={false}
          pageSize={50}
          columns={[
            { key: "section", header: "Section", value: (f) => f.section },
            { key: "label", header: "Module", value: (f) => f.label },
            { key: "availability", header: "Status", value: (f) => f.availability, cell: (f) => <AvailabilityBadge availability={f.availability} /> },
            { key: "summary", header: "What it does", value: (f) => f.summary, cell: (f) => <div className="min-w-[16rem] max-w-[26rem] whitespace-normal">{f.summary}</div> },
            { key: "access", header: "Your access", value: (f) => (f.visible ? "Yes" : "No") },
          ]}
        />
      </Panel>
    </div>
  );
}
