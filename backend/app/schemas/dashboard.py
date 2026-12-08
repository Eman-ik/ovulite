"""Response schemas for the homepage dashboard endpoints (live-query, not cached)."""

from datetime import date
from datetime import date as Date
from typing import Literal, Optional

from pydantic import BaseModel


class SparklinePoint(BaseModel):
    bucket: str
    value: Optional[float] = None


class KpiItem(BaseModel):
    key: str
    label: str
    value: Optional[float] = None
    unit: str
    delta_pct: Optional[float] = None
    delta_direction: Optional[str] = None
    sparkline: list[SparklinePoint] = []
    comparison_label: str
    # The pregnancy rate's sample (SRS FR7.7, FR7.8, FR7.22): transfers with a result behind the rate, those awaiting
    # one, a line saying so, and whether the change from the previous period is clear (a two-proportion test at 5%).
    n: Optional[int] = None
    awaiting: Optional[int] = None
    detail: Optional[str] = None
    delta_clear: Optional[bool] = None


class DashboardScope(BaseModel):
    """What the dashboard counts under its filters and date window: the same records its KPIs and funnel are computed
    from, so the programme's counts, the pregnancy rate, the trends and the funnel agree (owner, 5 December)."""
    donors: int  # the donors of the OPU sessions counted (a pooled session counts each of its donors)
    recipients: int  # the recipients of the transfers counted
    opu_sessions: int
    ivf_batches: int
    embryos: int
    transfers: int
    pregnant: int  # first check
    not_pregnant: int
    with_result: int
    no_result: int  # transfers without a first-check result: awaiting, recheck or lost to follow-up


class KpiResponse(BaseModel):
    kpis: list[KpiItem]
    date_from: date
    date_to: date
    scope: Optional[DashboardScope] = None


class FunnelStage(BaseModel):
    name: str
    value: int
    conversion_pct_from_previous: Optional[float] = None
    conversion_pct_from_first: Optional[float] = None
    # True where the stage above it counts a different set of animals, so a
    # conversion percentage between the two would be meaningless. The embryos
    # banked inside a date window are not the embryos transferred inside it,
    # which is how the funnel used to report a 243% conversion.
    cohort_break: bool = False
    cohort_note: Optional[str] = None
    # When the share is taken over the records that hold both counts (IVF batches), the two counts it compares.
    paired_value: Optional[int] = None
    paired_previous: Optional[int] = None


class OmittedFunnelStage(BaseModel):
    name: str
    reason: str


class FunnelResponse(BaseModel):
    stages: list[FunnelStage]
    omitted_stages: list[OmittedFunnelStage]


class TrendPoint(BaseModel):
    """One period of a trend (SRS FR7.21, FR7.22). n counts the records in the rate; value is None when there are none.
    awaiting: records of the period without their outcome yet, left out of the rate. incomplete: some of them are
    recent enough that their outcome may still come, so the period's figure may change."""

    bucket_label: str
    value: Optional[float] = None
    n: int
    awaiting: int = 0
    incomplete: bool = False


class TrendResponse(BaseModel):
    metric: str
    granularity: str
    points: list[TrendPoint]


class OperationsResponse(BaseModel):
    # None when the tile is outside the caller's role (app/api/dashboard.py DASHBOARD_SCOPE), never a zero.
    opu_sessions_today: Optional[int] = None
    ivf_batches_in_culture: Optional[int] = None
    embryos_pending_grading: Optional[int] = None
    transfers_scheduled_today: Optional[int] = None
    pregnancy_checks_due: Optional[int] = None
    predictions_pending_outcome: Optional[int] = None
    estimated_fields: list[str]


class HomeItem(BaseModel):
    """One figure on a role's home (SRS FR7.11, DEC-107 step 12; app/services/role_home.py). ``value`` is None when it
    could not be computed, never a zero; a rate carries its counts, and its 95% interval when one is valid."""
    key: str
    label: str
    value: Optional[int] = None
    detail: Optional[str] = None
    link: str
    tone: Literal["neutral", "attention"] = "neutral"
    numerator: Optional[int] = None
    denominator: Optional[int] = None
    ci_lower: Optional[float] = None
    ci_upper: Optional[float] = None


class RoleHomeResponse(BaseModel):
    role: str
    title: str
    subtitle: str
    today: date
    items: list[HomeItem]


class PipelineRow(BaseModel):
    stage: str
    entity_id: int
    label: str
    # Named Date in the import: a field called `date` would otherwise shadow the type here.
    date: Optional[Date] = None
    detail: Optional[str] = None


class AlertItem(BaseModel):
    severity: str
    title: str
    detail: str
    metric_key: str
    link: Optional[str] = None  # the page that answers it


class AlertsResponse(BaseModel):
    alerts: list[AlertItem]


class PerformanceRow(BaseModel):
    id: int
    label: str
    n_transfers: int
    pregnancy_rate: Optional[float] = None
    insufficient_data: bool = False
    # The rate's own sample (owner, 9 December; DEC-170): transfers with a first-check result (Pregnant or Open) and the
    # pregnant among them. A bar's interval is drawn from these, never from every transfer (awaiting ones have no result).
    n_with_result: int = 0
    pregnant: int = 0


class PerformanceResponse(BaseModel):
    dimension: str
    rows: list[PerformanceRow]
    # The yardstick the bars are coloured against: the programme's PC1 rate under the same filters and window, over every
    # transfer with a result, not only the bars shown (owner, 9 December; DEC-170). None when nothing has a result.
    programme_rate: Optional[float] = None
    programme_with_result: int = 0
    programme_pregnant: int = 0


class DataQualityRow(BaseModel):
    table: str
    field: str
    total: int
    missing: int
    missing_pct: float
    stale: bool


class DataQualityResponse(BaseModel):
    rows: list[DataQualityRow]


class HighRiskTransfer(BaseModel):
    transfer_id: int
    # The register's ET number; transfer_id is the database key and differs for imported records.
    et_number: Optional[int] = None
    et_date: Optional[date] = None
    probability: float
    risk_band: Optional[str] = None
    predicted_at: str


class AISummaryResponse(BaseModel):
    pending_predictions_count: int
    # Every high-risk transfer without a pregnancy check, not just the rows listed.
    high_risk_total: int
    # Probability at or above which a prediction is banded High (ml/config.py).
    high_risk_threshold: float
    high_risk_transfers: list[HighRiskTransfer]


class LabeledOption(BaseModel):
    id: int
    label: str


class DashboardFilterOptions(BaseModel):
    donors: list[LabeledOption]
    sires: list[LabeledOption]
    technicians: list[LabeledOption]
    protocols: list[LabeledOption]
    breeds: list[str]
    farm_locations: list[str]
    fresh_or_frozen: list[str]


# --- Programme charts (GET /dashboard/charts) -------------------------------
# Rates are fractions (0-1), not percentages. A rate is None when the group has
# no transfers with a recorded outcome. Every rate uses n_with_outcome as its
# denominator; n_transfers counts all transfers in the group.


class GalleryGroup(BaseModel):
    n_with_outcome: int
    pregnant: int
    rate: Optional[float] = None


class GalleryKpis(BaseModel):
    pregnant: int
    open: int
    with_outcome: int
    total_transfers: int
    fresh_vs_frozen: dict[str, GalleryGroup]


class GalleryTrendRow(BaseModel):
    """One month: every transfer, those with a first-check result, the pregnant ones (SRS FR7.22: the rest await a
    result and are left out of the rate). incomplete: a recent transfer may still get its result."""

    month: str
    n_transfers: int
    n_with_outcome: int
    n_pregnant: int
    pregnancy_rate: Optional[float] = None
    incomplete: bool = False


class GalleryProtocolRow(BaseModel):
    protocol_id: Optional[int] = None
    protocol_name: str
    n_transfers: int
    n_with_outcome: int
    n_pregnant: int
    pregnancy_rate: Optional[float] = None
    ci_lower: Optional[float] = None
    ci_upper: Optional[float] = None


class GalleryBreedRow(BaseModel):
    donor_breed: str
    n_transfers: int
    n_with_outcome: int
    n_pregnant: int
    pregnancy_rate: Optional[float] = None


class GalleryDonorRow(BaseModel):
    donor_id: Optional[int] = None
    donor_tag: str
    breed: Optional[str] = None
    n_transfers: int
    n_with_outcome: int
    n_pregnant: int
    pregnancy_rate: Optional[float] = None


class GalleryBinRow(BaseModel):
    range: str
    n_transfers: int
    n_with_outcome: int
    n_pregnant: int
    pregnancy_rate: Optional[float] = None
    ci_lower: Optional[float] = None
    ci_upper: Optional[float] = None


class ChartsResponse(BaseModel):
    start: Optional[Date] = None
    end: Optional[Date] = None
    kpis: GalleryKpis
    trends: list[GalleryTrendRow]
    protocols: list[GalleryProtocolRow]
    breeds: list[GalleryBreedRow]
    donors: list[GalleryDonorRow]
    bins: list[GalleryBinRow]
