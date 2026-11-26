"""Prediction API — POST /predict/pregnancy → P + CI + SHAP (ROADMAP task 2.9).

Loads trained model artifacts and serves real-time pregnancy predictions
with uncertainty estimates and SHAP explanations.
"""

import hashlib
import json
import logging
import sys
import uuid
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ADMIN_ROLES,
    ANALYTICS_ROLES,
    ET_WRITE_ROLES,
    PREDICTION_RUN_ROLES,
    get_current_user,
    require_role,
)
from app.database import get_db
from app.schemas.rules import Written
from app.models.prediction import Prediction
from app.models.user import User
from app.schemas.prediction import (
    FormPredictionInputs,
    ModelMetricSet,
    ModelPerformanceResponse,
    ModelInfoResponse,
    PredictionHistoryItem,
    PredictionHistoryResponse,
    PredictionInput,
    PredictionOutcomeInput,
    PredictionOutput,
    PredictionSelectionInput,
    ShapContribution,
    ShapExplanation,
    TransferPredictionInputs,
)
from app.services.prediction_inputs import (
    INPUT_LABELS,
    inputs_from_form,
    inputs_from_transfer,
    missing_inputs,
    missing_key_inputs,
    refusal_for,
)

# Add project root to path so ml package is importable
_project_root = str(Path(__file__).resolve().parent.parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_predictor():
    """Lazy-load the ML predictor (singleton): a demonstration's, where the server names one (DEC-157), else the served one."""
    from app.services import demonstration

    shown = demonstration.model()
    if shown is not None:
        return shown
    try:
        from ml.predict import get_predictor

        return get_predictor()
    except FileNotFoundError as exc:
        # The exception names server paths (SEC-18), so it stays in the log.
        logger.warning("No trained prediction model: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Prediction is not available: no trained model is installed",
        )
    except Exception as exc:
        logger.error("Failed to load predictor: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Prediction is not available: the model could not be loaded; the details are in the server log",
        )


# Generating a prediction writes a Prediction row, so it is a write path — but
# a different one from recording a clinical fact. PREDICTION_RUN_ROLES includes
# the lab; selection and outcome below stay ET-only. Reads are open to any
# authenticated role.
@router.post("/pregnancy", response_model=PredictionOutput)
def predict_pregnancy(
    input_data: PredictionInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*PREDICTION_RUN_ROLES)),
):
    """Estimate the probability of pregnancy for a transfer.

    Returns the probability, its band, the inputs that were missing (SRS FR5.22) and the factors behind it, for the
    inputs this case has (FR5.9). No interval: none can be computed honestly for one case with this model (FR5.8).
    Refused (422) when more than two of the key inputs are missing. An estimate for a transfer carries its link (FR5.5).
    """
    features = input_data.model_dump(exclude={"transfer_id"}, exclude_none=False)
    refusal = refusal_for(features)
    if refusal:
        raise HTTPException(status_code=422, detail=refusal)
    transfer_label = None
    retrospective = False
    if input_data.transfer_id is not None:
        found = inputs_from_transfer(db, input_data.transfer_id, current_user.organization_id)
        if found is None:
            raise HTTPException(status_code=422, detail="transfer_id does not identify a record in your organization")
        from app.services.transfer_labels import et_label

        transfer_label = et_label(found[0])
        # Made after the outcome was recorded: kept, marked retrospective, never counted (FR5.20).
        retrospective = _outcome_recorded(db, found[0])

    predictor = _get_predictor()
    try:
        result = predictor.predict(features)
    except Exception as exc:
        logger.error("Prediction failed: %s", exc)
        raise HTTPException(status_code=500, detail="Prediction failed; the details are in the server log")

    # The explanation, per input this case has, with its value (FR5.9)
    shap_raw = result.get("shap_values", {})
    rows = shap_raw.get("contributions", [])
    contributions = [ShapContribution(feature=r["feature"], value=r["value"], case_value=r.get("case_value")) for r in rows]
    shap_explanation = ShapExplanation(
        base_value=shap_raw.get("base_value", 0),
        contributions=contributions,
        method=shap_raw.get("method", "shap"),
        method_label=shap_raw.get("method_label", ""),
        is_exact=bool(shap_raw.get("is_exact", False)),
        explanation=shap_raw.get("method_explanation", ""),
    )
    request_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc)

    def described(row):
        return f"{INPUT_LABELS.get(row['feature'], row['feature'])} {row.get('case_value')}"

    positive = [described(r) for r in rows if r["value"] > 0][:3]
    negative = [described(r) for r in rows if r["value"] < 0][:3]
    missing = missing_inputs(features)
    summary = (
        f"Estimated pregnancy probability is {result['probability_percent']:.1f}% ({result['risk_band']} band). "
        "Its uncertainty cannot be quantified for this model."
    )
    if result.get("is_ood"):
        summary += " This case is outside the model's usual training experience and should be interpreted with extra caution."
    if positive:
        summary += f" Inputs raising the estimate: {', '.join(positive)}."
    if negative:
        summary += f" Inputs lowering it: {', '.join(negative)}."
    key_missing = missing_key_inputs(features)
    if key_missing:
        summary += f" Not entered, so the model used its training default: {', '.join(key_missing)}."
    # SRS AIG-8: the model's own recorded test goes first, in the answer and in what is stored (DEC-107 step 15).
    from app.services import demonstration
    from app.services.model_verdict import verdict

    judged = demonstration.verdict(predictor) if demonstration.is_one(predictor) else verdict(getattr(predictor, "metadata", None))
    if judged["experimental"]:
        summary = f"{judged['statement']} {summary}"
    # SRS FR5.24: the rate it was trained on beside the programme's since; a clear difference is said in what is stored.
    from app.services import training_rate

    rate = training_rate.compare(db, current_user.organization_id, getattr(predictor, "metadata", None))
    if rate["differs"]:
        summary += f" {rate['statement']}"

    # Persist prediction to DB
    prediction_record = Prediction(
        transfer_id=input_data.transfer_id,
        organization_id=current_user.organization_id,
        model_name=result["model_name"],
        model_version=result["model_version"],
        model_sha256=getattr(predictor, "model_sha256", None),  # AIG-5: the file that made it
        probability=result["probability"],
        confidence_lower=result["confidence_lower"],
        confidence_upper=result["confidence_upper"],
        risk_band=result["risk_band"],
        shap_json={
            "base_value": shap_raw.get("base_value", 0),
            "contributions": rows,
            "method": shap_raw.get("method", "shap"),
            "method_label": shap_raw.get("method_label", ""),
            "is_exact": bool(shap_raw.get("is_exact", False)),
            "missing_inputs": missing,
        },
        feature_snapshot=features,
        feature_schema_version=result["feature_schema_version"],
        request_id=request_id,
        uncertainty_level=result["uncertainty_level"],
        is_ood=result["is_ood"],
        ood_reasons=result["ood_reasons"],
        similar_cases=result["similar_cases"],
        plain_language_summary=summary,
        is_retrospective=retrospective,
    )
    db.add(prediction_record)
    db.commit()
    db.refresh(prediction_record)

    return PredictionOutput(
        probability=result["probability"],
        probability_percent=result["probability_percent"],
        confidence_lower=result["confidence_lower"],
        confidence_upper=result["confidence_upper"],
        risk_band=result["risk_band"],
        uncertainty_level=result["uncertainty_level"],
        uncertainty_note=result.get("uncertainty_note", ""),
        missing_inputs=missing,
        transfer_id=input_data.transfer_id,
        transfer_label=transfer_label,
        is_ood=result["is_ood"],
        ood_reasons=result["ood_reasons"],
        similar_cases=result["similar_cases"],
        plain_language_summary=summary,
        feature_schema_version=result["feature_schema_version"],
        request_id=request_id,
        created_at=created_at,
        model_name=result["model_name"],
        model_version=result["model_version"],
        model_sha256=prediction_record.model_sha256,
        shap_explanation=shap_explanation,
        prediction_id=prediction_record.prediction_id,
        is_retrospective=prediction_record.is_retrospective,
        state=prediction_record.state,
        experimental=judged["experimental"],
        evaluation_note=judged["statement"],
        band_note=judged["band_note"],
        training_rate=rate,
    )


@router.get("/transfer-inputs/{transfer_id}", response_model=TransferPredictionInputs)
def transfer_inputs(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*PREDICTION_RUN_ROLES)),
):
    """The estimate's inputs as this transfer, its embryo and its recipient record them (SRS FR5.6).

    The screen pre-fills its form from them and sends the transfer_id, so the estimate carries the link (FR5.5).
    """
    found = inputs_from_transfer(db, transfer_id, current_user.organization_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Transfer not found")
    from app.services.transfer_labels import et_label

    transfer, inputs = found
    return TransferPredictionInputs(
        transfer_id=transfer.transfer_id, transfer_label=et_label(transfer), inputs=inputs,
        missing_inputs=missing_inputs(inputs), missing_key_inputs=missing_key_inputs(inputs),
        refusal=refusal_for(inputs),
    )


@lru_cache(maxsize=4)
def _manifest_matches(artifact_dir: str) -> bool:
    """True when every file the artifact manifest lists exists and has its recorded SHA-256.

    Presence alone proves nothing: a swapped model file would still pass it. The answer is cached per process,
    so replaced artifacts are checked again only after a restart.
    """
    base = Path(artifact_dir)
    try:
        files = json.loads((base / "manifest.json").read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return False
    if not files:
        return False
    for name, expected in files.items():
        path = base / name
        if not path.is_file():
            return False
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            return False
    return True


@router.post("/form-inputs", response_model=TransferPredictionInputs)
def form_inputs(payload: FormPredictionInputs, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*PREDICTION_RUN_ROLES))):
    """SRS FR5.6 (Phase 4e): the estimate's inputs from a new transfer's form before it is saved, with its chosen
    embryo, protocol and technician read from their records. Nothing is stored; an estimate made from them is not
    linked to a transfer, so it does not count in monitoring (FR5.21) until one is made from the saved transfer."""
    try:
        inputs = inputs_from_form(db, current_user.organization_id, payload.model_dump())
    except ValueError as refused:  # the message names the field only (SEC-18)
        raise HTTPException(status_code=422, detail=str(refused))
    return TransferPredictionInputs(
        transfer_id=None, transfer_label="the transfer being entered (not saved yet)", inputs=inputs,
        missing_inputs=missing_inputs(inputs), missing_key_inputs=missing_key_inputs(inputs),
        refusal=refusal_for(inputs),
    )


def _selected_by(predictor=None) -> str:
    from app.services import demonstration
    from ml.predict import MODEL_SETTING, configured_version, pinned_version

    if predictor is not None and demonstration.is_one(predictor):  # named by the demo's setting, never by the registry (DEC-157)
        return f"{demonstration.SETTING} ({getattr(predictor, 'version', None)}), on the demo stack only"
    try:
        if pinned_version():
            return f"{MODEL_SETTING}={pinned_version()}"
        return (f"the model registry ({configured_version()})" if configured_version() else
                f"the latest complete model artifact ({MODEL_SETTING} is not set)")
    except FileNotFoundError:
        return f"{MODEL_SETTING} is set to a value that is not a model version name"


@router.get("/model-info", response_model=ModelInfoResponse)
def get_model_info(current_user: User = Depends(get_current_user)):
    """Return information about the currently loaded prediction model."""
    predictor = _get_predictor()
    metadata = predictor.metadata

    return ModelInfoResponse(
        model_name=predictor.model_name,
        model_version=predictor.version,
        n_features=len(predictor.feature_names),
        best_model_key=metadata.get("best_model", "unknown"),
        feature_schema_version=metadata.get("feature_schema_version", "unknown"),
        artifact_integrity_verified=_manifest_matches(str(predictor.artifact_dir)),
        selected_by=_selected_by(predictor),
        model_sha256=getattr(predictor, "model_sha256", None),
        training_split=metadata.get("split", {}),
        top_features=metadata.get("shap_top_features", []),
    )


@router.get("/history", response_model=PredictionHistoryResponse)
def get_prediction_history(
    transfer_id: int | None = Query(None, description="Filter by transfer ID"),
    limit: int = Query(50, ge=1, le=500, description="Maximum number of records"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*PREDICTION_RUN_ROLES)),
):
    """Retrieve prediction history, optionally filtered by transfer_id. Not for the researcher (DEC-146)."""
    query = db.query(Prediction).filter(Prediction.organization_id == current_user.organization_id)
    
    if transfer_id is not None:
        query = query.filter(Prediction.transfer_id == transfer_id)
    
    # Order by most recent first
    query = query.order_by(Prediction.predicted_at.desc())
    
    # Get total count before applying limit
    total = query.count()
    
    # Apply limit
    predictions = query.limit(limit).all()
    
    # Convert to response schema
    items = [
        PredictionHistoryItem(
            prediction_id=pred.prediction_id,
            transfer_id=pred.transfer_id,
            model_name=pred.model_name,
            model_version=pred.model_version,
            model_sha256=pred.model_sha256,
            probability=float(pred.probability),
            confidence_lower=float(pred.confidence_lower) if pred.confidence_lower else None,
            confidence_upper=float(pred.confidence_upper) if pred.confidence_upper else None,
            risk_band=pred.risk_band,
            predicted_at=pred.predicted_at,
            shap_json=pred.shap_json,
            request_id=pred.request_id,
            uncertainty_level=pred.uncertainty_level,
            is_ood=pred.is_ood,
            selected_for_case=pred.selected_for_case,
            actual_outcome=pred.actual_outcome,
            state=pred.state,
            is_retrospective=pred.is_retrospective,
            counts_in_monitoring=pred.counts_in_monitoring,
            used_marked_at=pred.used_marked_at,
        )
        for pred in predictions
    ]
    
    return PredictionHistoryResponse(predictions=items, total=total)


def _outcome_recorded(db: Session, transfer) -> bool:
    """A first-check result, or a pregnancy check that is not voided, is on record for the transfer."""
    from app.models.pregnancy_check import PregnancyCheck

    if transfer.pc1_result is not None:
        return True
    return db.query(PregnancyCheck.check_id).filter(PregnancyCheck.transfer_id == transfer.transfer_id).first() is not None


def _check_used_change(db: Session, prediction: Prediction, selected: bool) -> None:
    """At most one estimate per transfer counts; it is chosen before the transfer and is never retrospective."""
    if selected and prediction.transfer_id is None:
        raise HTTPException(422, "Link the estimate to a transfer first: only an estimate made for a transfer can count "
                                 "(FR5.21).")
    if selected and prediction.is_retrospective:
        raise HTTPException(422, "This estimate was made after the transfer's outcome was recorded. It is "
                                 "retrospective and cannot count (FR5.20).")
    transfer = prediction.transfer
    if transfer is not None and transfer.et_date < date.today():
        raise HTTPException(422, f"The transfer was on {transfer.et_date.isoformat()}: the estimate that counts is "
                                 "chosen before the transfer and does not change after it (FR5.21).")
    if selected:
        other = db.query(Prediction.prediction_id).filter(
            Prediction.transfer_id == prediction.transfer_id, Prediction.selected_for_case.is_(True),
            Prediction.prediction_id != prediction.prediction_id).first()
        if other is not None:
            raise HTTPException(409, f"Estimate {other.prediction_id} already counts for this transfer; unmark it "
                                     "first (FR5.21).")


def _owned_prediction(prediction_id: int, db: Session, user: User) -> Prediction:
    prediction = db.query(Prediction).filter(
        Prediction.prediction_id == prediction_id,
        Prediction.organization_id == user.organization_id,
    ).first()
    if prediction is None:
        raise HTTPException(status_code=404, detail="Prediction not found")
    return prediction


@router.patch("/{prediction_id}/selection", response_model=PredictionHistoryItem)
def select_prediction(prediction_id: int, payload: PredictionSelectionInput, db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    """Mark the estimate that counts for its transfer ("used", FR5.21), or unmark it, before the transfer."""
    prediction = _owned_prediction(prediction_id, db, current_user)
    if payload.selected != prediction.selected_for_case:
        _check_used_change(db, prediction, payload.selected)
        prediction.selected_for_case = payload.selected
        prediction.used_marked_at = datetime.now(timezone.utc) if payload.selected else None
        prediction.used_marked_by_user_id = current_user.user_id if payload.selected else None
    db.commit()
    db.refresh(prediction)
    return PredictionHistoryItem.model_validate(prediction, from_attributes=True)


@router.patch("/{prediction_id}/outcome", response_model=PredictionHistoryItem)
def record_prediction_outcome(prediction_id: int, payload: PredictionOutcomeInput, db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    prediction = _owned_prediction(prediction_id, db, current_user)
    prediction.actual_outcome = payload.actual_outcome
    prediction.actual_outcome_recorded_at = datetime.now(timezone.utc)
    db.flush()
    from app.services import retrain_requests
    retrain_requests.consider_quietly(db, current_user.organization_id)  # SRS FR5.15
    db.commit()
    db.refresh(prediction)
    return PredictionHistoryItem.model_validate(prediction, from_attributes=True)



# Upper edge of the shuffled-label null for this dataset's size (ml/permutation_test.py); one value for the API and
# the dashboard, kept with the verdict every estimate carries (app/services/model_verdict.py, DEC-107 step 15).
from app.services.model_verdict import AUC_CHANCE_CEILING  # noqa: E402


@router.get("/performance", response_model=ModelPerformanceResponse)
def model_performance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ModelPerformanceResponse:
    """Holdout metrics for the deployed artifact, as recorded at training time.

    Deliberately has no fallback. The frontend previously called a
    `/models/performance` route that never existed and silently substituted
    hardcoded metrics (AUC 0.78, accuracy 0.81) on every single load — numbers
    that describe no model, while the real artifact sits at 0.488. If the
    artifact cannot be read, this returns `available: false` with the reason so
    the page can say so, rather than showing a number someone might act on.
    """
    try:
        from ml.predict import get_predictor

        predictor = get_predictor()
        metadata = predictor.metadata or {}
    except Exception as exc:  # pragma: no cover - environment dependent
        # The exception names server paths (SEC-18): it stays in the log.
        logger.warning("Model performance unavailable: %s", exc)
        no_model = isinstance(exc, FileNotFoundError)
        return ModelPerformanceResponse(
            available=False,
            interpretation="No trained model is installed." if no_model else "The model could not be loaded.",
            unavailable_reason="no trained model is installed" if no_model else "the model could not be loaded; the details are in the server log",
        )

    models_meta = metadata.get("models") or {}
    if not models_meta:
        return ModelPerformanceResponse(
            available=False,
            interpretation="The loaded artifact records no model metrics.",
            unavailable_reason="metadata.models is empty",
        )

    sets: list[ModelMetricSet] = []
    for key, entry in models_meta.items():
        metrics = entry.get("calibrated_metrics") or entry.get("holdout_metrics") or {}
        sets.append(
            ModelMetricSet(
                model_key=key,
                display_name=entry.get("name", key),
                roc_auc=metrics.get("roc_auc"),
                pr_auc=metrics.get("pr_auc"),
                brier_score=metrics.get("brier_score"),
                accuracy=metrics.get("accuracy"),
                precision=metrics.get("precision"),
                recall=metrics.get("recall"),
                f1=metrics.get("f1"),
                confusion_matrix=metrics.get("confusion_matrix"),
                note=entry.get("note"),
            )
        )

    best_key = metadata.get("best_model")
    best = next((s for s in sets if s.model_key == best_key), sets[0] if sets else None)
    auc = best.roc_auc if best else None

    if auc is None:
        interpretation = "The artifact records no ROC-AUC for the selected model."
        better = None
        vs_chance = None
    else:
        better = auc >= AUC_CHANCE_CEILING
        vs_chance = round((auc - 0.5) * 200, 1)
        interpretation = (
            f"ROC-AUC {auc:.3f}. "
            + (
                "Above the permutation null for this dataset size, so there is measurable signal."
                if better
                else "This is inside the shuffled-label null measured for this dataset "
                     "(0.501 +/- 0.040), so the model is NOT distinguishable from chance and has "
                     "no demonstrated clinical utility yet. See ml/permutation_test.py."
            )
        )

    return ModelPerformanceResponse(
        available=True,
        model_version=metadata.get("version") or getattr(predictor, "version", None),
        trained_at=metadata.get("created_at"),
        best_model=best_key,
        models=sets,
        n_features=metadata.get("n_features"),
        split=metadata.get("split"),
        shap_top_features=metadata.get("shap_top_features") or [],
        discrimination_vs_chance_pct=vs_chance,
        is_better_than_chance=better,
        interpretation=interpretation,
        **{k: v for k, v in _verdict_of(metadata).items() if k in ("experimental", "statement", "band_note")},
        training_rate=_rate_of(db, current_user, metadata),
    )


def _rate_of(db: Session, user: User, metadata: dict) -> dict:
    from app.services import training_rate

    return training_rate.compare(db, user.organization_id, metadata)


def _verdict_of(metadata: dict) -> dict:
    from app.services import demonstration
    from app.services.model_verdict import verdict

    shown = demonstration.model()  # what makes this server's estimates says what it is (DEC-157); the figures stay the served model's
    return demonstration.verdict(shown) if shown is not None else verdict(metadata)


@router.get("/monitoring")
def model_monitoring(days: int | None = Query(None, ge=1, le=3650), db: Session = Depends(get_db),
                     current_user: User = Depends(get_current_user)) -> dict:
    """SRS FR2.46, FR5.21 (Phase 4b): the model on the cases it was used for, with each outcome as now recorded, so a
    corrected outcome is in it at once. Computed on each request (app/services/model_monitoring.py)."""
    from app.services import model_monitoring as monitoring
    from app.services import training_rate

    org = current_user.organization_id
    return {**monitoring.summary(db, org, days), "windows": monitoring.windows(db, org),
            "drift": monitoring.drift(db, org)["note"], "input_shift": monitoring.input_shift(db, org),
            "training_rate": training_rate.current(db, org)}


# ── SRS FR5.15, FR5.23 (Phase 7g): the registry and the retrain requests, for administrators and researchers (UC-22) ──

class ModelReview(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    review: Written = Field(max_length=4000)
    owner_approval: Written = Field(max_length=1000)


class ModelReason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Written = Field(max_length=2000)


class RequestNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Written = Field(max_length=4000)


def _registered(db: Session, row) -> dict:
    from app.services import model_registry as registry

    db.commit()
    registry.forget_served()
    return next(v for v in registry.listed(db) if v["model_version_id"] == row.model_version_id)


@router.get("/models")
def list_model_versions(db: Session = Depends(get_db), _user: User = Depends(require_role(*ANALYTICS_ROLES))) -> dict:
    """Every registered model version with its evaluation, review and status (FR5.23); newly installed ones are added."""
    from app.services import model_registry as registry

    if registry.sync(db):
        db.commit()
        registry.forget_served()
    return {"versions": registry.listed(db), "pinned": registry.pinned()}


@router.post("/models/{model_version_id}/approve")
def approve_model_version(model_version_id: int, payload: ModelReview, db: Session = Depends(get_db),
                          current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """Candidate to approved: the review of its evaluation and the owner's approval, written down (BR5.15)."""
    from app.services import model_registry as registry

    return _registered(db, registry.approve(db, current_user, model_version_id, payload.review, payload.owner_approval))


@router.post("/models/{model_version_id}/serve")
def serve_model_version(model_version_id: int, payload: ModelReason, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """An approved version serves, or the previous one is restored; running requests finish with the model they have."""
    from app.services import model_registry as registry

    return _registered(db, registry.serve(db, current_user, model_version_id, payload.reason))


@router.post("/models/{model_version_id}/retire")
def retire_model_version(model_version_id: int, payload: ModelReason, db: Session = Depends(get_db),
                         current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    from app.services import model_registry as registry

    return _registered(db, registry.retire(db, current_user, model_version_id, payload.reason))


@router.get("/retrain-requests")
def list_retrain_requests(db: Session = Depends(get_db),
                          current_user: User = Depends(require_role(*ANALYTICS_ROLES))) -> list[dict]:
    from app.services import retrain_requests

    return retrain_requests.listed(db, current_user.organization_id)


@router.post("/retrain-requests/check")
def check_retrain(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """Work out now whether FR5.15 asks for a request, and say why not when it does not."""
    from app.services import retrain_requests

    row, message = retrain_requests.consider(db, current_user.organization_id)
    db.commit()
    return {"request_id": None if row is None else row.request_id, "message": message}


@router.post("/retrain-requests/{request_id}/acknowledge")
def acknowledge_retrain(request_id: int, payload: RequestNote, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    from app.services import retrain_requests

    retrain_requests.acknowledge(db, current_user, request_id, payload.note)
    db.commit()
    return next(r for r in retrain_requests.listed(db, current_user.organization_id) if r["request_id"] == request_id)
