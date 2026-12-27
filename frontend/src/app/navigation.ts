import {
  Activity,
  BarChart3,
  Beaker,
  BookOpen,
  Brain,
  CalendarHeart,
  ClipboardCheck,
  ClipboardList,
  Dna,
  FileText,
  FlaskConical,
  HeartPulse,
  History,
  LayoutDashboard,
  LineChart,
  MessageSquare,
  Microscope,
  PawPrint,
  Settings,
  ShieldCheck,
  Syringe,
  Tractor,
  type LucideIcon,
  Upload,
  Users,
  Link2,
} from "lucide-react";
import type { CanonicalRole, Permission, PermissionSet } from "@/lib/roleRoutes";

/**
 * The sidebar, the module tabs above a page, global search and the feature
 * matrix all read this table, so a screen's label, permission and
 * availability are stated once.
 *
 * Permissions mirror what the API allows each role (PLAN step 2.1). Viewers are
 * outside prospects and see no programme screen (canViewStaffData); a record is not for a researcher (canViewRecords,
 * DEC-146); the laboratory is for admins and embryologists (canViewLab, DEC-82); pages built around writing are limited
 * to the roles the API lets write. Hiding a link is a convenience; the API is what enforces access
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
        summary: "Your role's home; for administrators and researchers, the programme's figures and trends under the filters.",
        permission: "canViewStaffData",
        keywords: ["home", "kpi", "overview"],
      },
      {
        path: "/activity",
        label: "Activity & Tasks",
        icon: Activity,
        availability: "connected",
        summary: "Due and overdue treatment steps, pending pregnancy checks and recent record changes.",
        permission: "canViewRecords",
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
        permission: "canViewFarmsAndClients",
        tabs: [
          { path: "/farms", label: "Farms" },
          { path: "/clients", label: "Clients" },
          // Adding, editing and hiding sites, moved here from Administration (CHANGES_WANTED #24, #27; DEC-167).
          { path: "/farms/sites", label: "Sites", permission: "canManageUsers" },
        ],
        keywords: ["site", "location", "customer"],
      },
      {
        path: "/animals",
        label: "Animal Registry",
        icon: PawPrint,
        availability: "connected",
        summary: "Donors, sires and recipients, each with their reproductive history.",
        permission: "canViewRecords",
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
        permission: "canViewRecords",
        keywords: ["order", "request", "pairing", "progress", "delivered"],
      },
      {
        path: "/insemination",
        label: "Artificial Insemination",
        icon: Syringe,
        availability: "connected",
        summary: "Insemination cycles, their checks and the insemination rate, kept apart from embryo transfer.",
        permission: "canEnterETData",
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
        summary: "Ovum pick-up sessions at the farm: follicles, oocytes recovered and linked IVF batches.",
        permission: "canViewOPU",
        tabs: [
          { path: "/opu", label: "Sessions", end: true },
          { path: "/opu/new", label: "New session", permission: "canRecordOPU" },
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
          { path: "/lab/manage", label: "Record & correct IVF batches", permission: "canEnterLabData" },  // DEC-187: OPU sessions on /opu only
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
        permission: "canViewRecords",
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
        permission: "canViewRecords",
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
        permission: "canViewRecords",
        tabs: [
          { path: "/pregnancy", label: "Worklist", end: true },
          { path: "/pregnancy/calendar", label: "Calendar" },
          { path: "/pregnancy/diagnosis", label: "Record checks", permission: "canEnterETData" },
          { path: "/pregnancy/results", label: "Enter results", permission: "canEnterETData" },
          // DEC-205: what stands out on the transfers that did not end in a pregnancy (vet and admin).
          { path: "/pregnancy/not-pregnant", label: "Not pregnant", permission: "canViewPossibleReasons" },
        ],
        keywords: ["pc1", "pc2", "pregnancy check", "ultrasound", "diagnosis", "not pregnant", "open", "possible reasons", "why"],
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
        ],
        keywords: ["model", "probability", "shap", "ml"],
      },
      {
        path: "/matching",
        label: "Matching",
        icon: Link2,
        availability: "connected",
        summary: "The recipients who may receive an embryo on a day; ranked only when the model clearly beats chance.",
        permission: "canViewRecords",
        keywords: ["match", "embryo recipient", "shortlist", "eligible recipients"],
      },
      {
        path: "/ai/model-performance",
        label: "Model Performance",
        icon: LineChart,
        availability: "connected",
        summary: "How the pregnancy model scored on cases it never saw, its versions and its monitoring.",
        permission: "canViewResearch",
        keywords: ["model", "auc", "registry", "monitoring"],
      },
      {
        path: "/ai/embryo-grading",
        label: "Embryo Image Grading",
        icon: Microscope,
        availability: "connected",
        summary: "Poor or usable from a blastocyst image, with the regions behind the answer, when a trained model is installed; Settings shows whether one is.",
        permission: "canGradeEmbryos",
        keywords: ["image", "grade", "heatmap", "blastocyst"],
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
          { path: "/quality/issues", label: "Issue queue", permission: "canEnterLabData" },
        ],
        keywords: ["qc", "anomaly", "data quality", "missing"],
      },
      {
        path: "/assistant",
        label: "Research Assistant",
        icon: BookOpen,
        availability: "connected",
        summary: "Search the literature library; each passage names its paper.",
        // Administrators and researchers only (owner, 9 December; DEC-170).
        permission: "canViewAnalytics",
        keywords: ["literature", "rag", "papers", "chat"],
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
        summary: "Eight analysis pages under the dashboard's filters, each rate with its counts and 95% interval.",
        permission: "canViewAnalytics",
        tabs: [
          { path: "/analytics", label: "Overview", end: true },
          { path: "/analytics/charts", label: "Charts" },
          { path: "/analytics/lab", label: "Lab" },
          { path: "/analytics/et", label: "Transfers" },
          { path: "/analytics/pregnancy", label: "Pregnancy" },
          { path: "/analytics/farms", label: "Farms", permission: "canViewFarmsAndClients" },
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
        summary: "Export the records as CSV, PDF or JSON; monthly and client reports.",
        permission: "canExportReports",
        keywords: ["export", "csv", "download"],
      },
      {
        path: "/data/import",
        label: "Data Import",
        icon: Upload,
        availability: "connected",
        summary: "Check, preview and import a CSV, Excel or OpenDocument file.",
        permission: "canImportData",  // SRS FR2.26: administrators and data managers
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
        path: "/messages",
        label: "Messages",
        icon: MessageSquare,
        availability: "connected",
        summary: "Visitors' messages: answer each, make it a client, or decline it.",
        permission: "canManageUsers",
        keywords: ["message", "consultation", "viewer", "request"],
      },
      {
        path: "/settings/users",
        label: "Users & Roles",
        icon: Users,
        availability: "connected",
        summary: "User accounts and roles.",
        permission: "canManageUsers",
        keywords: ["admin", "account", "role"],
      },
      {
        path: "/settings",
        label: "Settings",
        icon: Settings,
        availability: "partial",
        summary: "Your account and organisation; the lists and technicians for the roles that keep them; for administrators, page visits and viewing the app as a role.",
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

// ── Each role's menu (SRS FR1.17, FR7.11; FRONTEND_SPEC §3; DEC-107 step 12) ────────────────────────────────────

export interface MenuEntry {
  /** A page in NAV_SECTIONS, as an item or one of its tabs: its permission and availability come from there. */
  path: string;
  label: string;
  icon: LucideIcon;
  /** A sub-group inside the workspace; its name is shown above the first entry of each run of the same group. */
  group?: string;
}

export interface MenuSection {
  label: string;
  entries: MenuEntry[];
}

type MenuRole = "admin" | "embryologist" | "veterinarian" | "researcher";

/**
 * The sidebar of each staff role, grouped into six workspaces (Overview, Herd Management, Laboratory, Reproduction,
 * Analytics, Administration) after the restructuring proposal. Built from the existing pages, and only the role's own
 * work. A page left out of a role's menu is still reached from links and global search when the role may read it; one
 * the role may not read is never listed (menuFor() checks every entry against NAV_SECTIONS). Viewers have no menu:
 * they are sent to /welcome. Imports are off the sidebar except for veterinarians who are data managers (SRS FR2.26).
 */
// Frozen bank, Synchronization, Enter results and Not pregnant (DEC-205) are tabs of Embryos, Recipients and Pregnancy
// checks, not sidebar entries (owner, 3 and 4 December 2026).
export const ROLE_MENUS: Record<MenuRole, MenuSection[]> = {
  admin: [
    { label: "Overview", entries: [
      { path: "/dashboard", label: "The programme today", icon: LayoutDashboard },
      { path: "/activity", label: "Worklist", icon: Activity },
    ] },
    { label: "Herd Management", entries: [
      { path: "/animals", label: "Animal registry", icon: PawPrint },
      { path: "/recipients", label: "Recipients", icon: CalendarHeart, group: "Recipient selection" },
      { path: "/farms", label: "Farms & clients", icon: Tractor, group: "Clients" },
      { path: "/orders", label: "Client orders", icon: ClipboardList, group: "Clients" },
      { path: "/opu", label: "OPU sessions", icon: Dna, group: "At the farm" },  // DEC-178: done and recorded at the farm
    ] },
    { label: "Laboratory", entries: [
      { path: "/lab", label: "IVF laboratory", icon: FlaskConical },
      { path: "/embryos", label: "Embryos", icon: Beaker },
      { path: "/ai/embryo-grading", label: "Embryo grading", icon: Microscope, group: "Embryo assessment" },
      { path: "/quality", label: "Quality control", icon: ShieldCheck, group: "Quality" },
    ] },
    { label: "Reproduction", entries: [
      { path: "/insemination", label: "Insemination", icon: Syringe, group: "ET planning" },
      { path: "/matching", label: "Matching", icon: Link2, group: "ET planning" },
      { path: "/ai/pregnancy-prediction", label: "Pregnancy estimate", icon: Brain, group: "ET planning" },
      { path: "/transfers", label: "Embryo transfers", icon: HeartPulse, group: "Transfer and diagnosis" },
      { path: "/pregnancy", label: "Pregnancy checks", icon: Microscope, group: "Transfer and diagnosis" },
    ] },
    { label: "Analytics", entries: [
      { path: "/analytics", label: "Analytics", icon: BarChart3 },
      { path: "/reports", label: "Reports", icon: FileText },
      { path: "/assistant", label: "Literature", icon: BookOpen },
    ] },
    { label: "Administration", entries: [
      { path: "/messages", label: "Messages", icon: MessageSquare },
      { path: "/settings/users", label: "Users & approvals", icon: Users },
      { path: "/data/review-flags", label: "Review flags", icon: ClipboardCheck },
      { path: "/audit", label: "Audit trail", icon: History },
      { path: "/settings", label: "Settings", icon: Settings },
    ] },
  ],
  embryologist: [
    { label: "Overview", entries: [
      { path: "/dashboard", label: "Today in the lab", icon: LayoutDashboard },
      { path: "/activity", label: "Worklist", icon: Activity },
    ] },
    { label: "Herd Management", entries: [
      { path: "/animals", label: "Donors and sires", icon: PawPrint },
      { path: "/orders", label: "Client orders", icon: ClipboardList, group: "Clients" },  // read-only for the lab (FR2.58)
      { path: "/opu", label: "OPU sessions", icon: Dna, group: "At the farm" },  // DEC-178: done and recorded at the farm
    ] },
    { label: "Laboratory", entries: [
      { path: "/lab", label: "IVF laboratory", icon: FlaskConical },
      { path: "/embryos", label: "Embryos", icon: Beaker },
      { path: "/ai/embryo-grading", label: "Grading", icon: Microscope, group: "Embryo assessment" },
      { path: "/quality", label: "Lab quality", icon: ShieldCheck, group: "Quality" },
    ] },
    { label: "Reproduction", entries: [
      { path: "/matching", label: "Matching", icon: Link2, group: "ET planning" },
      { path: "/ai/pregnancy-prediction", label: "Pregnancy estimate", icon: Brain, group: "ET planning" },
    ] },
    { label: "Analytics", entries: [
      { path: "/reports", label: "Reports", icon: FileText },
    ] },
    { label: "Administration", entries: [
      { path: "/settings", label: "Settings", icon: Settings },
    ] },
  ],
  veterinarian: [
    { label: "Overview", entries: [
      { path: "/dashboard", label: "Today in the field", icon: LayoutDashboard },
      { path: "/activity", label: "Worklist", icon: Activity },
    ] },
    { label: "Herd Management", entries: [
      { path: "/animals", label: "Animal registry", icon: PawPrint },
      { path: "/recipients", label: "Recipients", icon: CalendarHeart, group: "Recipient selection" },
      { path: "/orders", label: "Client orders", icon: ClipboardList, group: "Clients" },  // read-only for the vet (FR2.58)
      { path: "/opu", label: "OPU sessions", icon: Dna, group: "At the farm" },  // DEC-178: done and recorded at the farm
    ] },
    { label: "Reproduction", entries: [
      { path: "/insemination", label: "Insemination", icon: Syringe, group: "ET planning" },
      { path: "/matching", label: "Matching", icon: Link2, group: "ET planning" },
      { path: "/ai/pregnancy-prediction", label: "Pregnancy estimate", icon: Brain, group: "ET planning" },
      { path: "/transfers", label: "Embryo transfers", icon: HeartPulse, group: "Transfer and diagnosis" },
      { path: "/pregnancy", label: "Pregnancy checks", icon: Microscope, group: "Transfer and diagnosis" },
    ] },
    { label: "Analytics", entries: [
      { path: "/reports", label: "Transfer reports", icon: FileText },
    ] },
    { label: "Administration", entries: [
      { path: "/data/review-flags", label: "Review flags", icon: ClipboardCheck },
      // SRS FR2.26: shown only to a veterinarian an administrator made a data manager (canImportData).
      { path: "/data/import", label: "Imports", icon: Upload },
      { path: "/settings", label: "Settings", icon: Settings },
    ] },
  ],
  // Analyses only (owner, 25 November, DEC-146): no record, no estimate, no client, farm or staff name.
  researcher: [
    { label: "Overview", entries: [
      { path: "/dashboard", label: "Results", icon: LayoutDashboard },
    ] },
    { label: "Analytics", entries: [
      { path: "/analytics", label: "Comparisons", icon: BarChart3 },
      { path: "/analytics/research", label: "Research analyses", icon: FlaskConical },
      { path: "/reports", label: "Files without names", icon: FileText },
      { path: "/assistant", label: "Literature", icon: BookOpen },
    ] },
    { label: "Administration", entries: [
      { path: "/settings", label: "Settings", icon: Settings },
    ] },
  ],
};

function navTarget(path: string): { item: NavItem; tab?: NavTab } | undefined {
  for (const section of NAV_SECTIONS) {
    for (const item of section.items) {
      if (item.path === path) return { item };
      const tab = item.tabs?.find((t) => t.path === path);
      if (tab) return { item, tab };
    }
  }
  return undefined;
}

/** Whether a menu entry may be listed for these permissions: a built page the role may open (FR1.17, USE-13). */
export function entryAllowed(permissions: PermissionSet, path: string): boolean {
  const target = navTarget(path);
  if (!target || target.item.availability === "planned") return false;
  return canSee(permissions, target.item) && (!target.tab || canSee(permissions, target.tab));
}

/** The role's menu with every entry it may not open left out. Viewers get none. */
export function menuFor(role: CanonicalRole, permissions: PermissionSet): MenuSection[] {
  const key: MenuRole | undefined = role === "organization_admin" ? "admin" : role === "viewer" ? undefined : role;
  return (key ? ROLE_MENUS[key] : [])
    .map((s) => ({ ...s, entries: s.entries.filter((e) => entryAllowed(permissions, e.path)) }))
    .filter((s) => s.entries.length > 0);
}

/** The menu entry a URL belongs to: the longest entry it falls under, else the entry for its page's sidebar item. */
export function activeEntry(sections: MenuSection[], pathname: string): string | undefined {
  const entries = sections.flatMap((s) => s.entries);
  let best: string | undefined;
  for (const e of entries) if (matches(pathname, e.path) && (!best || e.path.length > best.length)) best = e.path;
  if (best) return best;
  const item = findActiveItem(pathname);
  if (!item) return undefined;
  const own = [item.path, ...(item.tabs ?? []).map((t) => t.path)];
  return entries.find((e) => own.includes(e.path))?.path;
}
