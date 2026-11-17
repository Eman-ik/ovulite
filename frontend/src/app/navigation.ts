import {
  Activity,
  BarChart3,
  Beaker,
  BookOpen,
  Brain,
  CalendarHeart,
  ClipboardList,
  ClipboardCheck,
  Dna,
  FileText,
  FlaskConical,
  HeartPulse,
  History,
  LayoutDashboard,
  Lightbulb,
  Microscope,
  PawPrint,
  Settings,
  ShieldCheck,
  Syringe,
  Tractor,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { Permission, PermissionSet } from "@/lib/roleRoutes";

/**
 * The sidebar, the module tabs above a page, global search and the feature
 * matrix all read this table, so a screen's label, permission and
 * availability are stated once.
 *
 * Permissions mirror what the API allows each role (PLAN step 2.1). Viewers are
 * outside prospects and see no programme screen (canViewStaffData); the
 * laboratory is for admins, embryologists and researchers, not vets (canViewLab,
 * DEC-82); pages built around writing are limited to the roles the API lets
 * write. Hiding a link is a convenience; the API is what enforces access
 * (backend/tests/regression/test_role_access.py).
 */

/**
 * connected — reads (and where stated writes) the live API.
 * partial   — live, but part of what the spec describes has no backend yet.
 * planned   — no backend; hidden from the sidebar and search (USE-13). Its URL says so and does nothing else.
 */
export type Availability = "connected" | "partial" | "planned";

export interface NavTab {
  path: string;
  label: string;
  permission?: Permission;
  permissionAny?: Permission[];
  /** Match the path exactly rather than as a prefix. */
  end?: boolean;
}

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  availability: Availability;
  /** One line for search results and the feature matrix. */
  summary: string;
  permission?: Permission;
  permissionAny?: Permission[];
  /** Sub-pages shown as tabs above the page. The first tab is the item's own page. */
  tabs?: NavTab[];
  keywords?: string[];
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    label: "Overview",
    items: [
      {
        path: "/dashboard",
        label: "Dashboard",
        icon: LayoutDashboard,
        availability: "connected",
        summary: "Programme KPIs, trends, funnel and charts under the current filters.",
        permission: "canViewStaffData",
        keywords: ["home", "kpi", "overview"],
      },
      {
        path: "/activity",
        label: "Activity & Tasks",
        icon: Activity,
        availability: "connected",
        summary: "Due and overdue treatment steps, pending pregnancy checks and recent record changes.",
        permission: "canViewStaffData",
        keywords: ["tasks", "todo", "schedule", "due"],
      },
    ],
  },
  {
    label: "Farm Operations",
    items: [
      {
        path: "/farms",
        label: "Farms & Clients",
        icon: Tractor,
        availability: "partial",
        summary: "Registered sites and recorded farm locations, with the records linked to each.",
        permission: "canViewStaffData",
        tabs: [
          { path: "/farms", label: "Farms" },
          { path: "/clients", label: "Clients" },
        ],
        keywords: ["site", "location", "customer"],
      },
      {
        path: "/animals",
        label: "Animal Registry",
        icon: PawPrint,
        availability: "connected",
        summary: "Donors, sires and recipients, each with their reproductive history.",
        permission: "canViewStaffData",
        tabs: [
          { path: "/animals", label: "Registry", end: true },
          { path: "/animals/new", label: "Register animal", permissionAny: ["canEnterLabData", "canEnterETData"] },
        ],
        keywords: ["cow", "heifer", "donor", "sire", "bull", "recipient", "tag"],
      },
      {
        path: "/orders",
        label: "Client Orders",
        icon: ClipboardList,
        availability: "connected",
        summary: "What each client ordered and how far each order has got, counted from the linked transfers and inseminations.",
        permission: "canViewStaffData",
        keywords: ["order", "request", "pairing", "progress", "delivered"],
      },
      {
        path: "/insemination",
        label: "Artificial Insemination",
        icon: Syringe,
        availability: "connected",
        summary: "Insemination cycles, their checks and the insemination rate, kept apart from embryo transfer.",
        permissionAny: ["canEnterETData", "canViewAnalytics"],
        keywords: ["ai", "insemination", "semen", "breeding"],
      },
    ],
  },
  {
    label: "Clinical & Laboratory",
    items: [
      {
        path: "/opu",
        label: "OPU Sessions",
        icon: Dna,
        availability: "connected",
        summary: "Ovum pick-up sessions: follicles, oocytes recovered and linked IVF batches.",
        permission: "canViewLab",
        tabs: [
          { path: "/opu", label: "Sessions", end: true },
          { path: "/opu/new", label: "New session", permission: "canEnterLabData" },
        ],
        keywords: ["ovum pick-up", "oocyte", "collection"],
      },
      {
        path: "/lab",
        label: "IVF Laboratory",
        icon: FlaskConical,
        availability: "connected",
        summary: "Lab board, IVF batches, oocyte assessment and IVM.",
        permission: "canViewLab",
        tabs: [
          { path: "/lab", label: "Board & inventory", permission: "canEnterLabData", end: true },
          { path: "/lab/batches", label: "IVF batches" },
          { path: "/lab/oocytes", label: "Oocytes & IVM", permission: "canEnterLabData" },
          { path: "/lab/manage", label: "Edit OPU & IVF records", permission: "canEnterLabData" },
        ],
        keywords: ["ivf", "ivm", "batch", "culture", "fertilization", "blastocyst"],
      },
      {
        path: "/embryos",
        label: "Embryos",
        icon: Beaker,
        availability: "connected",
        summary: "Individually recorded embryos: origin, stage, grade, freezing and transfer, and the frozen embryo bank.",
        permission: "canViewLab",
        tabs: [
          { path: "/embryos", label: "Embryos", end: true },
          // The frozen embryo bank (FR3.16–FR3.21, DEC-107 step 9): places, moves, owners, storage ending.
          { path: "/embryos/bank", label: "Embryo bank" },
        ],
        keywords: ["embryo", "inventory", "frozen", "cane", "bank", "straw", "tank", "storage", "thaw"],
      },
      {
        path: "/recipients",
        label: "Recipients & Treatments",
        icon: CalendarHeart,
        availability: "connected",
        summary: "Recipient roster, evaluations, synchronisation enrolments and protocol schedules.",
        permission: "canViewStaffData",
        tabs: [
          { path: "/recipients", label: "Recipients" },
          { path: "/treatments", label: "Synchronisation", permission: "canEnterETData", end: true },
          { path: "/treatments/protocols", label: "Protocol schedules", permission: "canEnterETData" },
        ],
        keywords: ["recipient", "synchronization", "gnrh", "pg", "protocol", "cl", "heat"],
      },
      {
        path: "/transfers",
        label: "Embryo Transfers",
        icon: HeartPulse,
        availability: "connected",
        summary: "Every embryo transfer with its embryo, recipient, staff and latest pregnancy result.",
        permission: "canViewStaffData",
        tabs: [
          { path: "/transfers", label: "Transfer records", end: true },
          { path: "/transfers/manage", label: "Edit records", permission: "canEnterETData" },
          { path: "/transfers/new", label: "New transfer", permission: "canEnterETData" },
        ],
        keywords: ["et", "transfer", "case"],
      },
      {
        path: "/pregnancy",
        label: "Pregnancy Monitoring",
        icon: Microscope,
        availability: "connected",
        summary: "Pregnancy-check worklist, calendar and per-transfer outcome history.",
        permission: "canViewStaffData",
        tabs: [
          { path: "/pregnancy", label: "Worklist", end: true },
          { path: "/pregnancy/calendar", label: "Calendar" },
          { path: "/pregnancy/diagnosis", label: "Record checks", permission: "canEnterETData" },
        ],
        keywords: ["pc1", "pc2", "pregnancy check", "ultrasound", "diagnosis"],
      },
    ],
  },
  {
    label: "AI Intelligence",
    items: [
      {
        path: "/ai/pregnancy-prediction",
        label: "Pregnancy Prediction",
        icon: Brain,
        availability: "connected",
        summary: "Pregnancy probability from pre-transfer features, with SHAP factors.",
        permission: "canViewPredictions",
        tabs: [
          { path: "/ai/pregnancy-prediction", label: "Predict" },
          { path: "/ai/model-performance", label: "Model performance", permission: "canViewResearch" },
        ],
        keywords: ["model", "probability", "shap", "ml"],
      },
      {
        path: "/ai/embryo-grading",
        label: "Embryo Image Grading",
        icon: Microscope,
        availability: "connected",
        summary: "Grade a microscopy image with the CNN and a Grad-CAM heatmap, when a trained model is installed; Settings shows whether one is.",
        permission: "canGradeEmbryos",
        keywords: ["image", "cnn", "grad-cam", "resnet"],
      },
      {
        path: "/quality",
        label: "Quality Control",
        icon: ShieldCheck,
        availability: "connected",
        summary: "Lab QC charts, anomalies and the data-issue review queue.",
        permission: "canViewLab",
        tabs: [
          { path: "/quality", label: "Lab QC", permission: "canEnterLabData", end: true },
          { path: "/quality/issues", label: "Issue queue" },
        ],
        keywords: ["qc", "anomaly", "data quality", "missing"],
      },
      {
        path: "/assistant",
        label: "Research Assistant",
        icon: BookOpen,
        availability: "connected",
        summary: "Ask the literature library; answers cite the documents they came from.",
        permission: "canViewStaffData",
        keywords: ["literature", "rag", "papers", "chat"],
      },
      {
        path: "/intelligence",
        label: "Decision Support",
        icon: Lightbulb,
        availability: "planned",
        summary: "Suggested follow-ups with evidence, approved by a person. Not built yet.",
        permission: "canViewStaffData",
        keywords: ["agent", "suggestions", "recommendations"],
      },
    ],
  },
  {
    label: "Insights",
    items: [
      {
        path: "/analytics",
        label: "Analytics",
        icon: BarChart3,
        availability: "connected",
        summary: "Lab, transfer, pregnancy, farm and technician analyses with denominators.",
        permission: "canViewAnalytics",
        tabs: [
          { path: "/analytics", label: "Overview", end: true },
          { path: "/analytics/lab", label: "Lab" },
          { path: "/analytics/et", label: "Transfers" },
          { path: "/analytics/pregnancy", label: "Pregnancy" },
          { path: "/analytics/farms", label: "Farms" },
          { path: "/analytics/technicians", label: "Technicians" },
          { path: "/analytics/research", label: "Research", permission: "canViewResearch" },
        ],
        keywords: ["rates", "performance", "donor", "sire"],
      },
      {
        path: "/reports",
        label: "Reports",
        icon: FileText,
        availability: "connected",
        summary: "Export datasets as CSV.",
        permission: "canExportReports",
        keywords: ["export", "csv", "download"],
      },
      {
        path: "/data/import",
        label: "Data Import",
        icon: Upload,
        availability: "connected",
        summary: "Inspect, preview and commit CSV imports.",
        permissionAny: ["canEnterLabData", "canEnterETData"],
        keywords: ["csv", "upload", "intake"],
      },
      {
        path: "/data/review-flags",
        label: "Review Flags",
        icon: ClipboardCheck,
        availability: "connected",
        summary: "Open questions in the data: record the vet team's answer, then close each.",
        permissionAny: ["canEnterETData"],
        keywords: ["review", "flags", "questions", "vet team"],
      },
    ],
  },
  {
    label: "Administration",
    items: [
      {
        path: "/settings/users",
        label: "Users & Roles",
        icon: Users,
        availability: "connected",
        summary: "User accounts, roles and sites.",
        permission: "canManageUsers",
        keywords: ["admin", "account", "role", "site", "laboratory"],
      },
      {
        path: "/settings",
        label: "Settings",
        icon: Settings,
        availability: "partial",
        summary: "Your profile, organisation, outcome mapping and model versions. Profile edits and notification preferences have no backend yet.",
        permission: "canViewStaffData",
        keywords: ["profile", "preferences", "organization"],
      },
      {
        path: "/audit",
        label: "Audit Logs",
        icon: History,
        availability: "connected",
        summary: "Who changed which record, and when.",
        permission: "canManageUsers",
        keywords: ["history", "changes", "log"],
      },
    ],
  },
];

export function canSee(
  permissions: PermissionSet,
  item: { permission?: Permission; permissionAny?: Permission[] }
): boolean {
  if (item.permission) return Boolean(permissions[item.permission]);
  if (item.permissionAny) return item.permissionAny.some((p) => Boolean(permissions[p]));
  return true;
}

function matches(pathname: string, path: string, end?: boolean): boolean {
  if (end) return pathname === path;
  return pathname === path || pathname.startsWith(`${path}/`);
}

/**
 * The sidebar item a URL belongs to. Longest match wins, and an item's tabs
 * count as its own paths, so `/treatments/protocols` lights "Recipients &
 * Treatments" and `/settings/users` lights "Users & Roles", not "Settings".
 */
export function findActiveItem(pathname: string): NavItem | undefined {
  let best: { item: NavItem; length: number } | undefined;
  for (const section of NAV_SECTIONS) {
    for (const item of section.items) {
      const paths = [item.path, ...(item.tabs ?? []).map((t) => t.path)];
      for (const p of paths) {
        if (matches(pathname, p) && (!best || p.length > best.length)) best = { item, length: p.length };
      }
    }
  }
  return best?.item;
}

export function isTabActive(pathname: string, tab: NavTab, siblings: NavTab[]): boolean {
  if (tab.end) return pathname === tab.path;
  if (!matches(pathname, tab.path)) return false;
  // A longer sibling that also matches (e.g. /lab/batches under /lab) wins.
  return !siblings.some((s) => s !== tab && s.path.length > tab.path.length && matches(pathname, s.path, s.end));
}
