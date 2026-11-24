"""Retrain requests (SRS FR5.15, BR5.15, FR5.24; migration 054, DEC-145).

Considered each time an outcome reaches an estimate, and when an administrator asks. A request is made when the model's
performance drifted (`model_monitoring.drift`), its inputs' distribution shifted (`input_shift`), or the pregnancy rate it
was trained on clearly differs from the programme's since (FR5.24: recalibrate), and at least 20 outcomes have arrived since
the last request. It holds its evidence. Nothing retrains: an administrator acknowledges it, and a retrained model goes
through the registry.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.prediction import Prediction
from app.models.retrain_request import ACKNOWLEDGED, OPEN, RetrainRequest
from app.models.user import User
from app.services import model_monitoring

logger = logging.getLogger(__name__)


def _new_outcomes(db: Session, organization_id: int, since: Optional[datetime]) -> int:
    rows = db.query(Prediction).filter(Prediction.organization_id == organization_id, Prediction.selected_for_case.is_(True),
                                       Prediction.is_retrospective.is_(False),
                                       Prediction.actual_outcome_recorded_at.isnot(None)).all()
    plain = since.replace(tzinfo=None) if since is not None else None
    return sum(1 for p in rows if p.counts_in_monitoring and p.actual_outcome in ("Pregnant", "Open")
               and (plain is None or p.actual_outcome_recorded_at.replace(tzinfo=None) > plain))


def evidence(db: Session, organization_id: int, today: Optional[date] = None) -> list[dict]:
    found = [{"kind": "performance", "model": f["entity_id"], "measure": f["metric_label"], "value": f["metric_value"],
              "baseline": f["baseline_value"], "detail": f["signals"][0].replace("model monitoring: ", "")}
             for f in model_monitoring.drift(db, organization_id, today)["findings"]]
    shift = model_monitoring.input_shift(db, organization_id, today)
    found += [{"kind": "input_shift", "measure": t["input"], "distance": t["distance"], "p_value": t["p_value"],
               "detail": f"{t['input']} differs between the last 30 days ({t['recent']} values) and the 180 before "
                         f"({t['baseline']}): distance {t['distance']:.2f}, p {t['p_value']:.4f}"} for t in shift["shifted"]]
    from app.services import training_rate

    rate = training_rate.current(db, organization_id)
    if rate and rate["differs"]:
        found.append({"kind": "training_rate", "measure": "Pregnancy rate", "detail": rate["statement"]})
    return found


def consider(db: Session, organization_id: int, today: Optional[date] = None) -> tuple[Optional[RetrainRequest], str]:
    """A request, when FR5.15 asks for one; and why there is none otherwise. The caller commits."""
    last = (db.query(RetrainRequest).filter(RetrainRequest.organization_id == organization_id)
            .order_by(RetrainRequest.request_id.desc()).first())
    new = _new_outcomes(db, organization_id, last.created_at if last else None)
    if new < model_monitoring.MIN_NEW_OUTCOMES:
        return None, (f"{new} new outcomes since the last request; {model_monitoring.MIN_NEW_OUTCOMES} are needed."
                      if last else f"{new} outcomes so far; {model_monitoring.MIN_NEW_OUTCOMES} are needed.")
    found = evidence(db, organization_id, today)
    if not found:
        return None, f"{new} new outcomes, and no drift, input shift or change of the pregnancy rate."
    models = sorted({e["model"] for e in found if e.get("model")})
    row = RetrainRequest(organization_id=organization_id, model=(models[0] if models else _served_label())[:150],
                         created_at=datetime.now(timezone.utc), new_outcomes=new, evidence=found, status=OPEN)
    db.add(row)
    db.flush()
    return row, "A request was made."


def _served_label() -> str:
    try:
        from ml.predict import get_predictor
        predictor = get_predictor()
        return f"{predictor.model_name} {predictor.version}"
    except Exception:  # noqa: BLE001 - no model here: the request still says what it found
        return "the pregnancy model"


def consider_quietly(db: Session, organization_id: int) -> None:
    """After an outcome is recorded: never in the way of the outcome itself."""
    try:
        with db.begin_nested():
            consider(db, organization_id)
    except Exception:  # noqa: BLE001
        logger.exception("Whether to ask for a retrain could not be worked out")


def acknowledge(db: Session, user: User, request_id: int, note: str) -> RetrainRequest:
    row = db.query(RetrainRequest).filter(RetrainRequest.request_id == request_id,
                                          RetrainRequest.organization_id == user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Retrain request not found")
    if row.status == ACKNOWLEDGED:
        raise HTTPException(409, "This request is already acknowledged.")
    text = (note or "").strip()
    if len(text) < 5:
        raise HTTPException(422, "Write what is decided about it (5 characters or more).")
    row.status, row.acknowledged_by_user_id, row.acknowledged_at, row.acknowledgement = (
        ACKNOWLEDGED, user.user_id, datetime.now(timezone.utc), text)
    db.flush()
    return row


def listed(db: Session, organization_id: int) -> list[dict]:
    rows = (db.query(RetrainRequest).filter(RetrainRequest.organization_id == organization_id)
            .order_by(RetrainRequest.request_id.desc()).all())
    ids = {r.acknowledged_by_user_id for r in rows if r.acknowledged_by_user_id}
    names = {u.user_id: u.full_name or u.username for u in db.query(User).filter(User.user_id.in_(ids))} if ids else {}
    return [{"request_id": r.request_id, "model": r.model, "created_at": r.created_at, "new_outcomes": r.new_outcomes,
             "evidence": r.evidence, "status": r.status, "acknowledged_by": names.get(r.acknowledged_by_user_id),
             "acknowledged_at": r.acknowledged_at, "acknowledgement": r.acknowledgement} for r in rows]
