/**
 * Shared TypeScript types for API responses and entities.
 */

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface Donor {
  donor_id: number;
  tag_id: string;
  /** SRS FR2.1 (migration 045): where the donor is kept; one donor per tag and farm. */
  farm_location?: string | null;
  breed: string | null;
  birth_weight_epd: number | null;
  notes: string | null;
  /** SRS FR2.27 (migration 038): Active, Sold or moved, Died or Culled; a date and reason for every one but Active. */
  active?: boolean;
  status?: string;
  status_date?: string | null;
  status_reason?: string | null;
  version?: number;
  created_at: string;
  updated_at: string;
}

export interface Sire {
  sire_id: number;
  name: string;
  breed: string | null;
  birth_weight_epd: number | null;
  semen_type: string | null;
  /** SRS FR2.12 (migration 045): from the semen suppliers' list. */
  semen_supplier?: string | null;
  notes: string | null;
  /** SRS FR2.32 (migration 050): a full animal record, or a semen source (stud, bull name, straw batch). */
  record_kind?: "Animal" | "Semen source";
  straw_batch?: string | null;
  /** SRS FR2.27 (migration 038): Active, Sold or moved, Died or Culled; a date and reason for every one but Active. */
  active?: boolean;
  status?: string;
  status_date?: string | null;
  status_reason?: string | null;
  version?: number;
  created_at: string;
  updated_at: string;
}

export interface Recipient {
  recipient_id: number;
  /** SRS FR2.28 (migration 050): the same animal's donor record. */
  donor_id?: number | null;
  tag_id: string;
  farm_location: string | null;
  /** Site this record belongs to. `farm_location` is the imported free
   *  text kept as the source record; this is what new writes set. */
  laboratory_id: number | null;
  cow_or_heifer: string | null;
  breed?: string | null;
  birth_date?: string | null;
  parity?: number | null;
  reproductive_status?: string | null;
  reproductive_disorders?: string | null;
  previous_ai_count?: number | null;
  previous_et_count?: number | null;
  /** Derived from birth_date by the API; null when the birth date is unknown. */
  age_years?: number | null;
  notes: string | null;
  /** SRS FR2.27 (migration 038): Active, Sold or moved, Died or Culled; a date and reason for every one but Active. */
  active?: boolean;
  status?: string;
  status_date?: string | null;
  status_reason?: string | null;
  version?: number;
  created_at: string;
  updated_at: string;
}

export interface Technician {
  version?: number;
  /** SRS FR8.16: the record this one's work is counted with (an operator renamed). */
  same_person_as_id?: number | null;
  same_person_reason?: string | null;
  technician_id: number;
  name: string;
  role: string | null;
  active: boolean;
  created_at: string;
}

export interface Protocol {
  protocol_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  /** False once retired (SRS FR2.13): kept for the records that name it, offered on no form. */
  active?: boolean;
  name: string;
  description: string | null;
  /** SRS FR4.10, FR4.27 (migration 039): natural heat has no hormone steps; a transfer on it records the estrus date. */
  protocol_type?: "Synchronization" | "Natural heat";
  created_at: string;
}

/** GET /clients/: a client of the programme (migration 023). Contact details are filled for administrators only. */
export interface Client {
  client_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number;
  code: string | null;
  name: string;
  also_recorded_as: string | null;
  active: boolean;
  notes: string | null;
  contact_name: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  transfers: number;
  farms: string[];
  /** SRS FR10.13 (migration 051): consent to research use, with its date. */
  research_consent?: boolean;
  research_consent_on?: string | null;
  research_consent_note?: string | null;
}

export interface OPUSessionDonor {
  donor_id: number;
  tag_id: string | null;
  position: number;
  donor_tag_as_recorded: string | null;
}

export interface OPUSession {
  /** SRS FR2.49 (Phase 4b): the rules a stored session breaks. */
  data_issues?: string[];
  opu_id: number;
  /** Sent back as ?version= when saving: a save over a newer version is refused (SRS REL-8, migration 028). */
  version?: number;
  /** The donor when there is exactly one; null for a pooled session (migration 021, DEC-94). */
  donor_id: number | null;
  /** The donor's tag, or for a pooled session every tag and "(pooled)". */
  donor_tag: string | null;
  /** Every donor, in the order recorded. A pooled session's totals are the whole session's, never split. */
  donors?: OPUSessionDonor[];
  pooled?: boolean;
  opu_date: string;
  technician_id: number | null;
  technician_name: string | null;
  farm_location: string | null;
  /** Site this record belongs to. `farm_location` is the imported free
   *  text kept as the source record; this is what new writes set. */
  laboratory_id: number | null;
  total_follicles: number | null;
  oocytes_recovered: number | null;
  viable_oocytes: number | null;
  recovery_rate: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface IVFBatch {
  /** SRS FR2.49 (Phase 4b): the rules a stored batch breaks. */
  data_issues?: string[];
  ivf_batch_id: number;
  /** Sent back as ?version= when saving (SRS REL-8, migration 028). */
  version?: number;
  opu_id: number;
  ivm_batch_id: number | null;
  opu_donor_tag: string | null;
  opu_date: string | null;
  sire_id: number | null;
  sire_name: string | null;
  /** The straw's semen and the sex it was sorted to (SRS FR3.3, DR-7; migration 047). */
  semen_type?: "Conventional" | "Sexed" | null;
  sorted_sex?: "Female" | "Male" | "Not sorted" | null;
  ivf_date: string | null;
  oocytes_used: number | null;
  mature_oocytes: number | null;
  cleaved_embryos: number | null;
  blastocysts: number | null;
  degenerated_embryos: number | null;
  culture_media: string | null;
  embryologist_id: number | null;
  /** SRS FR2.12 (migration 045): the site that did it. */
  laboratory_id?: number | null;
  embryologist_name: string | null;
  cleavage_rate: number | null;
  blastocyst_rate: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface Embryo {
  embryo_id: number;
  donor_id: number | null;
  sire_id: number | null;
  opu_id: number | null;
  ivf_batch_id: number | null;
  /** SRS FR3.5 (migration 047): IVF (made here, from its batch), MOET or Brought in; null for imported ones. */
  origin?: "IVF" | "MOET" | "Brought in" | null;
  origin_note?: string | null;
  opu_date: string | null;
  stage: number | null;
  grade: number | null;
  fresh_or_frozen: string | null;
  cane_number: string | null;
  freezing_date: string | null;
  /** In Culture, Transferable, Assigned, Transferred or Discarded. Saving a transfer sets Transferred (FR4.6). */
  status?: string | null;
  /** SRS FR3.15 (migration 050): released to a client or sold. */
  released_on?: string | null;
  released_to?: string | null;
  /** Sent back as ?version= when saving (SRS REL-8, migration 028). */
  version?: number;
  // The frozen embryo bank (migration 029, FR3.16–FR3.18). The place is set only by placing or moving the embryo.
  freezing_method?: string | null;
  frozen_by_technician_id?: number | null;
  straw_label?: string | null;
  owner_client_id?: number | null;
  order_line_id?: number | null;
  storage_end_date?: string | null;
  storage_location_id?: number | null;
  storage_location_label?: string | null;
  ai_grade: number | null;
  ai_viability: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ETTransfer {
  transfer_id: number;
  /** Sent back as ?version= when saving (SRS REL-8, migration 028). */
  version?: number;
  et_number: number | null;
  /** The recipient could not be checked (SRS FR4.20, migration 033). */
  follow_up_lost_on?: string | null;
  follow_up_lost_reason?: string | null;
  follow_up_lost_note?: string | null;
  /** Why the transfer went ahead to a recipient evaluated Not Recommended (SRS FR4.18, migration 035). */
  eligibility_override_reason?: string | null;
  lab: string | null;
  satellite: string | null;
  /** The register's customer column, as recorded. Not the client. */
  customer_id: string | null;
  /** The client the transfer was done for (migration 023). */
  client_id?: number | null;
  client_name?: string | null;
  et_date: string;
  farm_location: string | null;
  /** Site this record belongs to. `farm_location` is the imported free
   *  text kept as the source record; this is what new writes set. */
  laboratory_id: number | null;
  recipient_id: number | null;
  bc_score: number | null;
  cl_side: string | null;
  cl_measure_mm: number | null;
  protocol_id: number | null;
  protocol_name: string | null;
  embryo_stage: number | null;
  embryo_grade: number | null;
  fresh_or_frozen: string | null;
}

/* AI Agent Types */

export interface AgentQueryRequest {
  input: string;
  session_id?: string;
}

export interface AgentQueryResponse {
  output: string;
  used_tools: string[];
  intermediate_steps?: Array<Record<string, unknown>>;
  is_domain_refusal: boolean;
}

export interface AgentHealthResponse {
  status: "healthy" | "error";
  vectorstore_status: string;
  lab_data_status: string;
  message?: string;
}

export interface ETTransferDetail extends ETTransfer {
  /** Entry rules this stored record breaks (servers with the invalid-row fix). Shown, never hidden. */
  data_issues?: string[];
  /** Unresolved review flags an import recorded on this case (same servers). */
  open_questions?: number;
  /** Timing that cannot be right (SRS FR3.14), worded by the server: flagged, never refused. */
  timing_flags?: string[];
  /** Warnings from what is recorded (SRS FR4.16, FR4.17, FR4.22, FR4.25): never refused, never stored. */
  field_warnings?: string[];
  donor_tag?: string | null;
  donor_breed?: string | null;
  sire_name?: string | null;
  recipient_tag?: string | null;
  technician_name?: string | null;
  pc1_result: string | null;
  embryo_id?: number | null;
  heat_observed?: boolean | null;
  heat_day?: number | null;
  /** SRS FR4.27 (migration 039): the observed estrus date; required on a natural-heat protocol. */
  estrus_date?: string | null;
  technician_id?: number | null;
  assistant_name?: string | null;
  /** SRS FR4.3 (migration 047): the transfer's own details, all optional. */
  transfer_side?: "Left" | "Right" | null;
  transfer_location?: string | null;
  transfer_difficulty?: string | null;
  notes?: string | null;
  pc1_date?: string | null;
  donor_id?: number | null;
  sire_id?: number | null;
  opu_date?: string | null;
  cane_number?: string | null;
  /** Second pregnancy check, as recorded on the transfer row. */
  pc2_date?: string | null;
  pc2_result?: string | null;
  fetal_sexing?: string | null;
  days_in_pregnancy?: number | null;
  created_at?: string;
  updated_at?: string;
}

/* Analytics API Types (backend/app/schemas/analytics.py) */

export interface AnalyticsDateRange {
  first: string | null;
  last: string | null;
  span_months: number;
}

export interface AnalyticsEntityCounts {
  donors: number;
  recipients: number;
  technicians: number;
  protocols: number;
  sires: number;
}

export interface AnalyticsFreshFrozenStats {
  n: number;
  pregnant: number;
  rate: number | null;
}

export interface AnalyticsKPIResponse {
  total_transfers: number;
  with_outcome: number;
  pregnant: number;
  open: number;
  pregnancy_rate: number | null;
  /** SRS FR7.23, FR4.20 (Phase 4e): the rate's name, and what its denominator leaves out, each counted. */
  rate_name?: string;
  recheck?: number;
  awaiting?: number;
  lost_to_follow_up?: number;
  /** SRS FR7.1: embryos transferred ÷ embryos available, from the embryo records. */
  embryo_utilization: number | null;
  unique_embryos: number | null;
  embryos_available?: number | null;
  embryos_transferred?: number | null;
  date_range: AnalyticsDateRange;
  entity_counts: AnalyticsEntityCounts;
  fresh_vs_frozen: Record<string, AnalyticsFreshFrozenStats>;
}

/** One month of transfers (SRS FR7.21, FR7.22). The rate is pregnant over n_with_result, null when none has a
 *  result; n_awaiting have no result yet and are left out of it. incomplete: recent results may still come. */
export interface AnalyticsMonthlyTrend {
  month: string;
  n_transfers: number;
  n_with_result: number;
  n_pregnant: number;
  n_awaiting: number;
  pregnancy_rate: number | null;
  avg_cl: number | null;
  incomplete: boolean;
}

export interface AnalyticsFunnelStage {
  stage: string;
  count: number;
  rate_from_previous: number | null;
}

export interface AnalyticsFunnelResponse {
  stages: AnalyticsFunnelStage[];
  /** Items recorded with the transfers that are not funnel stages (CL measure, linked embryo). */
  coverage?: { label: string; count: number; total: number }[];
}

export interface AnalyticsProtocolRate {
  protocol_name: string;
  n_transfers: number;
  n_pregnant: number;
  pregnancy_rate: number;
  ci_lower: number;
  ci_upper: number;
}

export interface AnalyticsProtocolRatesResponse {
  protocols: AnalyticsProtocolRate[];
  total: number;
}

export interface AnalyticsProtocolRegression {
  coefficients: Record<string, number>;
  odds_ratios: Record<string, number>;
  intercept: number;
  n_samples: number;
  feature_names: string[];
  protocol_classes: string[];
  error: string | null;
}

export interface AnalyticsFeatureImportance {
  mean: number;
  std: number;
}

export interface AnalyticsProtocolImportance {
  feature_importances: Record<string, AnalyticsFeatureImportance>;
  protocol_total_importance: number;
  n_samples: number;
  error: string | null;
}

export interface AnalyticsDonorStats {
  donor_tag: string;
  breed: string | null;
  n_transfers: number;
  n_pregnant: number;
  pregnancy_rate: number;
  avg_cl: number | null;
  first_date: string | null;
  last_date: string | null;
  active_months: number;
}

export interface AnalyticsDonorStatsResponse {
  donors: AnalyticsDonorStats[];
  total: number;
}

export interface AnalyticsBiomarkerBin {
  range: string;
  n: number;
  pregnancy_rate: number;
  ci_lower: number | null;
  ci_upper: number | null;
  mean_value: number | null;
}

export interface AnalyticsBiomarkerResult {
  biomarker: string | null;
  bins: AnalyticsBiomarkerBin[];
  optimal_range: AnalyticsBiomarkerBin | null;
  optimal_bin: AnalyticsBiomarkerBin | null;
  overall_rate: number | null;
  total_records: number;
  error: string | null;
}

export interface AnalyticsBiomarkersResponse {
  cl_measure: AnalyticsBiomarkerResult | null;
  bc_score: AnalyticsBiomarkerResult | null;
  heat_day: AnalyticsBiomarkerResult | null;
}

/* Homepage Dashboard API Types (backend/app/schemas/dashboard.py) — live-queried, not cached */

export interface DashboardFilterValues {
  date_from?: string;
  date_to?: string;
  farm_location?: string;
  breed?: string;
  donor_id?: number;
  sire_id?: number;
  embryologist_id?: number;
  technician_id?: number;
  protocol_id?: number;
  fresh_or_frozen?: string;
}

export interface LabeledOption {
  id: number;
  label: string;
}

export interface DashboardFilterOptions {
  donors: LabeledOption[];
  sires: LabeledOption[];
  technicians: LabeledOption[];
  protocols: LabeledOption[];
  breeds: string[];
  farm_locations: string[];
  fresh_or_frozen: string[];
}

export interface DashboardSparklinePoint {
  bucket: string;
  value: number | null;
}

export interface DashboardKpiItem {
  key: string;
  label: string;
  value: number | null;
  unit: "count" | "percent";
  delta_pct: number | null;
  delta_direction: "up" | "down" | "flat" | null;
  sparkline: DashboardSparklinePoint[];
  comparison_label: string;
  /** Pregnancy rate only (SRS FR7.7, FR7.8, FR7.22): transfers with a result behind it, those awaiting one, a line
   *  saying so (with "low evidence" under 20 results), and whether the change from the previous period is clear. */
  n?: number | null;
  awaiting?: number | null;
  detail?: string | null;
  delta_clear?: boolean | null;
}

/** The programme's counts under the dashboard's filters and window, from the same records as its KPIs and funnel. */
export interface DashboardScope {
  donors: number;
  recipients: number;
  opu_sessions: number;
  ivf_batches: number;
  embryos: number;
  transfers: number;
  pregnant: number;
  not_pregnant: number;
  with_result: number;
  no_result: number;
}

export interface DashboardKpiResponse {
  kpis: DashboardKpiItem[];
  date_from: string;
  date_to: string;
  scope?: DashboardScope | null;
}

export interface DashboardFunnelStage {
  name: string;
  value: number;
  conversion_pct_from_previous: number | null;
  conversion_pct_from_first: number | null;
  // Set where the stage above counts a different set of animals, so the
  // conversion percentage is deliberately absent rather than nonsensical.
  cohort_break?: boolean;
  cohort_note?: string | null;
  /** When the share is over the IVF batches that record both counts: the two counts it compares. */
  paired_value?: number | null;
  paired_previous?: number | null;
}

export interface DashboardOmittedStage {
  name: string;
  reason: string;
}

export interface DashboardFunnelResponse {
  stages: DashboardFunnelStage[];
  omitted_stages: DashboardOmittedStage[];
}

/** n counts the records in the rate; awaiting have no outcome yet and are left out of it; incomplete: some of them
 *  may still get it, so the period's figure may change (SRS FR7.22). */
export interface DashboardTrendPoint {
  bucket_label: string;
  value: number | null;
  n: number;
  awaiting: number;
  incomplete: boolean;
}

export interface DashboardTrendResponse {
  metric: string;
  granularity: "day" | "week" | "month";
  points: DashboardTrendPoint[];
}

/** One figure on a role's home (GET /dashboard/home; backend app/services/role_home.py, FR7.11). `value` null means
 * it could not be computed, never zero. A rate carries its counts, and its 95% interval only when one is valid. */
export interface HomeItem {
  key: string;
  label: string;
  value: number | null;
  detail: string | null;
  link: string;
  tone: "neutral" | "attention";
  numerator?: number | null;
  denominator?: number | null;
  ci_lower?: number | null;
  ci_upper?: number | null;
}

export interface RoleHomeResponse {
  role: string;
  title: string;
  subtitle: string;
  today: string;
  items: HomeItem[];
}

/** A tile outside the caller's role is null, never zero (features/dashboard/roleScope.ts). */
export interface DashboardOperationsResponse {
  opu_sessions_today: number | null;
  ivf_batches_in_culture: number | null;
  embryos_pending_grading: number | null;
  transfers_scheduled_today: number | null;
  pregnancy_checks_due: number | null;
  predictions_pending_outcome: number | null;
  estimated_fields: string[];
}

export interface DashboardPipelineRow {
  stage: "opu" | "ivf" | "grading" | "transfer_scheduled" | "pending_pc";
  entity_id: number;
  label: string;
  date: string | null;
  detail: string | null;
}

export interface DashboardAlertItem {
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  metric_key: string;
  /** The page that answers it. */
  link?: string | null;
}

export interface DashboardAlertsResponse {
  alerts: DashboardAlertItem[];
}

export interface DashboardPerformanceRow {
  id: number;
  label: string;
  n_transfers: number;
  pregnancy_rate: number | null;
  insufficient_data: boolean;
}

export interface DashboardPerformanceResponse {
  dimension: "donor" | "sire" | "protocol";
  rows: DashboardPerformanceRow[];
}

export interface DashboardDataQualityRow {
  table: string;
  field: string;
  total: number;
  missing: number;
  missing_pct: number;
  stale: boolean;
}

export interface DashboardDataQualityResponse {
  rows: DashboardDataQualityRow[];
}

export interface DashboardHighRiskTransfer {
  transfer_id: number;
  et_number?: number | null;
  et_date: string | null;
  probability: number;
  risk_band: string | null;
  predicted_at: string;
}

export interface DashboardAISummaryResponse {
  pending_predictions_count: number;
  high_risk_total: number;
  high_risk_threshold: number;
  high_risk_transfers: DashboardHighRiskTransfer[];
}

// ── Research (comparative outcome analyses) ──────────────

export interface RateCell {
  n: number;
  successes: number;
  rate_pct: number | null;
  ci_low_pct: number | null;
  ci_high_pct: number | null;
  insufficient_data: boolean;
}

export interface DonorSireCell extends RateCell {
  donor_id: number;
  donor_tag: string;
  sire_id: number;
  sire_name: string;
}

export interface DonorSireResponse {
  min_sample_size: number;
  donors: string[];
  sires: string[];
  cells: DonorSireCell[];
  overall: RateCell;
  note: string;
}

export interface ProtocolComparisonRow extends RateCell {
  protocol_id: number;
  protocol_name: string;
  is_baseline: boolean;
  /** Pooled comparison — ignores when each protocol was used. */
  diff_vs_baseline_pp: number | null;
  p_value: number | null;
  significant_at_05: boolean | null;
  /** Mantel-Haenszel difference, stratified by month. */
  adjusted_diff_pp: number | null;
  adjusted_p_value: number | null;
  adjusted_significant_at_05: boolean | null;
  strata_compared: number;
  time_overlap_pct: number | null;
  confounded: boolean;
  confound_reason: string | null;
}

export interface PeriodRate extends RateCell {
  period: string;
}

export interface ProtocolComparisonResponse {
  min_sample_size: number;
  baseline_protocol: string | null;
  rows: ProtocolComparisonRow[];
  confounding_detected: boolean;
  warning: string | null;
  period_rates: PeriodRate[];
  note: string;
}

export interface FactorLevel extends RateCell {
  label: string;
}

export interface OutcomeFactor {
  key: string;
  label: string;
  levels: FactorLevel[];
  available: boolean;
  unavailable_reason: string | null;
}

export interface OutcomeFactorsResponse {
  min_sample_size: number;
  factors: OutcomeFactor[];
  overall: RateCell;
}

// ── Change attribution ───────────────────────────────────

export interface GroupContribution {
  label: string;
  share_before: number;
  share_after: number;
  rate_before_pct: number | null;
  rate_after_pct: number | null;
  n_before: number;
  n_after: number;
  /** Contribution from this group's share of the population changing. */
  mix_pp: number;
  /** Contribution from this group's own rate changing. */
  rate_pp: number;
  only_in: string | null;
}

export interface Decomposition {
  dimension: string;
  mix_pp: number;
  rate_pp: number;
  mix_share: number;
  verdict: string;
  groups: GroupContribution[];
}

export interface ChangePoint {
  period: string;
  n_before: number;
  n_after: number;
  rate_before_pct: number;
  rate_after_pct: number;
  delta_pp: number;
  z_score: number;
  permutation_p: number;
  decompositions: Decomposition[];
  summary: string;
}

export interface AttributionResponse {
  change_point: ChangePoint | null;
  /** SRS FR7.19 (Phase 7e): every significant shift. */
  shifts?: ChangePoint[];
  series: PeriodRate[];
  dimensions_tested: string[];
  note: string;
}

// ── Vet / ET workflow ────────────────────────────────────

export type Eligibility = "Excellent" | "Acceptable" | "Not Recommended";
export type Quality = "Good" | "Fair" | "Poor";
export type CheckResult = "Pregnant" | "Open" | "Recheck" | "Lost";
/** SRS FR4.23 (migration 033). */
export type CheckMethod = "Ultrasound" | "Rectal Palpation" | "Blood Test (PAG)" | "Blood Test (P4)";
export type CalvingOutcome = "Live Birth" | "Stillbirth" | "Abortion";
export type StepState = "Done" | "Overdue" | "Due today" | "Upcoming";

export interface RecipientEvaluation {
  evaluation_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  recipient_id: number;
  recipient_tag: string | null;
  evaluation_date: string;
  technician_id: number | null;
  technician_name: string | null;
  cl_present: boolean | null;
  cl_side: "Left" | "Right" | null;
  cl_diameter_mm: string | number | null;
  cl_quality: Quality | null;
  follicle_count: number | null;
  largest_follicle_mm: string | number | null;
  uterine_tone: Quality | null;
  progesterone_ng_ml: string | number | null;
  body_condition_score: string | number | null;
  eligibility: Eligibility | null;
  notes: string | null;
  transfer_id: number | null;
}

export interface PregnancyCheck {
  check_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  transfer_id: number;
  check_date: string;
  days_post_transfer: number | null;
  result: CheckResult;
  method: CheckMethod | null;
  technician_name: string | null;
  /** Check dated before its own transfer, or improbably long after it. */
  implausible_offset: boolean;
  notes: string | null;
}

export interface CalvingRecord {
  calving_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  transfer_id: number;
  /** Null when the register gives no date (migration 022); no date is ever estimated. */
  calving_date: string | null;
  date_basis?: "recorded" | "not_recorded";
  /** The register's words, e.g. "Abort 152 days". */
  recorded_as?: string | null;
  outcome: CalvingOutcome;
  calf_sex: "Male" | "Female" | "Unknown" | null;
  calf_weight_kg: string | number | null;
  gestation_days: number | null;
  assisted: boolean | null;
  notes: string | null;
  /** SRS FR4.26 (migration 049): 1 single, 2 twins, null when not recorded; the second calf only for twins. */
  calf_count?: 1 | 2 | null;
  second_calf_sex?: "Male" | "Female" | "Unknown" | null;
  second_calf_outcome?: "Live Birth" | "Stillbirth" | null;
  second_calf_weight_kg?: string | number | null;
}

export interface TransferOutcomeChain {
  transfer_id: number;
  et_number?: number | null;
  et_date: string | null;
  recipient_tag: string | null;
  checks: PregnancyCheck[];
  calving: CalvingRecord | null;
  current_status: string;
}

export interface RetentionStage {
  label: string;
  n: number;
  pregnant: number;
  rate_pct: number | null;
  retained_from_previous_pct: number | null;
}

export interface RetentionResponse {
  stages: RetentionStage[];
  live_birth_tracked: boolean;
  live_birth: RetentionStage | null;
  note: string;
}

export interface ProtocolStep {
  step_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  protocol_id: number;
  /** Days from the enrollment start, zero-based: 0 is the start date. */
  day_offset: number;
  step_name: string;
  drug_name: string | null;
  dosage: string | null;
  route: string | null;
  is_transfer_day: boolean;
  notes: string | null;
}

export interface ScheduledStep {
  step_id: number;
  day_offset: number;
  step_name: string;
  drug_name: string | null;
  dosage: string | null;
  route: string | null;
  is_transfer_day: boolean;
  due_date: string;
  state: StepState;
  completed_on: string | null;
  days_from_today: number;
}

export interface EnrollmentSchedule {
  enrollment_id: number;
  recipient_id: number;
  recipient_tag: string | null;
  protocol_id: number;
  protocol_name: string | null;
  start_date: string;
  status: string;
  transfer_id: number | null;
  steps: ScheduledStep[];
  /** False when the protocol has no step template defined yet. */
  has_schedule: boolean;
  next_step: ScheduledStep | null;
  overdue_count: number;
  completed_count: number;
  total_steps: number;
  transfer_due_date: string | null;
  current_stage: string;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  /** How the cycle ended (FR4.29, migration 035): Transferred, Inseminated, Not transferred or Cancelled; null while Active. */
  outcome?: string | null;
  outcome_reason?: string | null;
  ended_on?: string | null;
}

export interface BoardCount {
  key: string;
  label: string;
  count: number;
  is_estimated: boolean;
  /** What was actually counted, so the number can be checked. */
  basis: string;
}

export interface VetBoardResponse {
  as_of: string;
  counts: BoardCount[];
  protocols_without_steps: string[];
  note: string;
}

// ── Laboratory workflow ──────────────────────────────────

export type EmbryoStatus =
  | "In Culture"
  | "Transferable"
  | "Frozen"
  /** Set only by the thaw record (SRS FR3.20, migration 029); never frozen again. */
  | "Thawed"
  | "Assigned"
  | "Transferred"
  | "Discarded"
  /** Set only by its release (SRS FR3.15, migration 050): to a client or sold; final, not discarded. */
  | "Released";

export const EMBRYO_STATUSES: EmbryoStatus[] = [
  "In Culture",
  "Transferable",
  "Frozen",
  "Thawed",
  "Assigned",
  "Transferred",
  "Discarded",
  "Released",
];

export interface LabCount {
  key: string;
  label: string;
  count: number;
  is_estimated: boolean;
  basis: string;
}

export interface WorkflowStage {
  label: string;
  /** Null when the backing column is entirely unrecorded — not a zero. */
  count: number | null;
  unavailable_reason: string | null;
}

export interface LabBoardResponse {
  as_of: string;
  counts: LabCount[];
  workflow: WorkflowStage[];
  note: string;
}

export interface InventoryRow {
  embryo_id: number;
  donor_tag: string | null;
  sire_name: string | null;
  opu_date: string | null;
  stage: number | null;
  grade: number | null;
  fresh_or_frozen: string | null;
  cane_number: string | null;
  freezing_date: string | null;
  status: string | null;
  transfer_id: number | null;
  observation_count: number;
  /** The bank (migration 029): where it is, "location not recorded" for a frozen embryo without a place (FR3.23). */
  storage_location?: string | null;
  /** A client, or "the programme"; null for a fresh embryo. */
  owner?: string | null;
  storage_end_date?: string | null;
}

export interface InventoryResponse {
  rows: InventoryRow[];
  total: number;
  page: number;
  page_size: number;
  summary: { status: string | null; count: number }[];
  note: string;
}

export interface EmbryoObservation {
  observation_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  embryo_id: number;
  observation_date: string;
  day_number: number;
  stage: number | null;
  grade: number | null;
  stage_label: string | null;
  morphology: string | null;
  is_arrested: boolean | null;
  cell_count: number | null;
  expansion_diameter_um: string | number | null;
  embryologist_name: string | null;
  notes: string | null;
  /** Timing that cannot be right (SRS FR3.14), worded by the server: flagged, never refused. */
  timing_flags?: string[];
}

export interface EmbryoTimeline {
  embryo_id: number;
  donor_tag: string | null;
  sire_name: string | null;
  status: string | null;
  final_stage: number | null;
  final_grade: number | null;
  fresh_or_frozen: string | null;
  observations: EmbryoObservation[];
  transfer_id: number | null;
  note: string;
}

export interface IVMBatch {
  ivm_batch_id: number;
  /** Sent back as ?version= when saving (SRS REL-8). */
  version?: number | null;
  opu_id: number;
  ivm_date: string | null;
  medium: string | null;
  medium_lot: string | null;
  laboratory_id?: number | null;
  incubation_hours: string | number | null;
  temperature_c: string | number | null;
  co2_percent: string | number | null;
  o2_percent: string | number | null;
  oocytes_in: number | null;
  mature_oocytes_out: number | null;
  embryologist_name: string | null;
  /** Null when either count is missing — a rate without its denominator. */
  maturation_rate_pct: number | null;
  notes: string | null;
  /** Timing that cannot be right (SRS FR3.14), worded by the server: flagged, never refused. */
  timing_flags?: string[];
}

export interface OocyteGradeSummary {
  opu_id: number;
  donor_tag: string | null;
  opu_date: string;
  oocytes_recovered: number | null;
  grade_a_oocytes: number | null;
  grade_b_oocytes: number | null;
  grade_c_oocytes: number | null;
  degenerated_oocytes: number | null;
  graded_total: number;
  ungraded: number | null;
  ivm_batches: IVMBatch[];
}

// ── Real model performance ───────────────────────────────

export interface ModelMetricSet {
  model_key: string;
  display_name: string;
  roc_auc: number | null;
  pr_auc: number | null;
  brier_score: number | null;
  accuracy: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  confusion_matrix: Record<string, number> | null;
  /** A caveat the artifact recorded, e.g. that TabPFN was never installed. */
  note: string | null;
}

export interface ModelPerformanceResponse {
  available: boolean;
  model_version: string | null;
  trained_at: string | null;
  best_model: string | null;
  models: ModelMetricSet[];
  n_features: number | null;
  split: Record<string, unknown> | null;
  shap_top_features: [string, number][] | null;
  discrimination_vs_chance_pct: number | null;
  is_better_than_chance: boolean | null;
  interpretation: string;
  unavailable_reason: string | null;
  /** The sentence every estimate of this model carries (backend app/services/model_verdict.py, SRS AIG-8). */
  experimental?: boolean | null;
  statement?: string | null;
  band_note?: string | null;
}

export interface ExportDataset {
  key: string;
  description: string;
}


// ── Administration ────────────────────────────────────────────────────────

export interface AdminUser {
  user_id: number;
  /** Sent back as ?version= when saving (SRS REL-8; Phase 4f, migration 048). */
  version?: number;
  username: string;
  role: string | null;
  full_name: string | null;
  email: string | null;
  active: boolean;
  organization_id: number | null;
  created_at: string | null;
  last_login: string | null;
  /** "pending" or "rejected" for a self sign-up awaiting, or refused, an admin's approval. */
  approval_status: "approved" | "pending" | "rejected";
  /** Set while a sign-in lock runs after repeated failures (SRS FR1.6). */
  locked_until?: string | null;
  /** True after an administrator's reset, until the user sets a new password (FR1.10). */
  must_change_password?: boolean;
  /** SRS FR2.26 (migration 046): an administrator lets this member of staff import files. */
  data_manager?: boolean;
  /** What a prospective client gave at sign-up, for the approval queue (SRS FR1.12, migration 030). */
  phone?: string | null;
  business_name?: string | null;
  signup_reason?: string | null;
  /** SRS FR1.18 (migration 045): the administrator's note on approving or refusing the sign-up. */
  approval_note?: string | null;
}

/** A role plus what it actually grants, served from the same tuples the API
 *  enforces — so the picker cannot drift from the real permissions. */
export interface RoleDescriptor {
  role: string;
  label: string;
  description: string;
  can_write_lab: boolean;
  can_write_et: boolean;
  can_run_predictions: boolean;
  is_admin: boolean;
}

export interface Laboratory {
  laboratory_id: number;
  /** SRS FR2.33 (migration 046): keeps animals, so it is in the farms register (every Farm is). */
  is_farm?: boolean;
  /** SRS FR2.33, FR2.51 (Phase 4c): the client a farm belongs to, where known. */
  client_id?: number | null;
  /** Sent back as ?version= when saving (SRS REL-8, migration 028). */
  version?: number;
  organization_id: number;
  name: string;
  code: string | null;
  site_type: string | null;
  address: string | null;
  city: string | null;
  country: string | null;
  contact_name: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  active: boolean;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** How many records point at a site. Shown before deactivating one. */
/** GET /lab/donors/{id}/summary — counts with their denominators, no composite score. */
export interface DonorSummary {
  donor_id: number;
  tag_id: string;
  breed: string | null;
  age_years: number | null;
  parity: number | null;
  reproductive_status: string | null;
  opu_sessions: number;
  oocytes_recovered_total: number | null;
  oocytes_recovered_sessions_with_data: number;
  mean_oocytes_per_session: number | null;
  embryos: number;
  transfers: number;
  transfers_with_outcome: number;
  pregnancies: number;
  /** Withheld (null) below 5 resolved transfers. */
  pregnancy_rate_pct: number | null;
  note: string;
}

export interface LaboratoryUsage {
  laboratory_id: number;
  name: string;
  transfers: number;
  opu_sessions: number;
  recipients: number;
  inseminations: number;
}
