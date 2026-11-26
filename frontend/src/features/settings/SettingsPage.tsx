import { Link } from "react-router-dom";
import api from "@/lib/api";
import { DataTable } from "@/components/common/DataTable";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { AvailabilityBadge, PregnancyBadge, StatusBadge } from "@/components/common/StatusBadge";
import { canSee, NAV_SECTIONS } from "@/app/navigation";
import { useAuth } from "@/contexts/auth";
import { useTheme } from "@/contexts/theme";
import { readPregnancy } from "@/lib/pregnancy";
import { getPermissions, getRoleDisplayName } from "@/lib/roleRoutes";
import { useApiQuery } from "@/lib/useApiQuery";
import { ConfigurationPanel } from "./ConfigurationPanel";
import { ControlledListsPanel } from "./ControlledListsPanel";
import { TechniciansPanel } from "./TechniciansPanel";
import { VoidedRecordsPanel } from "./VoidedRecordsPanel";
import { OneHistoryPanel } from "./OneHistoryPanel";
import { PublicVisitsPanel } from "./PublicVisitsPanel";
import { ViewAsPanel } from "./ViewAsPanel";
import { SystemStatusPanel } from "./SystemStatusPanel";

interface Organization { name: string; organization_type: string | null; country: string | null; time_zone?: string | null; primary_species?: string | null }
interface PredictionModelInfo { model_name: string | null; model_version: string | null; n_features: number | null; feature_schema_version: string | null; artifact_integrity_verified: boolean | null }
interface GradingModelInfo { model_type: string | null; trained: boolean | null; timestamp: string | null }

// Recorded values run through readPregnancy() itself, so this table cannot drift from what the screens do.
// usability-ok: the raw words the importer reads, shown beside what each is read as (USE-1 concerns the app's own words).
const SAMPLE_RESULTS = ["Pregnant", "Open", "Not Pregnant", "Non Pregnant", "Negative", "Recheck", "Lost", "Abortion", "", "84"];

const UNITS: Array<[string, string]> = [
  ["CL size", "millimetres (mm), 0–50 accepted by the API"],
  ["Body condition score", "1–5 scale"],
  ["Progesterone", "ng/mL"],
  ["Follicles, oocytes, embryos", "counts per session or batch"],
  ["Embryo stage", "IETS stage code 1–9"],
  ["Embryo grade", "Quality grade 1–3: good, fair, poor"],
  ["Rates", "percent of the stated denominator; \"—\" with \"no data\" when nothing is counted, \"too few results\" below 5"],
  ["Dates", "shown as 12 Dec 2025; stored as ISO dates"],
];

export default function SettingsPage() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const permissions = getPermissions(user?.role);
  const org = useApiQuery<Organization>("organizations/me", (signal) => api.get<Organization>("/organizations/me", { signal }).then((r) => r.data));
  const pred = useApiQuery<PredictionModelInfo>("predict/model-info", (signal) => api.get<PredictionModelInfo>("/predict/model-info", { signal }).then((r) => r.data));
  const grade = useApiQuery<GradingModelInfo>("grade/model-info", (signal) => api.get<GradingModelInfo>("/grade/model-info", { signal }).then((r) => r.data));

  const features = NAV_SECTIONS.flatMap((s) => s.items.map((i) => ({ ...i, section: s.label, visible: canSee(permissions, i) })));

  return (
    <div className="space-y-5">
      <PageHeader title="Settings" description="Your account, your organisation, how records are interpreted, and which parts of OVULITE are live." />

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

      <Panel title="Pregnancy result mapping" description='How a recorded check result is shown and counted. In this programme "Open" is the recorded word for not pregnant; a blank result is "No result yet" and is never called Open.'>
        <DataTable
          caption="Pregnancy result mapping"
          rows={SAMPLE_RESULTS.map((v) => ({ v, r: readPregnancy(v) }))}
          rowKey={(x) => x.v || "(blank)"}
          searchable={false}
          columns={[
            { key: "recorded", header: "Recorded as", value: (x) => x.v || "(blank)", cell: (x) => <code className="text-xs">{x.v ? `"${x.v}"` : "(blank)"}</code> },
            { key: "shown", header: "Shown as", value: (x) => x.r.label, cell: (x) => <PregnancyBadge value={x.v} showRecorded={false} /> },
            { key: "counted", header: "In the pregnancy rate", value: (x) => (x.r.status === "pregnant" ? "Numerator and denominator" : x.r.resolved ? "Denominator only" : "Left out") },
          ]}
        />
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Models">
          <DetailList
            columns={1}
            items={[
              { label: "Pregnancy prediction", value: pred.data ? `${pred.data.model_name ?? "Unknown"} · ${pred.data.model_version ?? "no version"} · ${pred.data.n_features ?? "?"} features` : pred.error ? "Not available" : undefined },
              { label: "Artifact integrity", value: pred.data?.artifact_integrity_verified == null ? null : pred.data.artifact_integrity_verified ? "Verified" : "Not verified" },
              {
                label: "Embryo image grading",
                // The version names the model file's content (option A, DEC-107 step 14); it is not a date to format.
                value: grade.data ? (grade.data.trained ? `${grade.data.model_type} · ${grade.data.timestamp ?? ""}` : <StatusBadge tone="warning">{grade.data.model_type ?? "No grading model is available"}</StatusBadge>) : grade.error ? "Not available" : undefined,
              },
            ]}
          />
          <p className="mt-3 text-xs text-[#3F4758]">Model outputs are decision support. A qualified professional makes the clinical decision.</p>
        </Panel>
        <Panel title="Units and data dictionary">
          <DetailList columns={1} items={UNITS.map(([label, value]) => ({ label, value }))} />
        </Panel>
      </div>

      <Panel title="Preferences" description="Kept in this browser only. Notification preferences have no backend yet.">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>Background: {theme === "light" ? "lighter" : "deeper"}</span>
          <button type="button" onClick={toggleTheme} className="h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">
            Switch to {theme === "light" ? "deeper" : "lighter"}
          </button>
        </div>
      </Panel>

      {permissions.canManageUsers && <ConfigurationPanel />}
      {/* SRS FR8.16 (Phase 7f): a renamed operator's, or merged media lots', history is one. */}
      {permissions.canManageUsers && <OneHistoryPanel />}
      {/* SRS FR7.34 (Phase 7e): the administrator's counts. */}
      {permissions.canManageUsers && <PublicVisitsPanel />}
      {/* SRS FR2.47 (Phase 4b): voided records stay visible to administrators. */}
      {permissions.canManageUsers && <SystemStatusPanel />}
      {permissions.canManageUsers && <ViewAsPanel />}
      {permissions.canManageUsers && <VoidedRecordsPanel />}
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
