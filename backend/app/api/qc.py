"""Lab QC endpoints (SRS Module 8; Phase 7f, DEC-144).

Every endpoint computes from the signed-in user's organization's records in the database (app/services/qc_data.py),
through the three methods of ml/qc. A run is an administrator's, confirmed and kept in `qc_runs` with its settings and
the alerts it raised; the same records under the same settings have the same run key, whoever reads them.

- GET  /qc/anomalies    — alerts with their state, severity and expected range
- GET  /qc/charts       — EWMA + CUSUM control chart data for the programme
- GET  /qc/lab          — the laboratory's own rates
- GET  /qc/summary      — what was read, with which settings, and whether the run stopped
- POST /qc/run          — run quality control, or its self-test
- GET  /qc/runs         — the runs kept
- POST /qc/alerts       — acknowledge an Open alert, optionally assigning it (migration 031, FR8.6)
- POST /qc/alerts/{id}/resolve — resolve an acknowledged alert, saying how

An alert about an operator is for administrators and researchers (SRS FR7.27): an embryologist reads the rest. The
operators themselves are compared, adjusted for their cases, on /research/technicians only.
"""

import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.user import User
from app.models.audit_event import PIPELINE_RUN
from app.services import qc_alerts
from app.services.audit import record

from app.schemas.qc import (
    ControlChartData,
    CUSUMPoint,
    EWMAPoint,
    QCAlert,
    QCAlertAcknowledge,
    QCAlertResolve,
    QCAlertsResponse,
    QCChartsResponse,
    QCRunOut,
    QCSummary,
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


@router.get("/anomalies", response_model=QCAlertsResponse)
def get_anomalies(
    severity: str | None = Query(None, description="Filter by severity: warning, critical"),
    status: str | None = Query(None, description="Filter by state: Open, Acknowledged, Resolved"),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The alerts, Critical first, each with its state (FR8.6) and the run that first raised it; then the alerts a
    person acted on that the records no longer show. Operator-level alerts are left out for an embryologist (FR7.27)."""
    everything = qc_alerts.with_states(db, current_user.organization_id, _current_alerts(db, current_user))
    alerts_data = qc_alerts.visible(everything, current_user)
    hidden = len(everything) - len(alerts_data)

    if severity:
        alerts_data = [a for a in alerts_data if a.get("severity") == severity]
    if status:
        alerts_data = [a for a in alerts_data if a.get("status") == status]
    alerts_data = alerts_data[:limit]

    def count(key, value):
        return sum(1 for a in alerts_data if a.get(key) == value)

    return QCAlertsResponse(
        alerts=[QCAlert(**a) for a in alerts_data],
        total=len(alerts_data),
        critical_count=count("severity", "critical"),
        warning_count=count("severity", "warning"),
        open_count=count("status", qc_alerts.OPEN),
        acknowledged_count=count("status", qc_alerts.ACKNOWLEDGED),
        resolved_count=count("status", qc_alerts.RESOLVED),
        operator_alerts_hidden=hidden > 0,
    )


def _current_alerts(db: Session, user: User) -> list[dict]:
    return [qc_alerts.normalize(a) for a in _organization_qc(db, user)["alerts"] if isinstance(a, dict)]


@router.post("/alerts", response_model=QCAlert, status_code=201)
def acknowledge_alert(
    payload: QCAlertAcknowledge,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Open → Acknowledged (SRS FR8.6), optionally assigned to a member of staff. Audited (BR8.5)."""
    alert = next((a for a in _current_alerts(db, current_user)
                  if qc_alerts.fingerprint(a) == payload.fingerprint), None)
    if alert is None:
        raise HTTPException(404, "This alert is not in the latest QC run. Reload the page: QC is computed from the "
                                 "current records.")
    qc_alerts.acknowledge(db, current_user, alert, assigned_to_user_id=payload.assigned_to_user_id, note=payload.note)
    db.commit()
    return QCAlert(**qc_alerts.with_states(db, current_user.organization_id, [alert])[0])


@router.post("/alerts/{alert_id}/resolve", response_model=QCAlert)
def resolve_alert(
    alert_id: int,
    payload: QCAlertResolve,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Acknowledged → Resolved, with who, when and how (SRS FR8.6). Audited (BR8.5)."""
    row = qc_alerts.resolve(db, current_user, alert_id, payload.resolution)
    db.commit()
    return QCAlert(**qc_alerts.as_alert(db, row))


@router.get("/charts", response_model=QCChartsResponse)
def get_charts(
    metric: str | None = Query(None, description="Filter by metric name"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The programme's EWMA and CUSUM charts: pregnancy rate, CL size, embryo grade, with limits and the months out of
    control. They are drawn when a run is stopped too; no alert is raised from them then."""
    charts_data = _organization_qc(db, current_user)["charts"]
    chart_list = []
    for metric_name, data in charts_data.items():
        if metric and metric_name != metric:
            continue
        alerts = [qc_alerts.normalize(a, default_metric=metric_name) for a in data.get("alerts", []) if isinstance(a, dict)]
        chart_list.append(ControlChartData(
            metric=metric_name,
            periods=data.get("periods", []),
            ewma=[EWMAPoint(**p) for p in data.get("ewma", []) if isinstance(p, dict)],
            cusum=[CUSUMPoint(**p) for p in data.get("cusum", []) if isinstance(p, dict)],
            alerts=[QCAlert(**a) for a in alerts],
            status=data.get("status", "ok"),
            periods_available=data.get("periods_available"),
            periods_required=data.get("periods_required"),
        ))
    return QCChartsResponse(charts=chart_list, metrics=list(charts_data.keys()))


@router.get("/lab")
def lab_quality(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    """SRS FR8.1 (Phase 6): the laboratory's own rates (OPU recovery, maturation, cleavage, blastocyst), overall and
    by operator, culture medium and month, each group judged only on its whole 95% interval (app/services/lab_qc.py).
    The groups by operator are for administrators and researchers (FR7.27)."""
    from app.services import lab_qc

    return lab_qc.lab_quality(db, current_user.organization_id, operators=qc_alerts.sees_operators(current_user))


@router.get("/summary", response_model=QCSummary)
def get_summary(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """What quality control read, with which settings, and whether it stopped (FR8.8)."""
    result = _organization_qc(db, current_user)
    visible = qc_alerts.visible([qc_alerts.normalize(a) for a in result["alerts"]], current_user)
    summary = {**result["summary"], "too_few_cases": result.get("too_few_cases"), "total_alerts": len(visible),
               "critical_alerts": sum(a["severity"] == "critical" for a in visible)}
    if not qc_alerts.sees_operators(current_user):
        # FR7.27: how many operators' months were flagged is a figure about operators.
        summary.update(anomalous_batches=None, anomaly_rate=None, confound=[], operators_hidden=True)
    return QCSummary(**summary)


@router.get("/runs", response_model=list[QCRunOut])
def list_runs(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db),
              current_user: User = Depends(get_current_user)):
    """The runs administrators made, newest first, each with its settings (FR8.2, FR8.7)."""
    return qc_alerts.runs(db, current_user, limit)


@router.post("/run")
def run_pipeline(
    request: Request,
    with_synthetic: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "organization_admin")),
):
    """Run QC over the organization's current records, keep the run, and return its summary.

    The run is kept with its settings and alerts; an alert an earlier run already raised is not raised again (FR8.14).
    with_synthetic runs the detector's self-test on a copy with synthetic anomalies added; the result is returned here
    only, is not kept as a run, and never replaces what the QC pages show.
    """
    result = _organization_qc(db, current_user, with_synthetic=with_synthetic, fresh=True)
    summary = result["summary"]
    run = None if with_synthetic else qc_alerts.keep_run(db, current_user, result)
    # SRS FR10.3 (Phase 4f): who ran quality control, when, and what it found.
    record(db, PIPELINE_RUN, actor=current_user, target_type="quality_control", request=request,
           target_id=None if run is None else str(run.qc_run_id),
           detail={"synthetic": with_synthetic, "alerts": len(result["alerts"]), "records": summary.get("total_records"),
                   "status": summary.get("status"), "run_key": summary.get("run_key")})
    db.commit()
    response = {"status": "complete", "summary": summary, "alert_count": len(result["alerts"]),
                "synthetic": with_synthetic, "run_key": summary.get("run_key"), "stopped": summary.get("status") == "stopped",
                "reason": summary.get("reason"), "new_alerts": None if run is None else run.new_alerts}
    detection = summary.get("synthetic_detection")
    if with_synthetic and detection:
        response["note"] = (f"Synthetic self-test: {detection['batches_detected']} of {detection['batches_injected']} "
                            "injected anomalous batches were flagged. The QC figures shown come from real records "
                            "only and are unchanged."
                            + "".join(f" Not flagged: {m['description']}." for m in detection["missed"]))
    elif run is not None and run.status == "stopped":
        response["note"] = run.reason
    elif run is not None:
        response["note"] = (f"Run {run.run_key}: {len(run.alerts)} alerts, {run.new_alerts} not raised by an earlier run.")
    return response
