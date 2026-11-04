"""Lab QC & Anomaly Detection API endpoints (ROADMAP tasks 4.5, 4.7).

Every endpoint computes from the signed-in user's organization's transfer records in the database
(app/services/qc_data.py), through the ml/qc features and detectors. They used to read JSON artifacts built from a
482-row CSV export, the same for every organization.

Provides:
- GET  /qc/anomalies    — list detected anomalies with severity filters
- GET  /qc/charts        — EWMA + CUSUM control chart data for frontend
- GET  /qc/technicians   — per-technician QC statistics
- GET  /qc/summary       — pipeline overview stats
- POST /qc/run           — trigger QC pipeline execution
"""

import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.user import User

from app.schemas.qc import (
    ControlChartData,
    QCAlert,
    QCAlertsResponse,
    QCChartsResponse,
    QCSummary,
    TechnicianQCStats,
    TechnicianStatsResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Resolve repository root for both layouts:
# - Docker: /app/app/api/qc.py -> /app
# - Local:  <repo>/backend/app/api/qc.py -> <repo>
_base_root = Path(__file__).resolve().parents[2]
if (_base_root / "ml" / "analytics").exists():
    _project_root = _base_root
elif (_base_root.parent / "ml" / "analytics").exists():
    _project_root = _base_root.parent
else:
    _project_root = _base_root
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


def _organization_qc(db: Session, user: User, *, with_synthetic: bool = False, fresh: bool = False) -> dict:
    """The QC pipeline over the user's organization's records; 503 when it cannot run."""
    if user.organization_id is None:
        raise HTTPException(403, "An organization is required")
    from app.services.qc_data import run_organization_qc
    try:
        return run_organization_qc(db, user.organization_id, with_synthetic=with_synthetic, fresh=fresh)
    except Exception:
        logger.exception("QC pipeline failed")
        raise HTTPException(503, "Quality control could not be computed; the details are in the server log")


def _normalize_qc_alert(raw: dict, default_metric: str | None = None) -> dict:
    """Normalize legacy/raw chart alerts into QCAlert-compatible shape."""
    metric_name = raw.get("metric") or default_metric or "unknown_metric"
    alert_type = raw.get("alert_type") or raw.get("type") or "chart_alert"

    # Backfill fields required by QCAlert from control-chart artifacts.
    return {
        "alert_type": alert_type,
        "entity_type": raw.get("entity_type") or "system_metric",
        "entity_id": str(raw.get("entity_id") or metric_name),
        "severity": raw.get("severity") or "warning",
        "metric": metric_name,
        "metric_value": raw.get("metric_value", raw.get("value")),
        "baseline_value": raw.get("baseline_value", raw.get("target")),
        "description": raw.get("description")
        or f"{alert_type} detected for {metric_name}",
        "period": raw.get("period"),
        "timestamp": raw.get("timestamp"),
    }


@router.get("/anomalies", response_model=QCAlertsResponse)
def get_anomalies(
    severity: str | None = Query(None, description="Filter by severity: info, warning, critical"),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List detected QC anomalies, optionally filtered by severity.

    Returns alerts from both Isolation Forest and control chart violations,
    sorted by severity (critical first) then by metric magnitude.
    """
    alerts_data = _organization_qc(db, current_user)["alerts"]

    # Filter by severity
    if severity:
        alerts_data = [a for a in alerts_data if a.get("severity") == severity]

    # Limit
    alerts_data = alerts_data[:limit]

    # Count by severity
    critical = sum(1 for a in alerts_data if a.get("severity") == "critical")
    warning = sum(1 for a in alerts_data if a.get("severity") == "warning")
    info = sum(1 for a in alerts_data if a.get("severity") == "info")

    normalized_alerts = [
        _normalize_qc_alert(a) for a in alerts_data if isinstance(a, dict)
    ]

    return QCAlertsResponse(
        alerts=[QCAlert(**a) for a in normalized_alerts],
        total=len(normalized_alerts),
        critical_count=critical,
        warning_count=warning,
        info_count=info,
    )


@router.get("/charts", response_model=QCChartsResponse)
def get_charts(
    metric: str | None = Query(None, description="Filter by metric name"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get EWMA and CUSUM control chart data for visualization.

    Returns chart data for each monitored metric (pregnancy_rate,
    avg_cl_measure, avg_embryo_grade) with control limits and violations.
    """
    charts_data = _organization_qc(db, current_user)["charts"]

    # Build response
    chart_list = []
    all_metrics = list(charts_data.keys())

    for metric_name, data in charts_data.items():
        if metric and metric_name != metric:
            continue

        ewma_points = [EWMAPoint(**p) for p in data.get("ewma", []) if isinstance(p, dict)]
        cusum_points = [CUSUMPoint(**p) for p in data.get("cusum", []) if isinstance(p, dict)]
        normalized_alerts = [
            _normalize_qc_alert(a, default_metric=metric_name)
            for a in data.get("alerts", [])
            if isinstance(a, dict)
        ]
        alert_items = [QCAlert(**a) for a in normalized_alerts]

        chart_list.append(ControlChartData(
            metric=metric_name,
            periods=data.get("periods", []),
            ewma=ewma_points,
            cusum=cusum_points,
            alerts=alert_items,
            status=data.get("status", "ok"),
            periods_available=data.get("periods_available"),
            periods_required=data.get("periods_required"),
        ))

    return QCChartsResponse(charts=chart_list, metrics=all_metrics)


# Import missing schema types used in the endpoint
from app.schemas.qc import CUSUMPoint, EWMAPoint


@router.get("/technicians", response_model=TechnicianStatsResponse)
def get_technician_stats(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Get per-technician QC statistics.

    Returns transfer count, pregnancy rate, CL measure stats,
    and comparison to global mean for each technician. A measure with no
    recorded values is null, not 0.
    """
    result = _organization_qc(db, current_user)
    techs = [
        TechnicianQCStats(
            technician_name=row["technician_name"],
            transfer_count=int(row["transfer_count"]),
            pregnancy_rate=_safe_float(row.get("pregnancy_rate")),
            avg_cl_measure=_safe_float(row.get("avg_cl_measure")),
            std_cl_measure=_safe_float(row.get("std_cl_measure")),
            avg_embryo_grade=_safe_float(row.get("avg_embryo_grade")),
            avg_bc_score=_safe_float(row.get("avg_bc_score")),
            preg_rate_vs_mean=_safe_float(row.get("preg_rate_vs_mean")),
        )
        for _, row in result["technician_stats"].iterrows()
    ]
    return TechnicianStatsResponse(
        technicians=techs,
        total=len(techs),
        global_pregnancy_rate=_safe_float(result["summary"].get("global_pregnancy_rate")),
    )


@router.get("/summary", response_model=QCSummary)
def get_summary(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Get QC pipeline summary statistics for the user's organization."""
    return QCSummary(**_organization_qc(db, current_user)["summary"])


@router.post("/run")
def run_pipeline(
    with_synthetic: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "organization_admin")),
):
    """Run QC over the organization's current records and return the summary.

    QC is computed from the database on every request, so this re-checks the current records. with_synthetic runs
    the detector's self-test on a copy with synthetic anomalies added; the result is returned here only and never
    replaces what the QC pages show.
    """
    result = _organization_qc(db, current_user, with_synthetic=with_synthetic, fresh=True)
    response = {"status": "complete", "summary": result["summary"], "alert_count": len(result["alerts"]),
                "synthetic": with_synthetic}
    detection = result["summary"].get("synthetic_detection")
    if with_synthetic and detection:
        response["note"] = (f"Synthetic self-test: {detection['batches_detected']} of {detection['batches_injected']} "
                            "injected anomalous batches were flagged. The QC figures shown come from real records "
                            "only and are unchanged.")
    return response


def _safe_float(val) -> float | None:
    """Convert a value to float, returning None for NaN/None."""
    import math
    if val is None:
        return None
    try:
        f = float(val)
        return None if math.isnan(f) else round(f, 4)
    except (TypeError, ValueError):
        return None
