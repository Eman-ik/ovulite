"""Analytics Dashboard API endpoints (ROADMAP Phase 5).

Provides:
- GET /analytics/kpis        — core reproductive KPIs
- GET /analytics/trends       — monthly KPI trends
- GET /analytics/funnel       — IVF funnel stages
- GET /analytics/protocols    — protocol pregnancy rates
- GET /analytics/protocols/regression  — logistic regression results
- GET /analytics/protocols/importance  — SHAP/permutation importance
- GET /analytics/donors       — per-donor performance
- GET /analytics/donors/trends — donor monthly trends
- GET /analytics/breeds       — breed-level stats
- GET /analytics/biomarkers   — CL/BC/heat_day sweet-spot analysis
- POST /analytics/run         — recompute now instead of reusing the cached result
- GET /analytics/groups       — the counts behind the Transfers and Pregnancy pages (no record leaves)
- GET /analytics/laboratory   — the counts behind the Lab page

Analytics are for admins and researchers (ANALYTICS_ROLES). Every endpoint is computed from the signed-in user's
organization's records in PostgreSQL
(app/services/analytics_data.py). They used to serve JSON files built from one CSV export, the same for every
organization, so any organization could read another's donor tags and rates.
"""

import logging
import sys
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, ANALYTICS_ROLES, require_role
from app.database import get_db
from app.models.user import User
from app.services import analysis_groups, analytics_explore
from app.services.transfer_filters import DashboardFilterValues, dashboard_window, get_dashboard_filters

from app.schemas.analytics import (
    BiomarkersResponse,
    BiomarkerResult,
    BreedStatsResponse,
    DonorStatsResponse,
    DonorTrendsResponse,
    FunnelCoverage,
    FunnelResponse,
    FunnelStage,
    KPIResponse,
    MonthlyTrend,
    ProtocolImportance,
    ProtocolRatesResponse,
    ProtocolRegression,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Resolve repository root for both layouts, so ml.analytics imports:
# - Docker: /app/app/api/analytics.py -> /app
# - Local:  <repo>/backend/app/api/analytics.py -> <repo>
_base_root = Path(__file__).resolve().parents[2]
if (_base_root / "ml" / "analytics").exists():
    _project_root = _base_root
elif (_base_root.parent / "ml" / "analytics").exists():
    _project_root = _base_root.parent
else:
    _project_root = _base_root
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


def _organization_analytics(db: Session, user: User, *, fresh: bool = False) -> dict:
    if user.organization_id is None:
        raise HTTPException(403, "User is not assigned to an organization")
    from app.services.analytics_data import run_organization_analytics

    try:
        return run_organization_analytics(db, user.organization_id, fresh=fresh)
    except Exception:
        logger.exception("Analytics failed for organization %s", user.organization_id)
        raise HTTPException(503, "Analytics could not be computed from your organization's records")


def _part(db: Session, user: User, key: str, what: str):
    data = _organization_analytics(db, user).get(key)
    if data is None:
        raise HTTPException(404, f"{what} not available: your organization has no transfer records to compute it from")
    if isinstance(data, dict) and "error" in data:  # e.g. too few records to fit the protocol regression
        raise HTTPException(404, f"{what} not available: {data['error']}")
    return data


# ── KPIs ─────────────────────────────────────────────────

@router.get("/kpis", response_model=KPIResponse)
def get_kpis(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get core reproductive KPIs."""
    return KPIResponse(**_part(db, current_user, "kpis", "KPI data"))


@router.get("/trends", response_model=list[MonthlyTrend])
def get_trends(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get monthly KPI trends."""
    return [MonthlyTrend(**d) for d in _part(db, current_user, "monthly_trends", "Trend data")]


@router.get("/funnel", response_model=FunnelResponse)
def get_funnel(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """The transfers' funnel (each stage part of the one before) and what the transfers record besides."""
    stages = [FunnelStage(**s) for s in _part(db, current_user, "ivf_funnel", "Funnel data")]
    coverage = list(_organization_analytics(db, current_user).get("transfer_coverage") or [])
    # Transfers that went ahead to a recipient evaluated Not Recommended, with the reason (FR4.18, migration 035).
    from app.models.et_transfer import ETTransfer
    org_transfers = db.query(ETTransfer).filter(ETTransfer.organization_id == current_user.organization_id)
    coverage.append({"label": "Eligibility override recorded",
                     "count": org_transfers.filter(ETTransfer.eligibility_override_reason.isnot(None)).count(),
                     "total": org_transfers.count()})
    return FunnelResponse(stages=stages, coverage=[FunnelCoverage(**c) for c in coverage])


# ── Protocol Analysis ────────────────────────────────────

@router.get("/protocols", response_model=ProtocolRatesResponse)
def get_protocol_rates(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get pregnancy rates per protocol with confidence intervals."""
    data = _part(db, current_user, "protocol_rates", "Protocol data")
    return ProtocolRatesResponse(protocols=data, total=len(data))


@router.get("/protocols/regression", response_model=ProtocolRegression)
def get_protocol_regression(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get logistic regression results for protocol effectiveness."""
    return ProtocolRegression(**_part(db, current_user, "protocol_regression", "Regression data"))


@router.get("/protocols/importance", response_model=ProtocolImportance)
def get_protocol_importance(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get permutation importance for protocol features."""
    return ProtocolImportance(**_part(db, current_user, "protocol_importance", "Importance data"))


# ── Donor Analysis ───────────────────────────────────────

@router.get("/donors", response_model=DonorStatsResponse)
def get_donor_stats(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get per-donor pregnancy rates and performance metrics."""
    data = _part(db, current_user, "donor_performance", "Donor data")
    return DonorStatsResponse(donors=data, total=len(data))


@router.get("/donors/trends", response_model=DonorTrendsResponse)
def get_donor_trends(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get monthly pregnancy rate trends for top donors."""
    return DonorTrendsResponse(trends=_part(db, current_user, "donor_trends", "Donor trend data"))


@router.get("/breeds", response_model=BreedStatsResponse)
def get_breed_stats(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get pregnancy rates by donor breed."""
    data = _part(db, current_user, "breed_stats", "Breed data")
    return BreedStatsResponse(breeds=data, total=len(data))


# ── Biomarker Analysis ───────────────────────────────────

@router.get("/biomarkers", response_model=BiomarkersResponse)
def get_biomarkers(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))):
    """Get biomarker sweet-spot analysis (CL, BC score, heat day)."""
    data = _part(db, current_user, "biomarkers", "Biomarker data")

    result = {}
    for key in ["cl_measure", "bc_score", "heat_day"]:
        # A biomarker with too few recorded values comes back as {"error": ...}; it is left out (null), not shown.
        if data.get(key) and "error" not in data[key]:
            result[key] = BiomarkerResult(**data[key])

    return BiomarkersResponse(**result)


# ── The analysis pages' counts (DEC-146) ─────────────────

@router.get("/groups")
def get_groups(date_from: date | None = Query(None), date_to: date | None = Query(None), farm: str | None = Query(None, max_length=200),
               db: Session = Depends(get_db), current_user: User = Depends(require_role(*ANALYTICS_ROLES))) -> dict:
    """Transfers counted by month, protocol, grade, sire and fresh or frozen, with each first-check result as recorded.

    Since DEC-193 the researcher filters by farm too (names on screens); only the files stay coded."""
    return analysis_groups.transfers(db, current_user.organization_id, date_from, date_to, farm)


@router.get("/laboratory")
def get_laboratory(date_from: date | None = Query(None), date_to: date | None = Query(None), db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ANALYTICS_ROLES))) -> dict:
    """OPU sessions, IVF batches and donors, counted."""
    return analysis_groups.laboratory(db, current_user.organization_id, date_from, date_to)


@router.get("/explore")
def get_explore(filters: DashboardFilterValues = Depends(get_dashboard_filters), db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*ANALYTICS_ROLES))) -> dict:
    """The analysis pages' counts under the dashboard's filters (DEC-193): by day, by group, by pairs; never a record."""
    start, end = dashboard_window(db, current_user.organization_id, filters)
    answer = analytics_explore.transfers(db, current_user.organization_id, filters, start, end)
    chosen = filters.date_from is not None or filters.date_to is not None  # with no dates, every OPU session
    answer["laboratory"] = analytics_explore.laboratory(db, current_user.organization_id, filters,
                                                        start if chosen else None, end if chosen else None)
    return answer


# ── Pipeline Trigger ─────────────────────────────────────

@router.post("/run")
def run_pipeline(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Recompute this organization's analytics now, instead of reusing the cached result."""
    result = _organization_analytics(db, current_user, fresh=True)
    if result.get("empty"):
        raise HTTPException(404, "Your organization has no transfer records to analyse")
    return {
        "status": "complete",
        "total_transfers": result["kpis"]["total_transfers"],
        "protocols_analyzed": len(result["protocol_rates"]),
        "donors_analyzed": len(result["donor_performance"]),
    }
