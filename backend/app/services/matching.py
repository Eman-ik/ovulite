"""Embryo-recipient matching (SRS Module 11, UC-12; DEC-152).

It recommends and never decides. For a chosen embryo and day:

* **The pool (FR11.8, FR4.15).** The recipients who may receive an embryo that day: available (`recipient_availability`), with no
  other plan, not evaluated Not Recommended, and not recorded without a CL. Everyone left out is listed with the reason. The pool
  and what is recorded about each recipient need no model, so the list is given whether or not ranking is offered.
* **The ranking (FR11.8, FR11.12).** Only when the serving pregnancy model clearly beat chance in its recorded test (the same
  verdict as every estimate, `model_verdict`); otherwise the answer is why not. Each pair is estimated from its own records
  through the estimate's own inputs and refusal (FR5.22); the top `SHORTLIST` are kept, with evidence, estimate and
  uncertainty apart (BR11.4), what is missing (FR11.7) and an out-of-distribution warning (FR11.9).
* **The demonstration (DEC-157).** A server that names a demonstration model (`app/services/demonstration.py`; the demo stack, and no other)
  ranks with it when the served one may not. The page, every ranking and the kept recommendation say so, with its scores.
* **The choice (FR11.5, FR11.10, FR11.11).** The person approves the first, chooses another with a reason, or declines with a
  reason. It is kept and audited. Nothing is planned and no transfer is recorded.

Only these services read the records; nothing runs a query written by a person or a model (FR11.13).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.match_recommendation import MatchRecommendation
from app.models.planned_transfer import PlannedTransfer
from app.models.protocol import Protocol
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.services import demonstration
from app.services.field_checks import transfer_warnings
from app.services.model_verdict import verdict
from app.services.prediction_inputs import INPUT_LABELS, inputs_for_pair, missing_inputs, refusal_for
from app.services.pregnancy_results import PREGNANT, OPEN, normalize_pregnancy_result
from app.services.recipient_availability import recipient_availability, refusals_for
from app.services.embryo_codes import label as embryo_code

SHORTLIST = 5            # Appendix F: the recipients recommended
MOST_SHORTLISTED = 20
EVALUATION_DAYS = 7      # Appendix F: an evaluation this many days before the day, or fewer, is this cycle's (proposed)
USABLE = ("Transferable", "Frozen", "Thawed")
UNAVAILABLE = "matching_unavailable"


# ── Whether ranking is offered (FR11.12) ─────────────────────────────────────

def serving_model():
    """The serving pregnancy model, or None where none is installed."""
    try:
        from ml.predict import get_predictor

        return get_predictor()
    except Exception:
        return None


def ranking() -> tuple[object, dict]:
    """The model recipients are ranked with, and what is said about it: the served one when it beats chance, else the demonstration's, else none."""
    served = serving_model()
    said = availability(served)
    if not said["available"]:
        shown = demonstration.model()
        if shown is not None:
            return shown, {"available": True, "demonstration": True, "roc_auc": shown.metadata["demonstration"]["auc_real_later"],
                           "reason": demonstration.statement(shown, "Ranked")}
    return served, said


def availability(model=None) -> dict:
    """Whether recipients may be ranked, and why not, from the model's own recorded test."""
    model = model if model is not None else serving_model()
    if model is None:
        return {"available": False, "roc_auc": None, "reason": "No pregnancy model is installed on this server, so recipients cannot be ranked (FR11.12)."}
    judged = verdict(getattr(model, "metadata", None))
    if not judged["experimental"]:
        return {"available": True, "roc_auc": judged["roc_auc"], "reason": judged["statement"]}
    auc = judged["roc_auc"]
    tested = f" on {judged['holdout_n']} later transfers" if judged["holdout_n"] else ""
    found = (f"it did no better than chance{tested} (ROC-AUC {auc:.2f}, where 0.50 is a coin toss)" if auc is not None
             else "its recorded test gives no figure")
    return {"available": False, "roc_auc": auc,
            "reason": f"Recipients are not ranked: the serving pregnancy model did not clearly beat chance in its recorded test; {found}. "
            "A ranking from it would be a guess shown as an answer (FR11.12). The eligible recipients are listed below with what is "
            "recorded about each, in no order of merit."}


# ── The embryo ───────────────────────────────────────────────────────────────

def embryo_label(e: Embryo) -> str:
    parents = " × ".join(x for x in (e.donor.tag_id if e.donor else None, e.sire.name if e.sire else None) if x)
    parts = [embryo_code(e), f"stage {e.stage}" if e.stage else None, f"grade {e.grade}" if e.grade else None, e.fresh_or_frozen or None,
             parents or None, e.status]
    return " · ".join(p for p in parts if p)


def _reserved(db: Session, org_id: int) -> tuple[set, dict]:
    plans = db.query(PlannedTransfer.embryo_id, PlannedTransfer.recipient_id, PlannedTransfer.planned_date).filter(
        PlannedTransfer.organization_id == org_id, PlannedTransfer.status == "Planned").all()
    return {p.embryo_id for p in plans}, {p.recipient_id: p.planned_date for p in plans}


def embryos(db: Session, org_id: int) -> list[dict]:
    """The embryos that can be matched: usable, and not reserved for a recipient already."""
    taken, _ = _reserved(db, org_id)
    rows = (db.query(Embryo).options(joinedload(Embryo.donor), joinedload(Embryo.sire))
            .filter(Embryo.organization_id == org_id, Embryo.status.in_(USABLE)).order_by(Embryo.embryo_id.desc()).limit(1000).all())
    return [{"embryo_id": e.embryo_id, "label": embryo_label(e), "status": e.status} for e in rows if e.embryo_id not in taken]


def _embryo(db: Session, org_id: int, embryo_id: int) -> Embryo:
    embryo = (db.query(Embryo).options(joinedload(Embryo.donor), joinedload(Embryo.sire), joinedload(Embryo.ivf_batch))
              .filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == org_id).first())
    if embryo is None:
        raise HTTPException(404, "Embryo not found in your organization")
    if embryo.status not in USABLE:
        raise HTTPException(409, f"Embryo {embryo_code(embryo)} is {embryo.status or 'not ready'}: only a transferable, frozen or thawed embryo is matched.")
    taken, _ = _reserved(db, org_id)
    if embryo_id in taken:
        raise HTTPException(409, f"Embryo {embryo_code(embryo)} is already reserved for a planned transfer (FR4.19).")
    return embryo


# ── The pool (FR11.8, FR4.15) ────────────────────────────────────────────────

def _latest_evaluations(db: Session, org_id: int, on_date: date) -> dict[int, RecipientEvaluation]:
    out: dict[int, RecipientEvaluation] = {}
    for e in (db.query(RecipientEvaluation).filter(RecipientEvaluation.organization_id == org_id, RecipientEvaluation.evaluation_date <= on_date)
              .order_by(RecipientEvaluation.evaluation_date, RecipientEvaluation.evaluation_id)):
        out[e.recipient_id] = e
    return out


def _cycles(db: Session, org_id: int, on_date: date) -> dict[int, tuple]:
    rows = (db.query(SynchronizationEnrollment.recipient_id, Protocol.name, SynchronizationEnrollment.start_date)
            .join(Protocol, Protocol.protocol_id == SynchronizationEnrollment.protocol_id)
            .filter(SynchronizationEnrollment.organization_id == org_id, SynchronizationEnrollment.status == "Active",
                    SynchronizationEnrollment.start_date <= on_date).order_by(SynchronizationEnrollment.start_date).all())
    return {r.recipient_id: (r.name, r.start_date) for r in rows}


def _history(db: Session, org_id: int) -> dict[int, dict]:
    out: dict[int, dict] = defaultdict(lambda: {"transfers": 0, "pregnant": 0, "with_result": 0})
    for recipient_id, result in db.query(ETTransfer.recipient_id, ETTransfer.pc1_result).filter(
            ETTransfer.organization_id == org_id, ETTransfer.recipient_id.isnot(None)):
        row = out[recipient_id]
        row["transfers"] += 1
        read = normalize_pregnancy_result(result)
        row["pregnant"] += read == PREGNANT
        row["with_result"] += read in (PREGNANT, OPEN)
    return out


def _number(value):
    return float(value) if value is not None else None


def pool(db: Session, org_id: int, on_date: date, *, farm: Optional[str] = None, breed: Optional[str] = None, bcs_min: Optional[float] = None,
         bcs_max: Optional[float] = None, recipient_ids: Optional[list[int]] = None) -> dict:
    """The eligible recipients, each with what is recorded about her, and everyone left out with the reason."""
    query = db.query(Recipient).filter(Recipient.organization_id == org_id, Recipient.active.is_(True))
    if farm:
        query = query.filter(Recipient.farm_location == farm)
    if breed:
        query = query.filter(Recipient.breed == breed)
    if recipient_ids:
        query = query.filter(Recipient.recipient_id.in_(recipient_ids))
    evaluations, cycles, history = _latest_evaluations(db, org_id, on_date), _cycles(db, org_id, on_date), _history(db, org_id)
    _, planned = _reserved(db, org_id)
    herd = query.order_by(Recipient.tag_id).all()
    refusals = refusals_for(db, herd, org_id, on_date)  # the whole herd at once: one by one took 6,300 queries (DEC-203)
    eligible, left_out = [], []
    for r in herd:
        e = evaluations.get(r.recipient_id)
        current = e is not None and (on_date - e.evaluation_date).days <= EVALUATION_DAYS
        bcs = _number(e.body_condition_score) if e is not None else None
        why = None
        if r.recipient_id in planned:
            why = f"a transfer is already planned for her on {planned[r.recipient_id].isoformat()}"
        elif e is not None and e.eligibility == "Not Recommended":
            why = f"evaluated Not Recommended on {e.evaluation_date.isoformat()} (FR4.18)"
        elif current and (e.cl_present is False or (e.cl_diameter_mm is not None and float(e.cl_diameter_mm) == 0)):
            why = f"no CL at her evaluation on {e.evaluation_date.isoformat()} (FR4.17)"
        elif (bcs_min is not None or bcs_max is not None) and bcs is None:
            why = "her body condition is not recorded"
        elif (bcs_min is not None and bcs < bcs_min) or (bcs_max is not None and bcs > bcs_max):
            why = f"body condition {bcs:g} is outside the range asked for"
        else:
            why = refusals.get(r.recipient_id)
        if why:
            left_out.append({"recipient_id": r.recipient_id, "tag": r.tag_id, "reason": why})
            continue
        protocol, started = cycles.get(r.recipient_id, (None, None))
        eligible.append({
            "recipient_id": r.recipient_id, "tag": r.tag_id, "farm": r.farm_location, "breed": r.breed, "cow_or_heifer": r.cow_or_heifer,
            "evaluation": None if e is None else {
                "date": e.evaluation_date.isoformat(), "days_before": (on_date - e.evaluation_date).days, "current": current, "cl_side": e.cl_side,
                "cl_mm": _number(e.cl_diameter_mm), "bcs": bcs, "eligibility": e.eligibility},
            "protocol": protocol, "protocol_started": started.isoformat() if started else None, "history": dict(history[r.recipient_id])})
    return {"eligible": eligible, "left_out": left_out}


def filters_offered(db: Session, org_id: int) -> dict:
    def values(column):
        return [v for (v,) in db.query(column).filter(Recipient.organization_id == org_id, Recipient.active.is_(True), column.isnot(None),
                                                      func.trim(column) != "").distinct().order_by(column)]
    return {"farms": values(Recipient.farm_location), "breeds": values(Recipient.breed)}


# ── The ranking (FR11.4, FR11.7 to FR11.9) ───────────────────────────────────

def _pair(embryo: Embryo, row: dict, on_date: date, estrus_date: Optional[date]) -> tuple[dict, list[str]]:
    """The estimate's inputs for this recipient with this embryo, and what is said about their timing."""
    e = row["evaluation"] if row["evaluation"] and row["evaluation"]["current"] else {}
    heat_day = (on_date - estrus_date).days if estrus_date else None
    entered = SimpleNamespace(cl_measure_mm=e.get("cl_mm"), heat_day=heat_day, bc_score=e.get("bcs"), cl_side=e.get("cl_side"), et_date=on_date, customer_id=None)
    warnings = transfer_warnings(SimpleNamespace(embryo=embryo, et_date=on_date, heat_day=heat_day, estrus_date=estrus_date, transfer_side=None,
                                                 cl_side=None, pc1_date=None, fetal_sexing=None))
    return inputs_for_pair(embryo, entered, row["protocol"]), warnings


def _reasons(model, features: dict) -> list[dict]:
    """The inputs that moved this estimate most, and which way (FR11.4)."""
    contributions = (model.predict(features).get("shap_values") or {}).get("contributions", [])
    return [{"input": INPUT_LABELS.get(c["feature"], c["feature"]), "value": c.get("case_value"), "raises": c["value"] > 0} for c in contributions][:6]


def recommend(db: Session, user, embryo_id: int, on_date: date, *, k: int = SHORTLIST, estrus_date: Optional[date] = None, **filters) -> MatchRecommendation:
    model, offered = ranking()
    if not offered["available"]:
        raise HTTPException(409, {"code": UNAVAILABLE, "message": offered["reason"]})
    org_id = user.organization_id
    embryo = _embryo(db, org_id, embryo_id)
    found = pool(db, org_id, on_date, **filters)
    if not found["eligible"]:
        raise HTTPException(422, "No eligible recipient matches these filters. Choose at least one candidate (FR11.8).")
    ranked, left_out = [], list(found["left_out"])
    for row in found["eligible"]:
        features, warnings = _pair(embryo, row, on_date, estrus_date)
        # The estimate needs her CL size and the embryo's stage (PredictionInput), and at most two key inputs missing (FR5.22).
        needed = [INPUT_LABELS[k] for k in ("cl_measure_mm", "embryo_stage") if features.get(k) is None]
        refusal = f"Not estimated: {' and '.join(needed)} not recorded for this cycle" if needed else refusal_for(features)
        if refusal:
            left_out.append({"recipient_id": row["recipient_id"], "tag": row["tag"], "reason": refusal})
            continue
        result = model.predict(features, explain=False)
        ranked.append({
            "recipient_id": row["recipient_id"], "tag": row["tag"], "evidence": row, "timing": warnings,
            "estimate": {"probability": result["probability"], "percent": result["probability_percent"], "band": result["risk_band"]},
            "uncertainty": {"level": result["uncertainty_level"], "note": result.get("uncertainty_note", "")},
            "missing": missing_inputs(features), "out_of_distribution": bool(result.get("is_ood")), "ood_reasons": result.get("ood_reasons", []),
            "inputs": features})
    if not ranked:
        raise HTTPException(422, "None of the eligible recipients has enough recorded for an estimate: " + left_out[-1]["reason"] + ".")
    ranked.sort(key=lambda r: (-r["estimate"]["probability"], r["tag"]))
    # Explained once ranked: only the shortlist is shown with its reasons, and they take most of an estimate's time (DEC-203).
    kept = [{**r, "rank": n, "reasons": _reasons(model, r["inputs"])} for n, r in enumerate(ranked[:k], 1)]
    row = MatchRecommendation(
        organization_id=org_id, embryo_id=embryo_id, planned_for=on_date, pool_size=len(found["eligible"]), left_out=left_out, ranked=kept,
        filters={**{key: value for key, value in filters.items() if value}, "estrus_date": estrus_date.isoformat() if estrus_date else None, "shortlist": k},
        statement=offered["reason"], model_version=getattr(model, "version", None),
        model_name=str(getattr(model, "model_name", "")),
        model_sha256=getattr(model, "model_sha256", None), created_by_user_id=user.user_id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def limitations(row: MatchRecommendation) -> list[str]:
    """FR11.7, FR11.9: what this recommendation does not know, said with it."""
    out = [row.statement, "The estimate's uncertainty cannot be quantified for one case: two recipients a few points apart are not told apart."]
    if row.ranked and row.ranked[0]["out_of_distribution"]:
        out.append("The first recipient is unlike the cases the model learned from: " + "; ".join(row.ranked[0]["ood_reasons"][:3]) + ".")
    not_estimated = [x for x in row.left_out if x["reason"].startswith(("Too many key inputs", "Not estimated"))]
    if not_estimated:
        out.append(f"{len(not_estimated)} eligible recipient{'' if len(not_estimated) == 1 else 's'} could not be estimated: too little is recorded.")
    return out


# ── The choice (FR11.5, FR11.10, FR11.11) ────────────────────────────────────

def decide(db: Session, user, recommendation_id: int, recipient_id: Optional[int], reason: Optional[str]) -> MatchRecommendation:
    row = (db.query(MatchRecommendation).filter(MatchRecommendation.recommendation_id == recommendation_id,
                                                MatchRecommendation.organization_id == user.organization_id).with_for_update().first())
    if row is None:
        raise HTTPException(404, "Recommendation not found")
    if row.status != "Suggested":
        raise HTTPException(409, f"This recommendation was already {row.status.lower()}; a decision is not changed.")
    reason = (reason or "").strip() or None
    rank = None
    if recipient_id is None:
        if reason is None:
            raise HTTPException(422, "Say why none of them is chosen; it is kept as learning data (FR11.11).")
        status = "Declined"
    else:
        rank = next((r["rank"] for r in row.ranked if r["recipient_id"] == recipient_id), None)
        status = "Approved" if rank == 1 else "Overridden"
        if status == "Overridden" and reason is None:
            raise HTTPException(422, "Say why you chose another recipient than the first; it is kept as learning data (FR11.11).")
        if db.query(Recipient.recipient_id).filter(Recipient.recipient_id == recipient_id, Recipient.organization_id == user.organization_id).first() is None:
            raise HTTPException(404, "Recipient not found in your organization")
        refusal, _notice = recipient_availability(db, recipient_id, user.organization_id, row.planned_for)
        if refusal:  # since it was suggested
            raise HTTPException(409, refusal)
    row.status, row.chosen_recipient_id, row.chosen_rank, row.choice_reason = status, recipient_id, rank, reason
    row.decided_by_user_id, row.decided_at = user.user_id, datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row
