"""Pydantic schemas for Lab QC & Anomaly Detection API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class QCAlert(BaseModel):
    """A single QC alert."""
    alert_type: str = Field(..., description="Alert source: isolation_forest, ewma_violation, cusum_shift")
    entity_type: str = Field(..., description="What entity: technician_batch, system_metric")
    entity_id: str = Field(..., description="Entity identifier")
    severity: str = Field(..., description="info, warning, or critical")
    metric: str
    metric_value: float | None = None
    baseline_value: float | None = None
    description: str = ""
    period: str | None = None
    timestamp: str | None = None
    # Its lifecycle (SRS FR8.6, §3.12.10; migration 031): Open, Acknowledged or Resolved. Open alerts are not stored.
    fingerprint: str | None = None
    status: str = "Open"
    alert_id: int | None = None
    still_detected: bool | None = None  # False: acted on earlier, and the latest run no longer detects it
    assigned_to: str | None = None
    assigned_to_user_id: int | None = None
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    acknowledgement_note: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    resolution: str | None = None


class QCAlertAcknowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    fingerprint: str = Field(min_length=1, max_length=300)
    assigned_to_user_id: int | None = None
    note: str | None = Field(None, max_length=2000)


class QCAlertResolve(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution: str = Field(min_length=1, max_length=4000)


class QCAlertsResponse(BaseModel):
    """Response for GET /qc/anomalies."""
    alerts: list[QCAlert]
    total: int
    critical_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    open_count: int = 0
    acknowledged_count: int = 0
    resolved_count: int = 0


class EWMAPoint(BaseModel):
    """Single point on an EWMA chart."""
    value: float
    ewma: float
    target: float
    ucl: float
    lcl: float
    out_of_control: bool


class CUSUMPoint(BaseModel):
    """Single point on a CUSUM chart."""
    value: float
    cusum_pos: float
    cusum_neg: float
    threshold_pos: float
    threshold_neg: float
    shift_detected: bool
    shift_direction: str


class ControlChartData(BaseModel):
    """Data for a single metric's control charts."""
    metric: str
    periods: list[str]
    ewma: list[EWMAPoint]
    cusum: list[CUSUMPoint]
    alerts: list[QCAlert]
    # "ok" or "insufficient_history". Without this an empty chart reads as a
    # process in control, when in fact the chart could not be built: the
    # baseline a control chart tests against needs a run of periods this
    # dataset does not have.
    status: str = "ok"
    periods_available: int | None = None
    periods_required: int | None = None


class QCChartsResponse(BaseModel):
    """Response for GET /qc/charts."""
    charts: list[ControlChartData]
    metrics: list[str]


class TechnicianQCStats(BaseModel):
    """QC statistics for a single technician."""
    technician_name: str
    transfer_count: int
    pregnancy_rate: float | None
    avg_cl_measure: float | None
    std_cl_measure: float | None
    avg_embryo_grade: float | None
    avg_bc_score: float | None
    preg_rate_vs_mean: float | None


class FewCases(BaseModel):
    """SRS FR8.13: a group left out of the anomaly flags, with its number of transfers."""
    name: str
    cases: int


class TooFewCases(BaseModel):
    """SRS FR8.13, AT-50: groups with fewer than `minimum` transfers: listed as too few cases, never flagged."""
    minimum: int
    technicians: list[FewCases] = []
    protocols: list[FewCases] = []
    technician_months: list[FewCases] = []


class TechnicianStatsResponse(BaseModel):
    """Response for GET /qc/technicians."""
    technicians: list[TechnicianQCStats]
    total: int
    global_pregnancy_rate: float | None
    too_few_cases: list[FewCases] = []  # SRS FR8.13: technicians not assessed
    minimum_cases: int | None = None


class QCSummary(BaseModel):
    """QC pipeline summary."""
    total_records: int
    total_batches: int
    anomalous_batches: int
    anomaly_rate: float | None = None
    chart_alerts: int
    total_alerts: int
    technicians_analyzed: int
    protocols_analyzed: int
    months_analyzed: int
    # Pregnant ÷ (Pregnant + Open) over the records; null when none has a result.
    global_pregnancy_rate: float | None = None
    transfers_with_result: int | None = None
    # What the figures were computed from, in words, so the page can say it.
    data_source: str | None = None
    # SRS FR8.13 (Phase 4e): the groups too small to be flagged, listed.
    too_few_cases: TooFewCases | None = None
