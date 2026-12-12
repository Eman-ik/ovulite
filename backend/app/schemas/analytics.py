"""Pydantic schemas for Analytics API (Phase 5)."""

from pydantic import BaseModel


# ── KPIs ─────────────────────────────────────────────────

class DateRange(BaseModel):
    first: str | None = None
    last: str | None = None
    span_months: int = 0


class EntityCounts(BaseModel):
    donors: int = 0
    recipients: int = 0
    technicians: int = 0
    protocols: int = 0
    sires: int = 0


class FreshFrozenStats(BaseModel):
    n: int
    pregnant: int
    rate: float | None = None


class KPIResponse(BaseModel):
    total_transfers: int
    with_outcome: int
    pregnant: int
    open: int
    pregnancy_rate: float | None
    # SRS FR7.23, FR4.20 (Phase 4e): the rate's name, and the transfers its denominator leaves out, each counted.
    rate_name: str = "PC1 pregnancy rate"
    recheck: int = 0
    awaiting: int = 0
    lost_to_follow_up: int = 0
    failed_transfer: int = 0  # DEC-186: embryo not deposited; left out like a recipient lost to follow-up
    # SRS FR7.1: embryos transferred / embryos available, from the embryo records (None when none was available).
    embryo_utilization: float | None
    unique_embryos: int | None
    embryos_available: int | None = None
    embryos_transferred: int | None = None
    date_range: DateRange
    entity_counts: EntityCounts
    fresh_vs_frozen: dict[str, FreshFrozenStats] = {}


class MonthlyTrend(BaseModel):
    """One month of transfers (SRS FR7.21, FR7.22). n_transfers counts every transfer; the rate is pregnant over
    n_with_result, and None when no transfer has a result yet. n_awaiting have no result and are left out of the rate.
    incomplete: results for some of the month's recent transfers may still come, so its figures may change."""

    month: str
    n_transfers: int
    n_with_result: int
    n_pregnant: int
    n_awaiting: int
    pregnancy_rate: float | None = None
    avg_cl: float | None = None
    incomplete: bool = False


class FunnelStage(BaseModel):
    stage: str
    count: int
    rate_from_previous: float | None = None


class FunnelCoverage(BaseModel):
    """An item recorded with a transfer, which is not a funnel stage: how many of the transfers record it."""

    label: str
    count: int
    total: int


class FunnelResponse(BaseModel):
    stages: list[FunnelStage]
    coverage: list[FunnelCoverage] = []


# ── Protocol Analysis ────────────────────────────────────

class ProtocolRate(BaseModel):
    protocol_name: str
    n_transfers: int
    n_pregnant: int
    pregnancy_rate: float
    ci_lower: float
    ci_upper: float


class ProtocolRatesResponse(BaseModel):
    protocols: list[ProtocolRate]
    total: int


class ProtocolRegression(BaseModel):
    coefficients: dict[str, float] = {}
    odds_ratios: dict[str, float] = {}
    intercept: float = 0.0
    n_samples: int = 0
    feature_names: list[str] = []
    protocol_classes: list[str] = []
    error: str | None = None


class FeatureImportance(BaseModel):
    mean: float
    std: float


class ProtocolImportance(BaseModel):
    feature_importances: dict[str, FeatureImportance] = {}
    protocol_total_importance: float = 0.0
    n_samples: int = 0
    error: str | None = None


# ── Donor Analysis ───────────────────────────────────────

class DonorStats(BaseModel):
    donor_tag: str
    breed: str | None = None
    n_transfers: int
    n_pregnant: int
    pregnancy_rate: float
    avg_cl: float | None = None
    first_date: str | None = None
    last_date: str | None = None
    active_months: int = 0


class DonorStatsResponse(BaseModel):
    donors: list[DonorStats]
    total: int


class DonorTrendPoint(BaseModel):
    """One month of a donor's transfers, counted as in MonthlyTrend."""

    month: str
    n_transfers: int
    n_with_result: int
    n_pregnant: int
    n_awaiting: int
    pregnancy_rate: float | None = None
    avg_cl: float | None = None
    incomplete: bool = False


class DonorTrendsResponse(BaseModel):
    trends: dict[str, list[DonorTrendPoint]]


class BreedStat(BaseModel):
    donor_breed: str
    n_transfers: int
    n_pregnant: int
    pregnancy_rate: float
    avg_cl: float | None = None


class BreedStatsResponse(BaseModel):
    breeds: list[BreedStat]
    total: int


# ── Biomarker Analysis ───────────────────────────────────

class BiomarkerBin(BaseModel):
    range: str
    n: int
    pregnancy_rate: float
    ci_lower: float | None = None
    ci_upper: float | None = None
    mean_value: float | None = None


class BiomarkerResult(BaseModel):
    biomarker: str | None = None
    bins: list[BiomarkerBin]
    optimal_range: BiomarkerBin | None = None
    optimal_bin: BiomarkerBin | None = None
    overall_rate: float | None = None
    total_records: int = 0
    error: str | None = None


class BiomarkersResponse(BaseModel):
    cl_measure: BiomarkerResult | None = None
    bc_score: BiomarkerResult | None = None
    heat_day: BiomarkerResult | None = None
