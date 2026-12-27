/**
 * Ovulite's four operational roles, plus the two support roles the backend
 * already issues.
 *
 *   admin         → runs the platform          (Command Center)
 *   embryologist  → runs the IVF laboratory    (OPU → embryo → freeze)
 *   veterinarian  → runs recipients and ET     (sync → CL → transfer → PD)
 *   researcher    → analyses outcomes          (analytics, models, files without names; no record)
 *
 * Support roles: `organization_admin` (the same as admin) and `viewer` (an
 * outside prospect who reaches no record). `et team` is the legacy string for `veterinarian` — the ET
 * dataset was imported with it, so both resolve to the same permissions.
 */

export const CANONICAL_ROLES = [
  "admin",
  "organization_admin",
  "embryologist",
  "veterinarian",
  "researcher",
  "viewer",
] as const;

export type CanonicalRole = (typeof CANONICAL_ROLES)[number];

/**
 * Map any role string the backend might hand us onto a canonical role.
 * Order matters: the most specific match wins.
 */
export function normalizeRole(role: string | null | undefined): CanonicalRole {
  const r = (role ?? "").trim().toLowerCase();
  if (!r) return "viewer";

  if (r.includes("organization_admin") || r.includes("organization admin")) return "organization_admin";
  if (r.includes("admin")) return "admin";
  // "lab" must be tested before the bare "technician" fallback below, or
  // "lab technician" would resolve to the ET side.
  if (r.includes("embryologist") || r.includes("lab")) return "embryologist";
  if (r.includes("research") || r.includes("analyst") || r.includes("data scientist")) return "researcher";
  if (r.includes("vet") || r.includes("et team") || r.includes("et-team") || r.includes("et_team")) {
    return "veterinarian";
  }
  // A bare "technician" is an ET technician in this dataset — the lab side is
  // always recorded as "embryologist" or "lab …".
  if (r.includes("technician")) return "veterinarian";
  return "viewer";
}

/**
 * Every operational role lands on `/dashboard` — the dashboard reshapes itself
 * per role (see buildRoleConfig in features/dashboard/DashboardPage), so a lab
 * user gets the laboratory view and a vet gets the recipient view at the same
 * URL. A viewer is an outside prospect (DEC-21) and reaches no programme
 * record, so they land on `/welcome`, which reads nothing from the API.
 */
export function getRoleLandingPath(role: string | null | undefined): string {
  return normalizeRole(role) === "viewer" ? "/welcome" : "/dashboard";
}

export function getRoleDisplayName(role: string | null | undefined): string {
  switch (normalizeRole(role)) {
    case "admin":
      return "System Administrator";
    case "organization_admin":
      return "Organization Administrator";
    case "embryologist":
      return "Embryologist / Lab Team";
    case "veterinarian":
      return "Veterinarian / ET Team";
    case "researcher":
      return "Researcher / Data Analyst";
    case "viewer":
    default:
      return "Viewer";
  }
}

export type PermissionSet = {
  /**
   * Read the programme's records at all. False only for viewers, who are
   * outside prospects (DEC-21); the API refuses them every staff endpoint
   * (STAFF_ROLES in backend/app/auth/dependencies.py).
   */
  canViewStaffData: boolean;
  /**
   * Read a record itself: a case, an animal, an embryo, a client, an order. Not the researcher, who reads analyses
   * only (owner, 25 November, DEC-146). Matches RECORD_ROLES in backend/app/auth/dependencies.py.
   */
  canViewRecords: boolean;
  /**
   * Open the farms' and clients' pages and the farm comparison, which names them: administrators only (owner,
   * 2 December, DEC-161). Other roles see a farm's or a client's name on a record as plain text. Client orders stay
   * readable by staff (SRS FR2.58).
   */
  canViewFarmsAndClients: boolean;
  /**
   * Read the laboratory: OPU, IVF batches, the lab board, stock and quality
   * control. Veterinarians do no lab work (DEC-82); they still choose an
   * embryo for a transfer and see its grade. Matches LAB_READ_ROLES.
   */
  canViewLab: boolean;
  /** Create and manage users, laboratories and org settings. */
  canManageUsers: boolean;
  /** Read the analytics environment (rates, protocol and donor performance). */
  canViewAnalytics: boolean;
  /** See org-wide data including the data-quality checklist. */
  canViewAllData: boolean;
  /** Write OPU / IVF / embryo records. */
  canEnterLabData: boolean;
  /** Write recipient / transfer / pregnancy-diagnosis records. */
  canEnterETData: boolean;
  /** See OPU sessions (owner, 10 December 2026, DEC-178): the veterinarian who does them, the lab that takes them on. */
  canViewOPU: boolean;
  /** Record and correct an OPU session: the veterinarian and the administrator, not the laboratory (DEC-178). */
  canRecordOPU: boolean;
  /** Use the AI grading tool and record a manual grade. */
  canGradeEmbryos: boolean;
  canEditSettings: boolean;
  canExportReports: boolean;
  /** Import files (SRS FR2.26): administrators, and staff an administrator makes data managers (permissionsOf). */
  canImportData: boolean;
  /** Model evaluation, dataset explorer, protocol comparison. */
  canViewResearch: boolean;
  /** See the prediction surface. */
  canViewPredictions: boolean;
  /**
   * Generate a prediction. Split out of canEnterETData because asking the
   * model about a candidate transfer is not the same privilege as writing
   * clinical records: it commits nothing, and an embryologist choosing
   * between freezing and transferring an embryo has a genuine use for it.
   * Recording the actual outcome — whether the recipient was pregnant — is
   * an ET-side observation and stays on canEnterETData.
   */
  canRunPredictions: boolean;
  /**
   * Read the possible reasons on a transfer that did not end in a pregnancy, and their list (DEC-205): the veterinarian
   * and the administrator. Matches READERS in backend/app/api/possible_reasons.py.
   */
  canViewPossibleReasons: boolean;
};

const VET_PERMISSIONS: PermissionSet = {
  canViewStaffData: true,
  canViewRecords: true,
  canViewFarmsAndClients: false,
  canViewLab: false,
  canManageUsers: false,
  canViewAnalytics: false,
  canViewAllData: false,
  canEnterLabData: false,
  canEnterETData: true,
  canViewOPU: true,
  canRecordOPU: true,
  canGradeEmbryos: false,
  canEditSettings: false,
  canExportReports: true,
  canImportData: false,
  canViewResearch: false,
  canViewPredictions: true,
  canRunPredictions: true,
  canViewPossibleReasons: true,
};

const ADMIN_PERMISSIONS: PermissionSet = {
  canViewStaffData: true,
  canViewRecords: true,
  canViewFarmsAndClients: true,
  canViewLab: true,
  canManageUsers: true,
  canViewAnalytics: true,
  canViewAllData: true,
  canEnterLabData: true,
  canEnterETData: true,
  canViewOPU: true,
  canRecordOPU: true,
  canGradeEmbryos: true,
  canEditSettings: true,
  canExportReports: true,
  canImportData: false,
  canViewResearch: true,
  canViewPredictions: true,
  canRunPredictions: true,
  canViewPossibleReasons: true,
};

export const ROLE_PERMISSIONS: Record<CanonicalRole, PermissionSet> & {
  /** Legacy alias kept so imported `et team` accounts resolve. */
  "et team": PermissionSet;
} = {
  admin: ADMIN_PERMISSIONS,

  // Matches how organizations.py already treats organization_admin, and the
  // backend's LAB_WRITE_ROLES / ET_WRITE_ROLES groupings.
  organization_admin: ADMIN_PERMISSIONS,

  embryologist: {
    canViewStaffData: true,
    canViewRecords: true,
    canViewFarmsAndClients: false,
    canViewLab: true,
    canManageUsers: false,
    canViewAnalytics: false,
    canViewAllData: false,
    canEnterLabData: true,
    canEnterETData: false,
    canViewOPU: true,
    canRecordOPU: false,
    canGradeEmbryos: true,
    canEditSettings: false,
    canExportReports: true,
    canImportData: false,
    canViewResearch: false,
    canViewPredictions: true,
    // Can ask the model about a candidate transfer — useful when deciding
    // whether to freeze or transfer an embryo — but cannot record whether the
    // recipient became pregnant, which is an ET-side observation.
    canRunPredictions: true,
    canViewPossibleReasons: false,
  },

  veterinarian: VET_PERMISSIONS,

  // Reads analyses, and no record (owner, 25 November, DEC-146): rates, comparisons, the model's test, the literature and
  // files without names. No pregnancy estimate, no lab or field screen, no client, farm or staff name.
  researcher: {
    canViewStaffData: true,
    canViewRecords: false,
    canViewFarmsAndClients: false,
    canViewLab: false,
    canManageUsers: false,
    canViewAnalytics: true,
    canViewAllData: false,
    canEnterLabData: false,
    canEnterETData: false,
    canViewOPU: false,
    canRecordOPU: false,
    canGradeEmbryos: false,
    canEditSettings: false,
    canExportReports: true,
    canImportData: false,
    canViewResearch: true,
    canViewPredictions: false,
    // Read-only by definition: the research role analyses outcomes, it does
    // not create records of any kind.
    canRunPredictions: false,
    canViewPossibleReasons: false,
  },

  // An outside prospect (DEC-21): signs in, and reaches no record. The public
  // results page they will read is PLAN step 5.1.
  viewer: {
    canViewStaffData: false,
    canViewRecords: false,
    canViewFarmsAndClients: false,
    canViewLab: false,
    canManageUsers: false,
    canViewAnalytics: false,
    canViewAllData: false,
    canEnterLabData: false,
    canEnterETData: false,
    canViewOPU: false,
    canRecordOPU: false,
    canGradeEmbryos: false,
    canEditSettings: false,
    canExportReports: false,
    canImportData: false,
    canViewResearch: false,
    canViewPredictions: false,
    canRunPredictions: false,
    canViewPossibleReasons: false,
  },

  "et team": VET_PERMISSIONS,
};

export type Permission = keyof PermissionSet;

/** Resolve a raw backend role string straight to its permission set. */
export function getPermissions(role: string | null | undefined): PermissionSet {
  return ROLE_PERMISSIONS[normalizeRole(role)];
}

/** The signed-in person's permissions: their role's, and the import if an administrator made them a data manager
 * (SRS FR2.26, migration 046). Only administrators import by role; the server keeps the same rule. */
export function permissionsOf(user: { role?: string | null; data_manager?: boolean } | null | undefined): PermissionSet {
  const base = getPermissions(user?.role);
  const role = normalizeRole(user?.role);
  const admin = role === "admin" || role === "organization_admin";
  const writer = role === "embryologist" || role === "veterinarian";
  return { ...base, canImportData: admin || (Boolean(user?.data_manager) && writer) };
}
