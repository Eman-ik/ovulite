"""Homepage dashboard API — live-queried KPIs, funnel, operations, alerts.

This is deliberately independent of the M6 Analytics module (`/analytics/*`),
which serves pre-generated static JSON with no filter support. Every endpoint
here queries the database directly so the homepage filter bar (date range,
farm, breed, donor, sire, embryologist, ET technician, protocol, fresh/frozen)
works live. Read-only calls into M4 (`ml.predict`) and M7 (`/qc/*`, called
directly by the frontend) are fine; this module does not modify either.

Every query is scoped by `current_user.organization_id`. Numbers that have no
underlying data are returned as `None`/empty, never fabricated as 0 or NaN.
"""

import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from app.services.worklist import FIRST_CHECK_FROM, FIRST_CHECK_UNTIL
from app.services.record_dates import EARLIEST_RECORD_DATE
from app.services.trend_periods import LAB_RESULTS_ARRIVE_WITHIN_DAYS, PC1_RESULTS_ARRIVE_WITHIN_DAYS, still_arriving
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.services.pregnancy_results import normalize_pregnancy_result as _clean_pregnancy_result
from app.services.transfer_labels import et_label
from app.services import outcome_counts
from app.auth.dependencies import (
    ADMIN_ROLES,
    ANALYTICS_ROLES,
    canonical_role,
    get_current_user,
    names_hidden,
    require_role,
)
from app.database import get_db
from app.models.audit_event import AUTH_ACCOUNT_LOCKED, AuditEvent
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.prediction import Prediction
from app.models.protocol import Protocol
from app.models.sire import Sire
from app.models.technician import Technician
from app.models.user import User
from app.services import embryo_codes
from app.schemas.common import PaginatedResponse
from app.schemas.dashboard import (
    ChartsResponse,
    GalleryBinRow,
    GalleryBreedRow,
    GalleryDonorRow,
    GalleryGroup,
    GalleryKpis,
    GalleryProtocolRow,
    GalleryTrendRow,
    AISummaryResponse,
    AlertItem,
    AlertsResponse,
    DashboardFilterOptions,
    DataQualityResponse,
    DashboardScope,
    DataQualityRow,
    FunnelResponse,
    FunnelStage,
    HighRiskTransfer,
    KpiItem,
    KpiResponse,
    LabeledOption,
    OperationsResponse,
    RoleHomeResponse,
    PerformanceResponse,
    PerformanceRow,
    PipelineRow,
    SparklinePoint,
    TrendPoint,
    TrendResponse,
)

# Allow `import ml.predict` the same way predictions.py / qc.py already do.
_project_root = str(Path(__file__).resolve().parent.parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

router = APIRouter()

# ─────────────────────────────────────────────────
# What each role's homepage shows (SRS FR7.11): an overview for administrators, the lab for embryologists, recipients
# and transfers for veterinarians, analysis for researchers. Enforced here, so calling the API directly gives the same
# view as the screen. None means everything; an empty set means none of it.
#
# Comparisons by donor, sire, protocol or technician are programme analytics, for administrators and researchers
# only (DEC-08, DEC-24). Viewers never reach this router (app/main.py). The screen's own table
# is buildRoleConfig() in frontend/src/features/dashboard/DashboardPage.tsx; keep the two in step.
# ─────────────────────────────────────────────────
_NONE: frozenset = frozenset()
DASHBOARD_SCOPE: dict[str, dict[str, Optional[frozenset]]] = {
    "admin": {"kpis": None, "funnel": None, "operations": None, "pipeline": None,
              "performance": None, "trends": None, "alerts": None},
    "embryologist": {
        "kpis": frozenset({"oocytes_recovered", "maturation_rate", "cleavage_rate", "blastocyst_rate"}),
        "funnel": frozenset({"Oocytes Recovered", "Mature Oocytes", "Cleaved Embryos", "Blastocysts"}),
        "operations": frozenset({"opu_sessions_today", "ivf_batches_in_culture", "embryos_pending_grading"}),
        "pipeline": frozenset({"opu", "ivf", "grading"}),
        "performance": _NONE,
        "trends": frozenset({"cleavage_rate", "blastocyst_rate", "maturation_rate"}),
        "alerts": frozenset({"blastocyst_rate", "predictions_pending_outcome"}),
    },
    "veterinarian": {
        "kpis": frozenset({"transferable_embryos", "transfers_completed", "pregnancy_rate"}),
        "funnel": frozenset({"Transferable Embryos", "Transfers", "Pregnancies", "Ongoing Pregnancies"}),
        "operations": frozenset({"transfers_scheduled_today", "pregnancy_checks_due", "predictions_pending_outcome"}),
        "pipeline": frozenset({"transfer_scheduled", "pending_pc"}),
        "performance": _NONE,
        "trends": frozenset({"pregnancy_rate"}),
        "alerts": frozenset({"pregnancy_rate", "pregnancy_checks_due"}),
    },
    "researcher": {
        "kpis": frozenset({"oocytes_recovered", "blastocyst_rate", "transferable_embryos", "transfers_completed",
                           "pregnancy_rate"}),
        "funnel": None, "operations": _NONE, "pipeline": _NONE,
        "performance": None, "trends": None, "alerts": frozenset({"pregnancy_rate", "blastocyst_rate"}),
    },
}


def _scope(user: User, section: str) -> Optional[frozenset]:
    """The allowed items of one section for this user. A role not in the table gets nothing."""
    role = canonical_role(user.role)
    return DASHBOARD_SCOPE.get(role, {}).get(section, _NONE)


def _visible(user: User, section: str, item: str) -> bool:
    allowed = _scope(user, section)
    return allowed is None or item in allowed


def _require_section(user: User, section: str) -> None:
    allowed = _scope(user, section)
    if allowed is not None and not allowed:
        raise HTTPException(status_code=403, detail="This part of the dashboard is not part of your role's view.")


def _require_item(user: User, section: str, item: str) -> None:
    if not _visible(user, section, item):
        raise HTTPException(status_code=403, detail="This part of the dashboard is not part of your role's view.")

TRANSFERABLE_GRADES = (1, 2, 3)

# A pregnancy rate's denominator is transfers with a result, Pregnant or Open (not pregnant). Recheck means the
# result is not known yet; counting it would score every pending case as not pregnant.
RESULTS = ("Pregnant", "Open")

# With no dates chosen, the dashboards count the whole programme: from its first record to its latest real transfer
# (owner, 8 December 2026; DEC-170). It used to be the last 90 days, which the pregnancy estimate page then showed as
# the programme's observed rate (on the demo 60.5% from 301 results, where the whole programme was 44.8% from 2,346).
NOTHING_EARLIER = "all records; nothing earlier to compare with"


# --------------------------------------------------------------------------
# Filters
# --------------------------------------------------------------------------

@dataclass
class DashboardFilterValues:
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    farm_location: Optional[str] = None
    breed: Optional[str] = None
    donor_id: Optional[int] = None
    sire_id: Optional[int] = None
    embryologist_id: Optional[int] = None
    technician_id: Optional[int] = None
    protocol_id: Optional[int] = None
    fresh_or_frozen: Optional[str] = None


def get_dashboard_filters(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    farm_location: Optional[str] = Query(None),
    breed: Optional[str] = Query(None),
    donor_id: Optional[int] = Query(None),
    sire_id: Optional[int] = Query(None),
    embryologist_id: Optional[int] = Query(None),
    technician_id: Optional[int] = Query(None),
    protocol_id: Optional[int] = Query(None),
    fresh_or_frozen: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
) -> DashboardFilterValues:
    # SRS FR7.27: filtering by a technician or embryologist shows that person's rates, so only administrators may.
    if (technician_id is not None or embryologist_id is not None) and current_user.role not in ADMIN_ROLES:
        raise HTTPException(403, "Only administrators filter results by staff member (SRS FR7.27, DEC-146).")
    if farm_location is not None and names_hidden(current_user):
        raise HTTPException(403, "Results are not filtered by farm in the researcher's view (DEC-146).")
    return DashboardFilterValues(
        date_from=date_from, date_to=date_to, farm_location=farm_location, breed=breed,
        donor_id=donor_id, sire_id=sire_id, embryologist_id=embryologist_id,
        technician_id=technician_id, protocol_id=protocol_id, fresh_or_frozen=fresh_or_frozen,
    )


def _latest_activity_date(db: Session, org_id: int) -> date:
    """Anchor for the default date range: the most recent ET transfer date on or before today, falling back to
    today's date if the organization has no transfers yet.

    SRS FR7.28 as the owner decided (DEC-87): a record dated in the future never moves the window (QA 1 November:
    one 2031 transfer hid every real record, audit F-03). The window still ends at the latest real record rather
    than at today, or the homepage would look empty whenever the latest activity is months old (true for the
    imported data, which ends in May 2026).
    """
    latest = db.query(ETTransfer.et_date).filter(
        ETTransfer.organization_id == org_id, ETTransfer.et_date <= date.today()
    ).order_by(ETTransfer.et_date.desc()).first()
    return latest[0] if latest else date.today()


def _first_activity_date(db: Session, org_id: int, until: date) -> Optional[date]:
    """Start of the default date range: the earliest transfer, OPU session or IVF batch on record (from 1 January
    2000, not after the range's end), so that with no dates chosen the dashboards count the whole programme (DEC-170).
    None when the organization has none of them yet."""
    firsts = [
        db.query(func.min(column)).filter(model.organization_id == org_id, column >= EARLIEST_RECORD_DATE,
                                          column <= until).scalar()
        for model, column in ((ETTransfer, ETTransfer.et_date), (OPUSession, OPUSession.opu_date),
                              (IVFBatch, IVFBatch.ivf_date))
    ]
    firsts = [d for d in firsts if d is not None]
    return min(firsts) if firsts else None


def _dashboard_window(db: Session, org_id: int, filters: DashboardFilterValues) -> tuple[date, date]:
    """The chosen dates, or with none chosen the whole programme up to its latest real transfer (DEC-170)."""
    if filters.date_from is not None or filters.date_to is not None:
        return resolve_date_range(filters.date_from, filters.date_to)
    end = _latest_activity_date(db, org_id)
    return resolve_date_range(None, None, anchor=end, first=_first_activity_date(db, org_id, end))


def resolve_date_range(
    date_from: Optional[date], date_to: Optional[date], anchor: Optional[date] = None, first: Optional[date] = None
) -> tuple[date, date]:
    if (date_from is None) != (date_to is None):
        raise HTTPException(400, "date_from and date_to must be provided together")
    if date_from is None:
        end = anchor or date.today()
        start = first if first is not None and first <= end else end
        return start, end
    if date_from > date_to:
        raise HTTPException(400, "date_from must be before date_to")
    # No record is older than 1 January 2000 (FR4.28), so an earlier start counts the same records. It is moved there so
    # that a half-typed year ("0002-01-02", sent by a date field) never reaches the date arithmetic below (2 December: a
    # 500, and the dashboard said it could not load).
    return max(date_from, EARLIEST_RECORD_DATE), max(date_to, EARLIEST_RECORD_DATE)


def previous_period(start: date, end: date) -> tuple[date, date]:
    length = (end - start).days + 1
    try:
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=length - 1)
    except OverflowError:  # a period reaching back past the first year has no earlier period to compare with
        return date.min, date.min
    return prev_start, prev_end


def bucket_granularity(start: date, end: date) -> str:
    days = (end - start).days + 1
    if days <= 31:
        return "day"
    if days <= 180:
        return "week"
    return "month"


def _bucket_of(d: date, granularity: str) -> str:
    if granularity == "day":
        return d.isoformat()
    if granularity == "week":
        iso_year, iso_week, _ = d.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return f"{d.year}-{d.month:02d}"


def _ordered_buckets(start: date, end: date, granularity: str) -> list[str]:
    buckets: list[str] = []
    seen: set[str] = set()
    cur = start
    while cur <= end:
        b = _bucket_of(cur, granularity)
        if b not in seen:
            seen.add(b)
            buckets.append(b)
        cur += timedelta(days=1)
    return buckets


def _apply_breed(query, donor_id_col, db: Session, org_id: int, breed: Optional[str]):
    if breed:
        subq = db.query(Donor.donor_id).filter(Donor.organization_id == org_id, Donor.breed == breed)
        query = query.filter(donor_id_col.in_(subq))
    return query


def _session_of(query, db: Session, org_id: int, donor_id: Optional[int], breed: Optional[str]):
    """OPU sessions of a donor or a breed, through every donor of the session: a pooled session counts for each of
    its donors (the owner's rule, DEC-94), and the figures built on it say so."""
    if donor_id:
        query = query.filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id == donor_id))
    if breed:
        subq = db.query(Donor.donor_id).filter(Donor.organization_id == org_id, Donor.breed == breed)
        query = query.filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id.in_(subq)))
    return query


# --------------------------------------------------------------------------
# Data fetchers — one per entity, shared by every endpoint below
# --------------------------------------------------------------------------

def _fetch_opu(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> list[OPUSession]:
    q = db.query(OPUSession).options(joinedload(OPUSession.donor), selectinload(OPUSession.donor_links)).filter(
        OPUSession.organization_id == org_id,
        OPUSession.opu_date >= start,
        OPUSession.opu_date <= end,
    )
    if f.farm_location:
        q = q.filter(OPUSession.farm_location == f.farm_location)
    if f.embryologist_id:
        q = q.filter(OPUSession.technician_id == f.embryologist_id)
    q = _session_of(q, db, org_id, f.donor_id, f.breed)
    return q.all()


def _fetch_ivf(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> list[IVFBatch]:
    q = db.query(IVFBatch).join(OPUSession, IVFBatch.opu_id == OPUSession.opu_id).filter(
        IVFBatch.organization_id == org_id,
        IVFBatch.ivf_date.isnot(None),
        IVFBatch.ivf_date >= start,
        IVFBatch.ivf_date <= end,
    )
    if f.farm_location:
        q = q.filter(OPUSession.farm_location == f.farm_location)
    if f.sire_id:
        q = q.filter(IVFBatch.sire_id == f.sire_id)
    if f.embryologist_id:
        q = q.filter(IVFBatch.embryologist_id == f.embryologist_id)
    q = _session_of(q, db, org_id, f.donor_id, f.breed)
    return q.all()


def _fetch_embryos(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> list[Embryo]:
    q = db.query(Embryo).options(joinedload(Embryo.donor)).filter(
        Embryo.organization_id == org_id,
        Embryo.opu_date.isnot(None),
        Embryo.opu_date >= start,
        Embryo.opu_date <= end,
    )
    # An embryo's farm and embryologist are its OPU session's and its IVF batch's, as the OPU and IVF counts take them;
    # an embryo with neither (brought in) is left out under those filters (Chapter 5, DEF-08: they were not applied).
    if f.farm_location:
        q = q.filter(Embryo.opu_id.in_(db.query(OPUSession.opu_id).filter(
            OPUSession.organization_id == org_id, OPUSession.farm_location == f.farm_location)))
    if f.embryologist_id:
        q = q.filter(Embryo.ivf_batch_id.in_(db.query(IVFBatch.ivf_batch_id).filter(
            IVFBatch.organization_id == org_id, IVFBatch.embryologist_id == f.embryologist_id)))
    if f.donor_id:
        q = q.filter(Embryo.donor_id == f.donor_id)
    if f.sire_id:
        q = q.filter(Embryo.sire_id == f.sire_id)
    if f.fresh_or_frozen:
        q = q.filter(Embryo.fresh_or_frozen == f.fresh_or_frozen)
    q = _apply_breed(q, Embryo.donor_id, db, org_id, f.breed)
    return q.all()


def _fetch_transfers(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> list[ETTransfer]:
    q = db.query(ETTransfer).options(
        joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
        joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
        joinedload(ETTransfer.protocol),
        joinedload(ETTransfer.technician),
    ).filter(
        ETTransfer.organization_id == org_id,
        ETTransfer.et_date >= start,
        ETTransfer.et_date <= end,
    )
    if f.farm_location:
        q = q.filter(ETTransfer.farm_location == f.farm_location)
    if f.technician_id:
        q = q.filter(ETTransfer.technician_id == f.technician_id)
    if f.protocol_id:
        q = q.filter(ETTransfer.protocol_id == f.protocol_id)
    if f.fresh_or_frozen:
        subq = db.query(Embryo.embryo_id).filter(
            Embryo.organization_id == org_id, Embryo.fresh_or_frozen == f.fresh_or_frozen
        )
        q = q.filter(ETTransfer.embryo_id.in_(subq))
    if f.donor_id or f.sire_id or f.breed:
        embryo_q = db.query(Embryo.embryo_id).filter(Embryo.organization_id == org_id)
        if f.donor_id:
            embryo_q = embryo_q.filter(Embryo.donor_id == f.donor_id)
        if f.sire_id:
            embryo_q = embryo_q.filter(Embryo.sire_id == f.sire_id)
        embryo_q = _apply_breed(embryo_q, Embryo.donor_id, db, org_id, f.breed)
        q = q.filter(ETTransfer.embryo_id.in_(embryo_q))
    return q.all()


# --------------------------------------------------------------------------
# Aggregation helpers
# --------------------------------------------------------------------------

def _sum_field(rows, field: str) -> Optional[float]:
    vals = [getattr(r, field) for r in rows if getattr(r, field) is not None]
    return float(sum(vals)) if vals else None


def _paired_sums(rows, num_field: str, den_field: str) -> tuple[Optional[float], Optional[float], int]:
    """Numerator and denominator summed over the rows that record both, and how many rows record only the
    denominator. SRS FR7.22: a count not recorded yet (a batch still in culture) awaits; it is not a zero."""
    num = den = 0.0
    used = awaiting = 0
    for r in rows:
        dv, nv = getattr(r, den_field), getattr(r, num_field)
        if dv is None:
            continue
        if nv is None:
            awaiting += 1
            continue
        num += float(nv)
        den += float(dv)
        used += 1
    return (num if used else None), (den if used else None), awaiting


def _paired_rate(rows, num_field: str, den_field: str) -> Optional[float]:
    num, den, _ = _paired_sums(rows, num_field, den_field)
    return _rate(num, den)


# SRS FR7.7: fewer than 20 transfers with a result is low evidence (Appendix F).
LOW_EVIDENCE_RESULTS = 20


def _clear_difference(k1: int, n1: int, k2: int, n2: int, z_crit: float = 1.96) -> Optional[bool]:
    """Whether two proportions differ clearly: a two-proportion z-test at the 5% level (SRS FR7.8)."""
    if not n1 or not n2:
        return None
    pooled = (k1 + k2) / (n1 + n2)
    if pooled in (0.0, 1.0):
        return False
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    return abs(k1 / n1 - k2 / n2) / se >= z_crit


def _rate(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if not numerator and numerator != 0:
        return None
    if not denominator:
        return None
    return round(float(numerator) / float(denominator) * 100, 1)


def _sum_sparkline(rows, date_field: str, value_field: str, start: date, end: date, granularity: str):
    buckets = _ordered_buckets(start, end, granularity)
    sums = {b: 0.0 for b in buckets}
    for r in rows:
        d = getattr(r, date_field)
        if d is None:
            continue
        b = _bucket_of(d, granularity)
        if b not in sums:
            continue
        v = getattr(r, value_field)
        if v is not None:
            sums[b] += float(v)
    return [{"bucket": b, "value": sums[b]} for b in buckets]


def _ratio_sum_sparkline(rows, date_field: str, num_field: str, den_field: str, start: date, end: date, granularity: str):
    buckets = _ordered_buckets(start, end, granularity)
    num = {b: 0.0 for b in buckets}
    den = {b: 0.0 for b in buckets}
    for r in rows:
        d = getattr(r, date_field)
        if d is None:
            continue
        b = _bucket_of(d, granularity)
        if b not in den:
            continue
        dv = getattr(r, den_field)
        nv = getattr(r, num_field)
        if dv is None or nv is None:  # not counted yet: awaiting, not zero (FR7.22)
            continue
        den[b] += float(dv)
        num[b] += float(nv)
    return [{"bucket": b, "value": (round(num[b] / den[b] * 100, 1) if den[b] else None)} for b in buckets]


def _pregnancy_rate_sparkline(transfers: list[ETTransfer], start: date, end: date, granularity: str):
    buckets = _ordered_buckets(start, end, granularity)
    num = {b: 0 for b in buckets}
    den = {b: 0 for b in buckets}
    for t in transfers:
        if t.et_date is None:
            continue
        b = _bucket_of(t.et_date, granularity)
        if b not in den:
            continue
        cleaned = _clean_pregnancy_result(t.pc1_result)
        if cleaned not in RESULTS:
            continue
        den[b] += 1
        if cleaned == "Pregnant":
            num[b] += 1
    return [{"bucket": b, "value": (round(num[b] / den[b] * 100, 1) if den[b] else None)} for b in buckets]


def _build_kpi(key, label, value, prev_value, unit, comparison_label, sparkline_raw) -> KpiItem:
    # For "percent" KPIs (rates), delta_pct is the percentage-POINT difference
    # (e.g. 34.5% -> 17.5% is a -17.0 point move), not a relative percent
    # change — a rate can't sensibly "increase by 97%". For "count" KPIs,
    # delta_pct is a relative percent change, since raw counts have no
    # natural point scale.
    delta_pct = None
    direction = None
    if value is not None and prev_value is not None:
        if unit == "percent":
            delta_pct = round(value - prev_value, 1)
            direction = "up" if delta_pct > 0.05 else "down" if delta_pct < -0.05 else "flat"
        elif prev_value != 0:
            delta_pct = round((value - prev_value) / abs(prev_value) * 100, 1)
            direction = "up" if delta_pct > 0.05 else "down" if delta_pct < -0.05 else "flat"
        elif value > 0:
            direction = "up"
    return KpiItem(
        key=key, label=label, value=value, unit=unit,
        delta_pct=delta_pct, delta_direction=direction,
        sparkline=[SparklinePoint(bucket=p["bucket"], value=p["value"]) for p in sparkline_raw],
        comparison_label=comparison_label,
    )


def _compute_operations(db: Session, org_id: int, f: DashboardFilterValues) -> dict:
    today = date.today()

    opu_today_q = db.query(OPUSession).filter(
        OPUSession.organization_id == org_id, OPUSession.opu_date == today,
    )
    if f.farm_location:
        opu_today_q = opu_today_q.filter(OPUSession.farm_location == f.farm_location)
    if f.embryologist_id:
        opu_today_q = opu_today_q.filter(OPUSession.technician_id == f.embryologist_id)

    culture_start = today - timedelta(days=7)
    ivf_culture_q = db.query(IVFBatch).join(OPUSession, IVFBatch.opu_id == OPUSession.opu_id).filter(
        IVFBatch.organization_id == org_id,
        IVFBatch.ivf_date.isnot(None),
        IVFBatch.ivf_date >= culture_start,
        IVFBatch.ivf_date <= today,
        IVFBatch.blastocysts.is_(None),
    )
    if f.farm_location:
        ivf_culture_q = ivf_culture_q.filter(OPUSession.farm_location == f.farm_location)
    if f.embryologist_id:
        ivf_culture_q = ivf_culture_q.filter(IVFBatch.embryologist_id == f.embryologist_id)

    grading_start = today - timedelta(days=14)
    embryo_grading_q = db.query(Embryo).filter(
        Embryo.organization_id == org_id,
        Embryo.grade.is_(None),
        Embryo.opu_date.isnot(None),
        Embryo.opu_date >= grading_start,
        Embryo.opu_date <= today,
    )

    transfers_today_q = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id, ETTransfer.et_date == today,
    )
    if f.farm_location:
        transfers_today_q = transfers_today_q.filter(ETTransfer.farm_location == f.farm_location)
    if f.technician_id:
        transfers_today_q = transfers_today_q.filter(ETTransfer.technician_id == f.technician_id)

    # Appendix F's first-check window, the same as the worklist's (app/services/worklist.py, DEC-107 step 10).
    pc_due_start = today - timedelta(days=FIRST_CHECK_UNTIL)
    pc_due_end = today - timedelta(days=FIRST_CHECK_FROM)
    pc_due_q = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id,
        ETTransfer.pc1_result.is_(None),
        ETTransfer.follow_up_lost_on.is_(None),  # takes no check (FR4.20)
        ETTransfer.et_date >= pc_due_start,
        ETTransfer.et_date <= pc_due_end,
    )
    if f.technician_id:
        pc_due_q = pc_due_q.filter(ETTransfer.technician_id == f.technician_id)

    pending_predictions = db.query(Prediction).filter(
        Prediction.organization_id == org_id, Prediction.actual_outcome.is_(None),
    ).count()

    return {
        "opu_sessions_today": opu_today_q.count(),
        "ivf_batches_in_culture": ivf_culture_q.count(),
        "embryos_pending_grading": embryo_grading_q.count(),
        "transfers_scheduled_today": transfers_today_q.count(),
        "pregnancy_checks_due": pc_due_q.count(),
        "predictions_pending_outcome": pending_predictions,
    }


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------

@router.get("/filters", response_model=DashboardFilterOptions)
def get_filter_options(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    org_id = current_user.organization_id
    donors = db.query(Donor).filter(Donor.organization_id == org_id).order_by(Donor.tag_id).all()
    sires = db.query(Sire).filter(Sire.organization_id == org_id).order_by(Sire.name).all()
    technicians = db.query(Technician).filter(Technician.organization_id == org_id).order_by(Technician.name).all()
    protocols = db.query(Protocol).filter(Protocol.organization_id == org_id).order_by(Protocol.name).all()
    breeds = [
        row[0] for row in db.query(Donor.breed).filter(
            Donor.organization_id == org_id, Donor.breed.isnot(None)
        ).distinct().all()
    ]
    farms = [
        row[0] for row in db.query(ETTransfer.farm_location).filter(
            ETTransfer.organization_id == org_id, ETTransfer.farm_location.isnot(None)
        ).distinct().all()
    ]
    if names_hidden(current_user):  # no staff or farm name in the researcher's view (DEC-146)
        technicians, farms = [], []
    return DashboardFilterOptions(
        donors=[LabeledOption(id=d.donor_id, label=d.tag_id) for d in donors],
        sires=[LabeledOption(id=s.sire_id, label=s.name) for s in sires],
        technicians=[LabeledOption(id=t.technician_id, label=t.name) for t in technicians],
        protocols=[LabeledOption(id=p.protocol_id, label=p.name) for p in protocols],
        breeds=sorted(breeds),
        farm_locations=sorted(farms),
        fresh_or_frozen=["Fresh", "Frozen"],
    )


@router.get("/kpis", response_model=KpiResponse)
def get_kpis(
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    org_id = current_user.organization_id
    start, end = _dashboard_window(db, org_id, filters)
    prev_start, prev_end = previous_period(start, end)
    granularity = bucket_granularity(start, end)
    # No dates chosen: the whole programme (DEC-170). Nothing was recorded before it, so no change is computed and the
    # cards say so, rather than "vs" a period with no records.
    whole = filters.date_from is None
    comparison_label = NOTHING_EARLIER if whole else f"vs {prev_start.isoformat()} – {prev_end.isoformat()}"

    opu_rows = _fetch_opu(db, org_id, filters, start, end)
    opu_prev = _fetch_opu(db, org_id, filters, prev_start, prev_end)
    ivf_rows = _fetch_ivf(db, org_id, filters, start, end)
    ivf_prev = _fetch_ivf(db, org_id, filters, prev_start, prev_end)
    embryo_rows = _fetch_embryos(db, org_id, filters, start, end)
    embryo_prev = _fetch_embryos(db, org_id, filters, prev_start, prev_end)
    transfer_rows = _fetch_transfers(db, org_id, filters, start, end)
    transfer_prev = _fetch_transfers(db, org_id, filters, prev_start, prev_end)

    kpis: list[KpiItem] = []

    # 1. Oocytes recovered
    kpis.append(_build_kpi(
        "oocytes_recovered", "Oocytes Recovered",
        _sum_field(opu_rows, "oocytes_recovered"), _sum_field(opu_prev, "oocytes_recovered"),
        "count", comparison_label,
        _sum_sparkline(opu_rows, "opu_date", "oocytes_recovered", start, end, granularity),
    ))
    pooled = sum(1 for o in opu_rows if o.pooled)
    if pooled and (filters.donor_id or filters.breed):
        kpis[-1].detail = (f"Includes {pooled} pooled session{'s' if pooled != 1 else ''}: a pooled session's oocytes "
                           "are counted whole for each of its donors, never split")

    # 2. Maturation rate
    kpis.append(_build_kpi(
        "maturation_rate", "Maturation Rate",
        _paired_rate(ivf_rows, "mature_oocytes", "oocytes_used"),
        _paired_rate(ivf_prev, "mature_oocytes", "oocytes_used"),
        "percent", comparison_label,
        _ratio_sum_sparkline(ivf_rows, "ivf_date", "mature_oocytes", "oocytes_used", start, end, granularity),
    ))

    # 3. Cleavage rate
    kpis.append(_build_kpi(
        "cleavage_rate", "Cleavage Rate",
        _paired_rate(ivf_rows, "cleaved_embryos", "mature_oocytes"),
        _paired_rate(ivf_prev, "cleaved_embryos", "mature_oocytes"),
        "percent", comparison_label,
        _ratio_sum_sparkline(ivf_rows, "ivf_date", "cleaved_embryos", "mature_oocytes", start, end, granularity),
    ))

    # 4. Blastocyst rate
    kpis.append(_build_kpi(
        "blastocyst_rate", "Blastocyst Rate",
        _paired_rate(ivf_rows, "blastocysts", "cleaved_embryos"),
        _paired_rate(ivf_prev, "blastocysts", "cleaved_embryos"),
        "percent", comparison_label,
        _ratio_sum_sparkline(ivf_rows, "ivf_date", "blastocysts", "cleaved_embryos", start, end, granularity),
    ))

    # 5. Transferable embryos: those graded (a degenerated embryo has no grade)
    transferable_now = sum(1 for e in embryo_rows if e.grade in TRANSFERABLE_GRADES)
    transferable_prev = sum(1 for e in embryo_prev if e.grade in TRANSFERABLE_GRADES)
    kpis.append(_build_kpi(
        "transferable_embryos", "Transferable Embryos", float(transferable_now), float(transferable_prev),
        "count", comparison_label,
        _count_sparkline(
            [e for e in embryo_rows if e.grade in TRANSFERABLE_GRADES], "opu_date", start, end, granularity
        ),
    ))

    # 6. Transfers completed
    kpis.append(_build_kpi(
        "transfers_completed", "Transfers Completed",
        float(len(transfer_rows)), float(len(transfer_prev)),
        "count", comparison_label,
        _count_sparkline(transfer_rows, "et_date", start, end, granularity),
    ))

    # 7. The PC1 pregnancy rate, with its sample. Recheck, awaiting and lost to follow-up are each counted apart and
    # left out of the denominator (FR7.22, FR7.23, FR4.20; app/services/outcome_counts.py); under 20 results the rate
    # is marked low evidence (FR7.7); the previous period is compared only when both have 20 results, and the change
    # is called clear only when a two-proportion test says so (FR7.8).
    now, before = outcome_counts.first_check(transfer_rows), outcome_counts.first_check(transfer_prev)
    k_now, n_now, k_prev, n_prev = now["pregnant"], now["with_result"], before["pregnant"], before["with_result"]
    rate_now = round(k_now / n_now * 100, 1) if n_now else None
    rate_prev = round(k_prev / n_prev * 100, 1) if n_prev else None
    comparable = n_now >= LOW_EVIDENCE_RESULTS and n_prev >= LOW_EVIDENCE_RESULTS
    pregnancy = _build_kpi(
        "pregnancy_rate", outcome_counts.PC1_RATE, rate_now, rate_prev if comparable else None, "percent",
        comparison_label if comparable or whole else "too few results to compare with the previous period",
        _pregnancy_rate_sparkline(transfer_rows, start, end, granularity),
    )
    pregnancy.n, pregnancy.awaiting = n_now, now["awaiting"]
    parts = [f"{n_now} with a result"] + outcome_counts.left_out(now)
    if 0 < n_now < LOW_EVIDENCE_RESULTS:
        parts.append(f"low evidence: under {LOW_EVIDENCE_RESULTS} results")
    pregnancy.detail = " · ".join(parts)
    if comparable and pregnancy.delta_pct is not None:
        pregnancy.delta_clear = _clear_difference(k_now, n_now, k_prev, n_prev)
    kpis.append(pregnancy)

    if whole:
        for kpi in kpis:
            kpi.delta_pct, kpi.delta_direction = None, None
    # The model's own test is on Model performance only (owner, 25 November): on a dashboard "-2.5%" read as a result.
    kpis = [k for k in kpis if _visible(current_user, "kpis", k.key)]
    # The programme's counts under the same filters and window, from the same records (owner, 5 December: every panel
    # follows the filters and they agree). The pregnancy counts are the PC1 rate's own.
    scope = DashboardScope(
        donors=len({link.donor_id for o in opu_rows for link in o.donor_links if link.donor_id is not None}),
        recipients=len({t.recipient_id for t in transfer_rows if t.recipient_id is not None}),
        opu_sessions=len(opu_rows), ivf_batches=len(ivf_rows), embryos=len(embryo_rows), transfers=len(transfer_rows),
        pregnant=k_now, not_pregnant=n_now - k_now, with_result=n_now, no_result=len(transfer_rows) - n_now,
    )
    return KpiResponse(kpis=kpis, date_from=start, date_to=end, scope=scope)


def _count_sparkline(rows, date_field: str, start: date, end: date, granularity: str):
    buckets = _ordered_buckets(start, end, granularity)
    counts = {b: 0 for b in buckets}
    for r in rows:
        d = getattr(r, date_field)
        if d is None:
            continue
        b = _bucket_of(d, granularity)
        if b in counts:
            counts[b] += 1
    return [{"bucket": b, "value": float(counts[b])} for b in buckets]


def _count_live_births(
    db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date
) -> tuple[int, int]:
    """Live births, and transfers with any outcome recorded (birth, stillbirth or loss), among transfers made inside
    the window.

    Counted against the transfer's own date, not the calving date, so the stage
    stays on the same cohort as the transfer and pregnancy stages above it, and
    an outcome recorded without a date (migration 022) still counts.
    """
    from app.models.calving_record import CalvingRecord

    transfer_ids = [t.transfer_id for t in _fetch_transfers(db, org_id, f, start, end)]
    if not transfer_ids:
        return 0, 0
    outcomes = (
        db.query(CalvingRecord.outcome)
        .filter(CalvingRecord.organization_id == org_id, CalvingRecord.transfer_id.in_(transfer_ids))
        .all()
    )
    return sum(1 for (outcome,) in outcomes if outcome == "Live Birth"), len(outcomes)


@router.get("/funnel", response_model=FunnelResponse)
def get_funnel(
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    org_id = current_user.organization_id
    start, end = _dashboard_window(db, org_id, filters)

    opu_rows = _fetch_opu(db, org_id, filters, start, end)
    ivf_rows = _fetch_ivf(db, org_id, filters, start, end)
    embryo_rows = _fetch_embryos(db, org_id, filters, start, end)
    transfer_rows = _fetch_transfers(db, org_id, filters, start, end)

    oocytes_recovered = int(_sum_field(opu_rows, "oocytes_recovered") or 0)
    mature = int(_sum_field(ivf_rows, "mature_oocytes") or 0)
    cleaved = int(_sum_field(ivf_rows, "cleaved_embryos") or 0)
    blastocysts = int(_sum_field(ivf_rows, "blastocysts") or 0)
    transferable = sum(1 for e in embryo_rows if e.grade in TRANSFERABLE_GRADES)
    transfers = len(transfer_rows)
    cleaned_pc1 = [_clean_pregnancy_result(t.pc1_result) for t in transfer_rows]
    pregnancies = sum(1 for c in cleaned_pc1 if c == "Pregnant")
    ongoing = sum(
        1 for t in transfer_rows
        if _clean_pregnancy_result(t.pc1_result) == "Pregnant"
        and _clean_pregnancy_result(t.pc2_result) == "Pregnant"
    )

    live_births, outcomes_recorded = _count_live_births(db, org_id, filters, start, end)

    # The first five stages follow one cohort of oocytes through the lab. The
    # transfer stages follow a different set of animals: an embryo banked in
    # this window is usually transferred in a later one, and a transfer in this
    # window usually used an embryo banked earlier. Carrying a percentage across
    # that boundary produced the 243% "conversion" this funnel used to show.
    COHORT_NOTE = (
        "Different cohort: embryos banked in this window are not the embryos "
        "transferred in it, so lab output and transfer counts are not a conversion."
    )
    raw_stages: list[tuple[str, int, bool]] = [
        ("Oocytes Recovered", oocytes_recovered, False),
        ("Mature Oocytes", mature, False),
        ("Cleaved Embryos", cleaved, False),
        ("Blastocysts", blastocysts, False),
        ("Transferable Embryos", transferable, False),
        ("Transfers", transfers, True),
        ("Pregnancies", pregnancies, False),
        ("Ongoing Pregnancies", ongoing, False),
        ("Live Births", live_births, False),
    ]
    # SRS FR7.21, FR7.22: a lab count that no record holds is not recorded, which is not zero: the stage is left out with
    # the reason, and the stage after it is not compared across the gap.
    unrecorded = {}
    for name, rows, field, what in (("Mature Oocytes", ivf_rows, "mature_oocytes", "mature oocytes"),
                                    ("Cleaved Embryos", ivf_rows, "cleaved_embryos", "cleaved embryos"),
                                    ("Blastocysts", ivf_rows, "blastocysts", "blastocysts")):
        if rows and all(getattr(r, field) is None for r in rows):
            unrecorded[name] = f"Not recorded: none of the {len(rows)} IVF batches here holds its {what}."
    # Between two counts of the same IVF batches, the share is taken over the batches that record both, as the KPI rates
    # are (`_paired_sums`, FR7.22). Summed over every batch, a batch that records its cleaved embryos but not its mature
    # oocytes made cleaved read "104.7% of" mature (Chapter 5, 5 December).
    paired_steps = {"Cleaved Embryos": ("cleaved_embryos", "mature_oocytes"), "Blastocysts": ("blastocysts", "cleaved_embryos")}
    after_gap = False
    first_value = raw_stages[0][1] or None
    prev_value: Optional[int] = None
    cohort_first: Optional[int] = first_value
    stages: list[FunnelStage] = []
    for name, value, is_break in raw_stages:
        if name in unrecorded:
            after_gap = True
            continue
        if is_break:
            cohort_first = value or None
        compared = not is_break and not after_gap
        share = _rate(value, prev_value) if compared else None
        note = COHORT_NOTE if is_break else "The stage before it is not recorded, so no share is given." if after_gap else None
        paired_value = paired_previous = None
        if compared and name in paired_steps:
            num_field, den_field = paired_steps[name]
            num, den, _ = _paired_sums(ivf_rows, num_field, den_field)
            share = _rate(num, den)
            paired_value, paired_previous = (None if num is None else int(num)), (None if den is None else int(den))
            both = sum(1 for r in ivf_rows if getattr(r, num_field) is not None and getattr(r, den_field) is not None)
            if both < len(ivf_rows):
                counts = f" ({paired_value:,} of {paired_previous:,})" if paired_value is not None and paired_previous is not None else ""
                note = (f"Its share is over the {both} of {len(ivf_rows)} IVF batches that record both counts{counts}, "
                        "as the KPI rate is.")
        stages.append(FunnelStage(
            name=name, value=value, conversion_pct_from_previous=share,
            conversion_pct_from_first=_rate(value, cohort_first) if not after_gap else None,
            cohort_break=is_break, cohort_note=note, paired_value=paired_value, paired_previous=paired_previous,
        ))
        after_gap = False
        prev_value = value

    # Most calvings are never written down, so live births over pregnancies would read as losses. The stage gives the
    # count and how many pregnancies have an outcome recorded, and no conversion (house style: no implied certainty).
    births = stages[-1]
    births.conversion_pct_from_previous = births.conversion_pct_from_first = None
    births.cohort_note = (f"Recorded outcomes only: {outcomes_recorded} of {pregnancies} pregnancies have a calving or "
                          "loss recorded; the others are not recorded, which is not the same as lost.")

    stages = [s for s in stages if _visible(current_user, "funnel", s.name)]
    return FunnelResponse(stages=stages, omitted_stages=[
        {"name": name, "reason": reason} for name, reason in unrecorded.items() if _visible(current_user, "funnel", name)])


@router.get("/trends", response_model=TrendResponse)
def get_trends(
    metric: str = Query(..., pattern="^(pregnancy_rate|cleavage_rate|blastocyst_rate|maturation_rate)$"),
    granularity: str | None = Query(None, pattern="^(day|week|month)$"),
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_item(current_user, "trends", metric)
    org_id = current_user.organization_id
    start, end = _dashboard_window(db, org_id, filters)
    # Drill-down/up: the caller may pick the bucket size; otherwise it follows the range.
    if granularity is None:
        granularity = bucket_granularity(start, end)
    elif granularity == "day" and (end - start).days + 1 > 366:
        raise HTTPException(status_code=422, detail="Daily points need a range of a year or less.")
    buckets = _ordered_buckets(start, end, granularity)

    # SRS FR7.22: a record without its outcome is counted as awaiting, not in the rate; a period holding one recent
    # enough to still get its outcome is marked incomplete.
    awaiting = {b: 0 for b in buckets}
    incomplete = {b: False for b in buckets}
    if metric == "pregnancy_rate":
        transfers = _fetch_transfers(db, org_id, filters, start, end)
        num = {b: 0 for b in buckets}
        den = {b: 0 for b in buckets}
        for t in transfers:
            if t.et_date is None:
                continue
            b = _bucket_of(t.et_date, granularity)
            if b not in den:
                continue
            cleaned = _clean_pregnancy_result(t.pc1_result)
            if cleaned not in RESULTS:
                awaiting[b] += 1
                incomplete[b] = incomplete[b] or still_arriving(t.et_date, PC1_RESULTS_ARRIVE_WITHIN_DAYS)
                continue
            den[b] += 1
            if cleaned == "Pregnant":
                num[b] += 1
        points = [
            TrendPoint(bucket_label=b, value=(round(num[b] / den[b] * 100, 1) if den[b] else None), n=den[b],
                       awaiting=awaiting[b], incomplete=incomplete[b])
            for b in buckets
        ]
    else:
        field_map = {
            "maturation_rate": ("mature_oocytes", "oocytes_used"),
            "cleavage_rate": ("cleaved_embryos", "mature_oocytes"),
            "blastocyst_rate": ("blastocysts", "cleaved_embryos"),
        }
        num_field, den_field = field_map[metric]
        ivf_rows = _fetch_ivf(db, org_id, filters, start, end)
        num = {b: 0.0 for b in buckets}
        den = {b: 0.0 for b in buckets}
        for r in ivf_rows:
            if r.ivf_date is None:
                continue
            b = _bucket_of(r.ivf_date, granularity)
            if b not in den:
                continue
            dv = getattr(r, den_field)
            if dv is None:
                continue
            nv = getattr(r, num_field)
            if nv is None:
                # Not counted yet: it used to count as zero, which made a batch in culture look like a failure.
                awaiting[b] += 1
                incomplete[b] = incomplete[b] or still_arriving(r.ivf_date, LAB_RESULTS_ARRIVE_WITHIN_DAYS)
                continue
            den[b] += float(dv)
            num[b] += float(nv)
        points = [
            TrendPoint(bucket_label=b, value=(round(num[b] / den[b] * 100, 1) if den[b] else None), n=int(den[b]),
                       awaiting=awaiting[b], incomplete=incomplete[b])
            for b in buckets
        ]

    return TrendResponse(metric=metric, granularity=granularity, points=points)


@router.get("/charts", response_model=ChartsResponse)
def get_charts(
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ANALYTICS_ROLES)),  # programme analytics (DEC-24)
):
    """Programme charts, computed from transfer records under the dashboard filters.

    With no date range, the whole programme is used, as on the homepage (DEC-170).
    Rates use transfers with a recorded pc1 outcome as the denominator.
    """
    org_id = current_user.organization_id
    first, last = db.query(func.min(ETTransfer.et_date), func.max(ETTransfer.et_date)).filter(
        ETTransfer.organization_id == org_id
    ).one()
    if first is None:
        empty_kpis = GalleryKpis(pregnant=0, open=0, with_outcome=0, total_transfers=0, fresh_vs_frozen={})
        return ChartsResponse(kpis=empty_kpis, trends=[], protocols=[], breeds=[], donors=[], bins=[])
    start = filters.date_from or first
    end = filters.date_to or last
    transfers = _fetch_transfers(db, org_id, filters, start, end)

    def tally(items):
        """Counts for a group of transfers, given (transfer, outcome) pairs."""
        total = len(items)
        with_outcome = sum(1 for _, o in items if o in ("Pregnant", "Open"))
        pregnant = sum(1 for _, o in items if o == "Pregnant")
        return total, with_outcome, pregnant

    outcomes = [(t, _clean_pregnancy_result(t.pc1_result)) for t in transfers]
    total, with_outcome, pregnant = tally(outcomes)

    fresh_vs_frozen: dict[str, GalleryGroup] = {}
    by_kind: dict[str, list] = defaultdict(list)
    for t, o in outcomes:
        kind = t.embryo.fresh_or_frozen if t.embryo else None
        if kind:
            by_kind[kind].append((t, o))
    for kind, items in sorted(by_kind.items()):
        _, n_out, n_preg = tally(items)
        fresh_vs_frozen[kind] = GalleryGroup(
            n_with_outcome=n_out, pregnant=n_preg, rate=_fraction(n_preg, n_out),
        )

    def group_row(items):
        n_total, n_out, n_preg = tally(items)
        return n_total, n_out, n_preg, _fraction(n_preg, n_out)

    by_month: dict[str, list] = defaultdict(list)
    by_protocol: dict[tuple[Optional[int], str], list] = defaultdict(list)
    by_breed: dict[str, list] = defaultdict(list)
    by_donor: dict[int, list] = defaultdict(list)
    by_bin: dict[str, list] = defaultdict(list)
    donor_info: dict[int, tuple[str, Optional[str]]] = {}
    for t, o in outcomes:
        by_month[t.et_date.strftime("%Y-%m")].append((t, o))
        protocol_name = t.protocol.name if t.protocol else "Unknown"
        by_protocol[(t.protocol_id, protocol_name)].append((t, o))
        donor = t.embryo.donor if t.embryo else None
        breed = donor.breed if donor and donor.breed else "Unknown"
        by_breed[breed].append((t, o))
        if donor:
            by_donor[donor.donor_id].append((t, o))
            donor_info[donor.donor_id] = (donor.tag_id, donor.breed)
        if t.cl_measure_mm is not None:
            by_bin[_cl_bin(float(t.cl_measure_mm))].append((t, o))

    trends = []
    for month in sorted(by_month):
        n_total, n_out, n_preg, rate = group_row(by_month[month])
        incomplete = any(o not in RESULTS and still_arriving(t.et_date, PC1_RESULTS_ARRIVE_WITHIN_DAYS)
                         for t, o in by_month[month])
        trends.append(GalleryTrendRow(
            month=month, n_transfers=n_total, n_with_outcome=n_out, n_pregnant=n_preg, pregnancy_rate=rate,
            incomplete=incomplete,
        ))

    protocols = []
    for (protocol_id, name), items in sorted(by_protocol.items(), key=lambda kv: -len(kv[1])):
        n_total, n_out, n_preg, rate = group_row(items)
        lo, hi = _wilson(n_preg, n_out)
        protocols.append(GalleryProtocolRow(
            protocol_id=protocol_id, protocol_name=name, n_transfers=n_total, n_with_outcome=n_out, n_pregnant=n_preg,
            pregnancy_rate=rate, ci_lower=lo, ci_upper=hi,
        ))

    breeds = []
    for breed, items in sorted(by_breed.items(), key=lambda kv: -len(kv[1])):
        n_total, n_out, n_preg, rate = group_row(items)
        breeds.append(GalleryBreedRow(
            donor_breed=breed, n_transfers=n_total, n_with_outcome=n_out, n_pregnant=n_preg, pregnancy_rate=rate,
        ))

    donors = []
    for donor_id, items in by_donor.items():
        tag, breed = donor_info[donor_id]
        n_total, n_out, n_preg, rate = group_row(items)
        donors.append(GalleryDonorRow(
            donor_id=donor_id, donor_tag=tag, breed=breed, n_transfers=n_total, n_with_outcome=n_out, n_pregnant=n_preg,
            pregnancy_rate=rate,
        ))
    donors.sort(key=lambda d: -d.n_transfers)

    bins = []
    for label in CL_BIN_LABELS:
        if label not in by_bin:
            continue
        items = by_bin[label]
        n_total, n_out, n_preg, rate = group_row(items)
        lo, hi = _wilson(n_preg, n_out)
        bins.append(GalleryBinRow(
            range=label, n_transfers=n_total, n_with_outcome=n_out, n_pregnant=n_preg,
            pregnancy_rate=rate, ci_lower=lo, ci_upper=hi,
        ))

    return ChartsResponse(
        start=start,
        end=end,
        kpis=GalleryKpis(
            pregnant=pregnant,
            open=with_outcome - pregnant,
            with_outcome=with_outcome,
            total_transfers=total,
            fresh_vs_frozen=fresh_vs_frozen,
        ),
        trends=trends,
        protocols=protocols,
        breeds=breeds,
        donors=donors,
        bins=bins,
    )


CL_BIN_LABELS = ["<10", "10–15", "15–18", "18–20", "20–22", "22–25", "25+"]


def _cl_bin(mm: float) -> str:
    edges = [(10, "<10"), (15, "10–15"), (18, "15–18"), (20, "18–20"), (22, "20–22"), (25, "22–25")]
    for upper, label in edges:
        if mm < upper:
            return label
    return "25+"


def _fraction(k: int, n: int) -> Optional[float]:
    return round(k / n, 4) if n else None


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[Optional[float], Optional[float]]:
    """95% Wilson score interval for a proportion, as fractions."""
    if n == 0:
        return None, None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


@router.get("/home", response_model=RoleHomeResponse)
def get_home(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The signed-in role's home: the few things that role looks at first (SRS FR7.11, FRONTEND_SPEC §3; DEC-107 step
    12). Computed in app/services/role_home.py from the records, with no filters: it is about today."""
    from app.services import role_home
    result = role_home.home(db, current_user)
    if result is None:
        raise HTTPException(status_code=403, detail="Your role has no staff home.")
    return result


@router.get("/operations", response_model=OperationsResponse)
def get_operations(
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_section(current_user, "operations")
    ops = _compute_operations(db, current_user.organization_id, filters)
    # A tile outside the role's view is left out (None), never shown as zero.
    ops = {k: (v if _visible(current_user, "operations", k) else None) for k, v in ops.items()}
    estimated = ["ivf_batches_in_culture", "embryos_pending_grading", "pregnancy_checks_due"]
    return OperationsResponse(
        **ops,
        estimated_fields=[f for f in estimated if ops.get(f) is not None],
    )


@router.get("/pipeline", response_model=PaginatedResponse[PipelineRow])
def get_pipeline(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_section(current_user, "pipeline")
    org_id = current_user.organization_id
    today = date.today()
    rows: list[PipelineRow] = []

    opu_today_q = db.query(OPUSession).options(joinedload(OPUSession.donor)).filter(
        OPUSession.organization_id == org_id, OPUSession.opu_date == today,
    )
    if filters.farm_location:
        opu_today_q = opu_today_q.filter(OPUSession.farm_location == filters.farm_location)
    if filters.embryologist_id:
        opu_today_q = opu_today_q.filter(OPUSession.technician_id == filters.embryologist_id)
    for o in opu_today_q.all():
        rows.append(PipelineRow(
            stage="opu", entity_id=o.opu_id, label=o.donor_label or f"OPU #{o.opu_id}",
            date=o.opu_date, detail="OPU session today",
        ))

    culture_start = today - timedelta(days=7)
    ivf_q = db.query(IVFBatch).options(
        joinedload(IVFBatch.opu_session).joinedload(OPUSession.donor)
    ).join(OPUSession, IVFBatch.opu_id == OPUSession.opu_id).filter(
        IVFBatch.organization_id == org_id, IVFBatch.ivf_date.isnot(None),
        IVFBatch.ivf_date >= culture_start, IVFBatch.ivf_date <= today, IVFBatch.blastocysts.is_(None),
    )
    if filters.farm_location:
        ivf_q = ivf_q.filter(OPUSession.farm_location == filters.farm_location)
    if filters.embryologist_id:
        ivf_q = ivf_q.filter(IVFBatch.embryologist_id == filters.embryologist_id)
    for b in ivf_q.all():
        donor_tag = b.opu_session.donor_label if b.opu_session else None
        rows.append(PipelineRow(
            stage="ivf", entity_id=b.ivf_batch_id,
            label=f"IVF batch — {donor_tag or b.ivf_batch_id}",
            date=b.ivf_date, detail="In culture (estimated)",
        ))

    grading_start = today - timedelta(days=14)
    embryo_q = db.query(Embryo).options(joinedload(Embryo.donor)).filter(
        Embryo.organization_id == org_id, Embryo.grade.is_(None),
        Embryo.opu_date.isnot(None), Embryo.opu_date >= grading_start, Embryo.opu_date <= today,
    )
    if filters.donor_id:
        embryo_q = embryo_q.filter(Embryo.donor_id == filters.donor_id)
    for e in embryo_q.all():
        rows.append(PipelineRow(
            stage="grading", entity_id=e.embryo_id,
            label=e.donor.tag_id if e.donor else f"Embryo {embryo_codes.label(e)}",
            date=e.opu_date, detail="Pending grading (estimated)",
        ))

    transfers_today_q = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id, ETTransfer.et_date == today,
    )
    if filters.farm_location:
        transfers_today_q = transfers_today_q.filter(ETTransfer.farm_location == filters.farm_location)
    if filters.technician_id:
        transfers_today_q = transfers_today_q.filter(ETTransfer.technician_id == filters.technician_id)
    for t in transfers_today_q.all():
        rows.append(PipelineRow(
            stage="transfer_scheduled", entity_id=t.transfer_id, label=et_label(t),
            date=t.et_date, detail="Recorded today",  # a plan is a planned transfer (FR4.19)
        ))

    # Appendix F's first-check window, the same as the worklist's (app/services/worklist.py, DEC-107 step 10).
    pc_due_start = today - timedelta(days=FIRST_CHECK_UNTIL)
    pc_due_end = today - timedelta(days=FIRST_CHECK_FROM)
    pc_due_q = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id, ETTransfer.pc1_result.is_(None),
        ETTransfer.follow_up_lost_on.is_(None),  # takes no check (FR4.20)
        ETTransfer.et_date >= pc_due_start, ETTransfer.et_date <= pc_due_end,
    )
    if filters.technician_id:
        pc_due_q = pc_due_q.filter(ETTransfer.technician_id == filters.technician_id)
    for t in pc_due_q.all():
        rows.append(PipelineRow(
            stage="pending_pc", entity_id=t.transfer_id, label=et_label(t),
            date=t.et_date, detail="Pregnancy check due (estimated)",
        ))

    rows = [r for r in rows if _visible(current_user, "pipeline", r.stage)]
    rows.sort(key=lambda r: r.date or date.min, reverse=True)
    total = len(rows)
    start_idx = (page - 1) * page_size
    page_rows = rows[start_idx: start_idx + page_size]
    return PaginatedResponse(
        items=page_rows, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


# The page where each alert is dealt with, for the roles that see it (owner, 25 November, DEC-149).
_ALERT_PAGES = {
    "pregnancy_rate": {"admin": "/analytics/pregnancy", "researcher": "/analytics/pregnancy", "veterinarian": "/pregnancy"},
    "blastocyst_rate": {"admin": "/quality", "embryologist": "/quality", "researcher": "/analytics/lab"},
    "pregnancy_checks_due": {"admin": "/activity", "veterinarian": "/activity"},
    "predictions_pending_outcome": {"admin": "/pregnancy/diagnosis", "embryologist": "/ai/pregnancy-prediction"},
    "accounts_locked": {"admin": "/settings/users"},
}


def _alert_page(role: Optional[str], metric_key: str) -> Optional[str]:
    return _ALERT_PAGES.get(metric_key, {}).get(role or "")


@router.get("/alerts", response_model=AlertsResponse)
def get_alerts(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    org_id = current_user.organization_id
    today = date.today()
    last_start, last_end = today - timedelta(days=29), today
    prior_start, prior_end = last_start - timedelta(days=30), last_start - timedelta(days=1)
    empty_filters = DashboardFilterValues()

    last_transfers = _fetch_transfers(db, org_id, empty_filters, last_start, last_end)
    prior_transfers = _fetch_transfers(db, org_id, empty_filters, prior_start, prior_end)

    def _preg(transfers: list[ETTransfer]) -> tuple[Optional[float], int, int]:
        cleaned = [_clean_pregnancy_result(t.pc1_result) for t in transfers]
        checked = [c for c in cleaned if c in RESULTS]
        if not checked:
            return None, 0, 0
        pregnant = sum(1 for c in checked if c == "Pregnant")
        return round(pregnant / len(checked) * 100, 1), len(checked), pregnant

    last_rate, last_n, last_k = _preg(last_transfers)
    prior_rate, prior_n, prior_k = _preg(prior_transfers)

    alerts: list[AlertItem] = []
    # SRS FR7.7, FR7.8: an alert needs 20 results in each period and a clear difference; with 10 each, a 10-point
    # drop is within chance. Transfers awaiting a result are not counted (FR7.22).
    if (
        last_rate is not None and prior_rate is not None
        and last_n >= LOW_EVIDENCE_RESULTS and prior_n >= LOW_EVIDENCE_RESULTS
        and _clear_difference(last_k, last_n, prior_k, prior_n)
    ):
        drop = prior_rate - last_rate
        if drop >= 10:
            alerts.append(AlertItem(
                severity="critical", title="PC1 pregnancy rate has dropped sharply",
                detail=f"PC1 pregnancy rate fell from {prior_rate}% to {last_rate}% over the last 30 days ({drop:.1f} point drop, n={last_n}).",
                metric_key="pregnancy_rate",
            ))
        elif drop >= 5:
            alerts.append(AlertItem(
                severity="warning", title="PC1 pregnancy rate is trending down",
                detail=f"PC1 pregnancy rate fell from {prior_rate}% to {last_rate}% over the last 30 days ({drop:.1f} point drop, n={last_n}).",
                metric_key="pregnancy_rate",
            ))

    last_ivf = _fetch_ivf(db, org_id, empty_filters, last_start, last_end)
    prior_ivf = _fetch_ivf(db, org_id, empty_filters, prior_start, prior_end)
    # Batches still in culture (cleaved, blastocysts not counted yet) are left out, or the latest 30 days would
    # always look like a decline (FR7.22).
    last_b_num, last_b_den, _ = _paired_sums(last_ivf, "blastocysts", "cleaved_embryos")
    prior_b_num, prior_b_den, _ = _paired_sums(prior_ivf, "blastocysts", "cleaved_embryos")
    last_b_rate = _rate(last_b_num, last_b_den)
    prior_b_rate = _rate(prior_b_num, prior_b_den)
    if (
        last_b_rate is not None and prior_b_rate is not None
        and (last_b_den or 0) >= 20 and (prior_b_den or 0) >= 20
    ):
        drop = prior_b_rate - last_b_rate
        if drop >= 8:
            alerts.append(AlertItem(
                severity="warning", title="Blastocyst conversion is declining",
                detail=f"Blastocyst rate fell from {prior_b_rate}% to {last_b_rate}% over the last 30 days.",
                metric_key="blastocyst_rate",
            ))

    ops = _compute_operations(db, org_id, empty_filters)
    if ops["pregnancy_checks_due"] > 15:
        alerts.append(AlertItem(
            severity="warning", title="Pregnancy-check backlog building up",
            detail=f"{ops['pregnancy_checks_due']} transfers are due for a pregnancy check (estimated).",
            metric_key="pregnancy_checks_due",
        ))
    if ops["predictions_pending_outcome"] > 25:
        alerts.append(AlertItem(
            severity="info", title="Predictions awaiting outcome",
            detail=f"{ops['predictions_pending_outcome']} predictions have no recorded outcome yet.",
            metric_key="predictions_pending_outcome",
        ))

    # SRS CI-9: what waits for an administrator is in the application's own alerts (owner, 25 November: a viewer's message
    # reached only the third tab of Users & approvals).
    if canonical_role(current_user.role) == "admin":
        from app.services.role_home import waiting_for_admin

        waiting = waiting_for_admin(db, org_id)
        if waiting["messages"]:
            alerts.append(AlertItem(severity="warning", title=f"{waiting['messages']} message{'' if waiting['messages'] == 1 else 's'} from visitors",
                                    detail="Open the messages to answer and mark each handled.",
                                    metric_key="messages_waiting", link="/messages"))
        if waiting["sign_ups"]:
            alerts.append(AlertItem(severity="warning", title=f"{waiting['sign_ups']} sign-up{'' if waiting['sign_ups'] == 1 else 's'} waiting",
                                    detail="Approve or reject each in Users & approvals.",
                                    metric_key="signups_waiting", link="/settings/users"))

    # PLAN step 2.5 (FR1.22): accounts locked by failed sign-ins in the last day, for administrators only. One lock is
    # a forgotten password; several are worth a look.
    if canonical_role(current_user.role) == "admin":
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        locked = (
            db.query(func.count(func.distinct(AuditEvent.actor_user_id)))
            .filter(AuditEvent.event_type == AUTH_ACCOUNT_LOCKED, AuditEvent.organization_id == org_id,
                    AuditEvent.occurred_at >= since)
            .scalar()
        ) or 0
        if locked:
            alerts.append(AlertItem(
                severity="warning" if locked >= 3 else "info",
                title="Accounts locked by failed sign-ins",
                detail=(f"{locked} account{'s were' if locked != 1 else ' was'} locked after repeated failed sign-ins "
                        "in the last 24 hours. Settings › Users unlocks an account; the audit log shows the attempts."),
                metric_key="accounts_locked",
            ))

    # SRS FR8.6 (DEC-149): the quality-control findings nobody has answered; the bell and the page answer them.
    if canonical_role(current_user.role) == "admin":
        from app.services.role_home import quality_open

        waiting_qc = quality_open(db, current_user)["value"]
        if waiting_qc:
            alerts.append(AlertItem(severity="warning", title=f"{waiting_qc} quality alert{'' if waiting_qc == 1 else 's'} to answer",
                                    detail="Say you are looking at it, then write what you found and did.",
                                    metric_key="qc_alerts_open", link="/quality"))
    alerts = [a for a in alerts if _visible(current_user, "alerts", a.metric_key)]
    for a in alerts:
        a.link = a.link or _alert_page(canonical_role(current_user.role), a.metric_key)
    severity_order = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: severity_order[a.severity])
    return AlertsResponse(alerts=alerts)


@router.get("/performance", response_model=PerformanceResponse)
def get_performance(
    dimension: str = Query(..., pattern="^(donor|sire|protocol)$"),
    limit: int = Query(10, ge=1, le=50),
    filters: DashboardFilterValues = Depends(get_dashboard_filters),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_item(current_user, "performance", dimension)
    org_id = current_user.organization_id
    start, end = _dashboard_window(db, org_id, filters)
    transfers = _fetch_transfers(db, org_id, filters, start, end)

    groups: dict[int, list[ETTransfer]] = defaultdict(list)
    labels: dict[int, str] = {}
    for t in transfers:
        key: Optional[int] = None
        label: Optional[str] = None
        if dimension == "donor":
            if t.embryo and t.embryo.donor_id:
                key = t.embryo.donor_id
                label = t.embryo.donor.tag_id if t.embryo.donor else None
        elif dimension == "sire":
            if t.embryo and t.embryo.sire_id:
                key = t.embryo.sire_id
                label = t.embryo.sire.name if t.embryo.sire else None
        else:
            if t.protocol_id:
                key = t.protocol_id
                label = t.protocol.name if t.protocol else None
        if key is None:
            continue
        groups[key].append(t)
        labels[key] = label or f"#{key}"

    rows: list[PerformanceRow] = []
    for key, items in groups.items():
        cleaned = [_clean_pregnancy_result(t.pc1_result) for t in items]
        checked = [c for c in cleaned if c in RESULTS]
        insufficient = len(checked) < 5
        rate = None if insufficient else round(sum(1 for c in checked if c == "Pregnant") / len(checked) * 100, 1)
        rows.append(PerformanceRow(
            id=key, label=labels[key], n_transfers=len(items),
            pregnancy_rate=rate, insufficient_data=insufficient,
            n_with_result=len(checked), pregnant=sum(1 for c in checked if c == "Pregnant"),
        ))
    # Select the most relevant rows by transfer volume, but DISPLAY them
    # grouped by label type (numeric-tagged donors/sires first in numeric
    # order, then name-tagged ones alphabetically) rather than interleaved
    # by transfer count — mixed numeric/alpha tags in one rank-ordered list
    # read as inconsistent even though the underlying tags are legitimate.
    rows.sort(key=lambda r: r.n_transfers, reverse=True)
    top_rows = rows[:limit]
    top_rows.sort(key=_natural_label_key)
    # The yardstick (owner, 9 December; DEC-170): every transfer in the window under the filters, the same PC1 rate as the
    # KPI, not the bars shown. The screen used the average of the bars it drew, weighted by every transfer, and never said it.
    every = [_clean_pregnancy_result(t.pc1_result) for t in transfers]
    with_result = [c for c in every if c in RESULTS]
    pregnant = sum(1 for c in with_result if c == "Pregnant")
    return PerformanceResponse(
        dimension=dimension, rows=top_rows,
        programme_rate=round(pregnant / len(with_result) * 100, 1) if with_result else None,
        programme_with_result=len(with_result), programme_pregnant=pregnant,
    )


def _natural_label_key(row: PerformanceRow) -> tuple:
    match = re.match(r"^(\d+)", row.label)
    if match:
        return (0, int(match.group(1)), row.label)
    return (1, 0, row.label.lower())


def _dq_row(table: str, field: str, total: int, missing: int, stale: bool) -> DataQualityRow:
    pct = round(missing / total * 100, 1) if total else 0.0
    return DataQualityRow(table=table, field=field, total=total, missing=missing, missing_pct=pct, stale=stale)


@router.get("/data-quality", response_model=DataQualityResponse)
def get_data_quality(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    org_id = current_user.organization_id
    stale_cutoff = date.today() - timedelta(days=45)
    rows: list[DataQualityRow] = []

    total_transfers = db.query(ETTransfer).filter(ETTransfer.organization_id == org_id).count()
    missing_pc1_stale = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id, ETTransfer.pc1_result.is_(None), ETTransfer.et_date <= stale_cutoff,
    ).count()
    rows.append(_dq_row("et_transfers", "pc1_result", total_transfers, missing_pc1_stale, stale=True))

    total_embryos = db.query(Embryo).filter(Embryo.organization_id == org_id).count()
    missing_grade = db.query(Embryo).filter(Embryo.organization_id == org_id, Embryo.grade.is_(None)).count()
    rows.append(_dq_row("embryos", "grade", total_embryos, missing_grade, stale=False))

    missing_ff = db.query(Embryo).filter(
        Embryo.organization_id == org_id, Embryo.fresh_or_frozen.is_(None)
    ).count()
    rows.append(_dq_row("embryos", "fresh_or_frozen", total_embryos, missing_ff, stale=False))

    total_opu = db.query(OPUSession).filter(OPUSession.organization_id == org_id).count()
    missing_tech = db.query(OPUSession).filter(
        OPUSession.organization_id == org_id, OPUSession.technician_id.is_(None)
    ).count()
    rows.append(_dq_row("opu_sessions", "technician_id", total_opu, missing_tech, stale=False))

    missing_protocol = db.query(ETTransfer).filter(
        ETTransfer.organization_id == org_id, ETTransfer.protocol_id.is_(None)
    ).count()
    rows.append(_dq_row("et_transfers", "protocol_id", total_transfers, missing_protocol, stale=False))

    return DataQualityResponse(rows=rows)


@router.get("/ai-summary", response_model=AISummaryResponse)
def get_ai_summary(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))):
    org_id = current_user.organization_id
    pending = db.query(Prediction).filter(
        Prediction.organization_id == org_id, Prediction.actual_outcome.is_(None)
    ).count()

    high_risk_query = (
        db.query(Prediction)
        .join(ETTransfer, Prediction.transfer_id == ETTransfer.transfer_id)
        .filter(
            Prediction.organization_id == org_id,
            ETTransfer.pc1_result.is_(None),
            Prediction.risk_band == "High",
        )
    )
    high_risk_total = high_risk_query.count()
    high_risk = (
        high_risk_query.options(joinedload(Prediction.transfer))
        .order_by(Prediction.predicted_at.desc())
        .limit(10)
        .all()
    )
    items = [
        HighRiskTransfer(
            transfer_id=p.transfer_id,
            et_number=p.transfer.et_number if p.transfer else None,
            et_date=p.transfer.et_date if p.transfer else None,
            probability=float(p.probability),
            risk_band=p.risk_band,
            predicted_at=p.predicted_at.isoformat(),
        )
        for p in high_risk if p.transfer_id is not None
    ]
    from ml.config import RISK_BANDS

    return AISummaryResponse(
        pending_predictions_count=pending,
        high_risk_total=high_risk_total,
        high_risk_threshold=RISK_BANDS["high_min"],
        high_risk_transfers=items,
    )
