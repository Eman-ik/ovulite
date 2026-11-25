"""QC alerts' lifecycle (SRS FR8.5, FR8.6, §3.12.10; migration 031, DEC-103).

QC is computed from the records on every request. An alert nobody has acted on is Open and is not stored, so a new run
replaces exactly the Open alerts. Acknowledging one stores it, keyed by a fingerprint of what was detected, with who
acknowledged it, when, and optionally to whom it is assigned; resolving it records who, when and the resolution.
Alerts a person acted on are listed whether or not the latest run still detects them. Every change is audited (BR8.5).

Phase 7f (DEC-144): a finding is one subject's measure in one month, whatever methods see it and however the operator is
named today (FR8.14, FR8.16); a run an administrator makes is kept with its settings and alerts (`keep_run`, FR8.2,
FR8.7); operator-level alerts are for administrators (`visible`, FR7.27).
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import ANALYTICS_ROLES
from app.models.anomaly import Anomaly
from app.models.qc_run import QCRun
from app.models.user import User

OPEN, ACKNOWLEDGED, RESOLVED = "Open", "Acknowledged", "Resolved"
STATES = (OPEN, ACKNOWLEDGED, RESOLVED)
_FINGERPRINT_FIELDS = ("entity_type", "entity_id", "metric", "period")
# Subjects that are a person's work, including alerts kept from before Phase 7f.
OPERATOR_SUBJECTS = ("operator", "technician_batch")


def fingerprint(alert: dict) -> str:
    """What was detected, and where: the same finding in the next run has the same fingerprint."""
    return "|".join("" if alert.get(k) is None else str(alert.get(k)) for k in _FINGERPRINT_FIELDS)[:300]


def sees_operators(user: User) -> bool:
    """SRS FR7.27: figures about operators are for administrators (the researcher reads no quality control, DEC-146)."""
    return user.role in ANALYTICS_ROLES


def visible(alerts: list[dict], user: User) -> list[dict]:
    return alerts if sees_operators(user) else [a for a in alerts if a.get("entity_type") not in OPERATOR_SUBJECTS]


def stopped_reason(db: Session, organization_id: int) -> str | None:
    """Why quality control stopped (FR8.8), or None when it ran."""
    from app.services.qc_data import run_organization_qc

    summary = run_organization_qc(db, organization_id)["summary"]
    return (summary.get("reason") or "Quality control stopped") if summary.get("status") == "stopped" else None


def _first_raised(db: Session, organization_id: int) -> dict[str, tuple]:
    """Each finding -> the key and time of the first run that raised it."""
    first: dict[str, tuple] = {}
    for run in db.query(QCRun).filter(QCRun.organization_id == organization_id).order_by(QCRun.qc_run_id):
        for alert in run.alerts or []:
            first.setdefault(alert.get("fingerprint"), (run.run_key, run.run_at))
    return first


def keep_run(db: Session, user: User, result: dict) -> QCRun:
    """The run, kept: its settings, what it read and the alerts it raised; how many no earlier run had raised (FR8.14)."""
    from app.version import VERSION

    summary = result["summary"]
    earlier = _first_raised(db, user.organization_id)
    alerts = []
    for raw in result["alerts"]:
        alert = normalize(raw)
        alerts.append({**alert, "fingerprint": fingerprint(alert)})
    acted_on = {f for (f,) in db.query(Anomaly.fingerprint).filter(Anomaly.organization_id == user.organization_id)}
    run = QCRun(organization_id=user.organization_id, run_key=summary.get("run_key") or "QC-UNKNOWN",
                status=summary.get("status") or "complete", reason=summary.get("reason"), run_by_user_id=user.user_id,
                run_at=datetime.now(timezone.utc), records=summary.get("total_records") or 0,
                observations=summary.get("observations") or 0, settings=summary.get("settings") or {},
                software_version=VERSION, alerts=alerts,
                new_alerts=sum(1 for a in alerts if a["fingerprint"] not in earlier and a["fingerprint"] not in acted_on))
    db.add(run)
    db.flush()
    return run


def runs(db: Session, user: User, limit: int = 50) -> list[dict]:
    """The kept runs, newest first; their alert counts are those the reader may see (FR7.27)."""
    rows = (db.query(QCRun).filter(QCRun.organization_id == user.organization_id)
            .order_by(QCRun.qc_run_id.desc()).limit(limit).all())
    names = _who(db, {r.run_by_user_id for r in rows})
    return [{"qc_run_id": r.qc_run_id, "run_key": r.run_key, "status": r.status, "reason": r.reason, "run_at": r.run_at,
             "run_by": names.get(r.run_by_user_id), "records": r.records, "observations": r.observations,
             "settings": r.settings, "software_version": r.software_version,
             "alerts": len(visible(r.alerts or [], user)),
             "new_alerts": r.new_alerts if sees_operators(user) else None} for r in rows]


def _who(db: Session, user_ids: set) -> dict[int, str]:
    ids = {i for i in user_ids if i is not None}
    if not ids:
        return {}
    return {u.user_id: (u.full_name or u.username) for u in db.query(User).filter(User.user_id.in_(ids))}


def _state(row: Anomaly | None, names: dict[int, str]) -> dict:
    if row is None:
        return {"status": OPEN, "alert_id": None}
    return {
        "status": row.status, "alert_id": row.anomaly_id,
        "assigned_to": names.get(row.assigned_to_user_id), "assigned_to_user_id": row.assigned_to_user_id,
        "acknowledged_by": names.get(row.acknowledged_by_user_id), "acknowledged_at": row.acknowledged_at,
        "acknowledgement_note": row.acknowledgement_note,
        "resolved_by": names.get(row.resolved_by_user_id), "resolved_at": row.resolved_at,
        "resolution": row.resolution,
    }


def with_states(db: Session, organization_id: int, alerts: list[dict]) -> list[dict]:
    """The run's alerts with their state, then the acted-on alerts the run no longer detects."""
    stored = {row.fingerprint: row for row in db.query(Anomaly).filter(Anomaly.organization_id == organization_id)}
    names = _who(db, {getattr(r, k) for r in stored.values()
                      for k in ("assigned_to_user_id", "acknowledged_by_user_id", "resolved_by_user_id")})
    first = _first_raised(db, organization_id)
    merged, seen = [], set()
    for alert in alerts:
        key = fingerprint(alert)
        seen.add(key)
        merged.append({**alert, "fingerprint": key, "still_detected": True, **_raised(first.get(key)),
                       **_state(stored.get(key), names)})
    for key, row in stored.items():
        if key not in seen:
            merged.append({**normalize(row.snapshot or {}), "fingerprint": key, "still_detected": False,
                           **_raised(first.get(key)), **_state(row, names)})
    return merged


def _raised(first: tuple | None) -> dict:
    return {"first_run_key": first[0], "first_raised_at": first[1]} if first else \
        {"first_run_key": None, "first_raised_at": None}


def as_alert(db: Session, row: Anomaly) -> dict:
    """One stored alert as the run reported it, with its state; whether the latest run still detects it is not checked."""
    names = _who(db, {row.assigned_to_user_id, row.acknowledged_by_user_id, row.resolved_by_user_id})
    return {**normalize(row.snapshot or {}), "fingerprint": row.fingerprint, "still_detected": None, **_state(row, names)}


def _number(value) -> Decimal | None:
    """The alert's value for the Numeric(8, 4) columns; a value they cannot hold stays in the snapshot only."""
    try:
        number = Decimal(str(value)).quantize(Decimal("0.0001"))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if abs(number) < 10000 else None


def acknowledge(db: Session, user: User, alert: dict, *, assigned_to_user_id: int | None, note: str | None) -> Anomaly:
    """Open → Acknowledged: the alert is stored, with who, when and (optionally) to whom it is assigned."""
    key = fingerprint(alert)
    if db.query(Anomaly).filter(Anomaly.organization_id == user.organization_id, Anomaly.fingerprint == key).first():
        raise HTTPException(409, "This alert has already been acknowledged.")
    if assigned_to_user_id is not None:
        assignee = db.query(User).filter(User.user_id == assigned_to_user_id,
                                         User.organization_id == user.organization_id).first()
        if assignee is None or not assignee.active or assignee.role == "viewer":
            raise HTTPException(422, "Assign the alert to an active member of staff in your organization.")
    row = Anomaly(
        organization_id=user.organization_id, fingerprint=key, anomaly_type=str(alert.get("alert_type"))[:50],
        entity_type=(str(alert["entity_type"])[:50] if alert.get("entity_type") is not None else None),
        entity_id=(str(alert["entity_id"])[:100] if alert.get("entity_id") is not None else None),
        severity=alert.get("severity"), description=alert.get("description"),
        metric_value=_number(alert.get("metric_value")), baseline_value=_number(alert.get("baseline_value")),
        metric=(str(alert["metric"])[:100] if alert.get("metric") is not None else None),
        period=(str(alert["period"])[:50] if alert.get("period") is not None else None),
        run_key=alert.get("run_key"),
        snapshot=alert, status=ACKNOWLEDGED, assigned_to_user_id=assigned_to_user_id,
        acknowledged_by_user_id=user.user_id, acknowledged_at=datetime.now(timezone.utc),
        acknowledgement_note=(note or "").strip() or None,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This alert has already been acknowledged.")
    return row


def resolve(db: Session, user: User, alert_id: int, resolution: str) -> Anomaly:
    """Acknowledged → Resolved, with who, when and the resolution. An Open alert is acknowledged first."""
    row = db.query(Anomaly).filter(Anomaly.anomaly_id == alert_id,
                                   Anomaly.organization_id == user.organization_id).first()
    if row is None:
        raise HTTPException(404, "QC alert not found. An alert is acknowledged before it is resolved.")
    if row.status == RESOLVED:
        raise HTTPException(409, "This alert is already resolved.")
    text = (resolution or "").strip()
    if len(text) < 3:
        raise HTTPException(422, "Say how the alert was resolved.")
    row.status, row.resolved_by_user_id, row.resolved_at, row.resolution = (
        RESOLVED, user.user_id, datetime.now(timezone.utc), text)
    db.flush()
    return row


def normalize(raw: dict, default_metric: str | None = None) -> dict:
    """Normalize legacy/raw chart alerts into QCAlert-compatible shape."""
    metric_name = raw.get("metric") or default_metric or "unknown_metric"
    alert_type = raw.get("alert_type") or raw.get("type") or "chart_alert"

    # Backfill fields required by QCAlert from control-chart artifacts.
    return {
        "alert_type": alert_type,
        "entity_type": raw.get("entity_type") or "system_metric",
        "entity_id": str(raw.get("entity_id") or metric_name),
        # SRS FR8.3: Critical or Warning; an alert kept from before Phase 7f as "info" reads as a warning.
        "severity": "critical" if raw.get("severity") == "critical" else "warning",
        "metric": metric_name,
        "metric_value": raw.get("metric_value", raw.get("value")),
        "baseline_value": raw.get("baseline_value", raw.get("target")),
        "description": raw.get("description")
        or f"{alert_type} detected for {metric_name}",
        "period": raw.get("period"),
        "timestamp": raw.get("timestamp"),
        **{key: raw.get(key) for key in ("entity", "metric_label", "expected_low", "expected_high", "is_rate", "cases",
                                         "continues_to", "run_key")},
        "methods": raw.get("methods") or [], "signals": raw.get("signals") or [], "cautions": raw.get("cautions") or [],
    }


def current_alerts(db: Session, organization_id: int) -> list[dict]:
    """The latest QC run's alerts for the organization, normalised as the QC page lists them (Phase 5b: shared by the QC
    routes and the role homes, which reached into the router before)."""
    from app.services.qc_data import run_organization_qc

    return [normalize(a) for a in run_organization_qc(db, organization_id)["alerts"] if isinstance(a, dict)]
