"""Embryo grading API endpoints.

Provides:
- POST /grade/embryo — upload image → poor or usable (option A, DEC-107 step 14: ml/grading/option_a.py), with the
  figures of the installed model's own recorded test
- POST /grade/embryo/heatmap — the regions the answer rests on, from the model that gave it (FR6.7)
- GET  /grade/agreement, /grade/disagreements — the grader beside the embryologist (FR6.18)
- GET  /grade/model-info — metadata of the grader that POST /grade/embryo serves
- POST /grade/upload — upload and store an embryo image

The classifiers are trained on a published, openly licensed dataset (Rocha et al. 2017, Scientific Data), byte-identical
to the 482 local images and carrying real expert grade labels; the local ET dataset's `Embryo Grade` column is 482/488
rows = Grade 1, with no exploitable signal. See docs/dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md and
GradePredictionResponse.caveats for what the model does and does not support. The similar-image search that used to
live here was removed from the SRS (FR6.13).
"""


import hashlib
import io
import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    LAB_READ_ROLES,
    RECORD_ROLES,
    LAB_WRITE_ROLES,
    get_current_user,
    require_role,
)
from app.database import get_db
from app.schemas.rules import Written
from app.services import upload_limits
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.user import User
from app.services import controlled_lists, grader_review, grading_choices, grading_record, review_flags
from app.services.grader_scope import refuse_if_outside, refuse_if_stated_outside
from app.services import embryo_codes
from app.schemas.grading import (
    EmbryoAIAssessmentResponse,
    EmbryoChoice,
    EmbryoGradeComparison,
    GraderHeatmapResponse,
    GradingModelInfo,
    ImageUploadResponse,
    PoorUsableResponse,
)

from ml.grading.morphometrics import BlastocystNotFound

logger = logging.getLogger(__name__)
router = APIRouter()

# Add project root to sys.path so ml package is importable
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

_MAX_IMAGE_BYTES = upload_limits.IMAGE_MAX_BYTES  # SRS Appendix F, SEC-8: 10 MB


def _unavailable_reason(error: Exception) -> str:
    """Why a model cannot be used, in fixed words: the exception itself names server paths (SEC-18)."""
    from ml.grading.option_a import ModelMismatch

    if isinstance(error, ImportError):
        return "its software cannot run on this server"
    if isinstance(error, ModelMismatch):
        return "the installed model does not match its recorded evaluation"
    return "no trained model is installed"


def _model_unavailable(model: str, error: Exception) -> HTTPException:
    logger.warning("%s not available: %s", model, error)
    return HTTPException(503, f"{model} not available: {_unavailable_reason(error)}")


def _validate_and_normalize_image(image_bytes: bytes) -> tuple[bytes, int, int]:
    """Validate image bytes and normalize output while stripping metadata.

    Returns normalized image bytes, width, and height.
    """
    if len(image_bytes) == 0:
        raise HTTPException(400, "Empty image file")
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image too large (max 10MB)")  # SEC-8: refused before it is decoded

    try:
        from PIL import Image as PILImage

        # Ensure decoder is initialized and can read uploaded formats.
        PILImage.init()

        with PILImage.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            width, height = rgb.size

        # Re-encode to strip EXIF and other metadata.
        sanitized = io.BytesIO()
        rgb.save(sanitized, format="JPEG", quality=95)
        sanitized_bytes = sanitized.getvalue()
        return sanitized_bytes, width, height
    except ImportError:
        logger.exception("Pillow is not installed; cannot process uploaded image")
        raise HTTPException(500, "Image processing backend is unavailable")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Invalid image file")


def _get_tabular_classifier():
    """Lazy-load the morphometric grader now served by POST /grade/embryo.

    It beats the CNN on the same held-out split (0.597 vs 0.542 accuracy, 0.385
    vs 0.192 Grade-2 recall) and is ~30x faster on CPU.
    """
    from ml.grading.tabular_predict import get_tabular_classifier

    return get_tabular_classifier()


def _get_option_a():
    """The poor-or-usable grader (option A), with its recorded evaluation. Raises when it cannot be used."""
    from ml.grading.option_a import get_option_a_classifier

    return get_option_a_classifier()


def _caveats(evaluation: dict) -> list[str]:
    """What the answer is and is not, from the installed model's own figures (AIG-1, AIG-2, AIG-8, FR6.10)."""
    lo, hi = evaluation["tested_interval"]
    lo3, hi3 = evaluation["three_grade_interval"]
    return [
        "Decision support, not a diagnosis. It answers poor (grade 3) or usable (grade 1 or 2), not a grade; "
        "whether grades 1 and 2 are both usable is still for the vet team to confirm.",
        f"Trained and tested on a published set of expert-graded {evaluation['species']} blastocyst images "
        "(Rocha et al. 2017), not on this programme's embryos or microscope: how it does on them is not known yet.",
        f"Tested once on {evaluation['tested_n']} images it had not seen: {evaluation['tested_correct']} right "
        f"({evaluation['tested_accuracy']:.0%}, 95% range {lo:.0%} to {hi:.0%}); always answering usable would "
        f"have been right {evaluation['always_usable']:.0%}. On three grades the same measurements gave "
        f"{evaluation['three_grade_correct']} of {evaluation['three_grade_n']} ({lo3:.0%} to {hi3:.0%}).",
        "It never changes the embryologist's grade; both are kept.",
    ]


@router.post("/embryo", response_model=PoorUsableResponse)
async def grade_embryo(
    image: UploadFile = File(..., description="Embryo image (JPEG or PNG, at most 10 MB)"),
    embryo_id: int | None = Form(None, description="The embryo the image shows: one outside what the grader can "
                                                    "assess is refused before the image is measured (FR6.16)"),
    embryo_day: int | None = Form(None, ge=6, le=8, description="Day of culture, 6 to 8 (FR6.6)"),
    stage: int | None = Form(None, ge=1, le=9, description="IETS stage (FR6.6)"),
    manual_grade: int | None = Form(None, ge=1, le=3, description="The embryologist's own grade (FR6.6)"),
    donor_breed: str | None = Form(None, max_length=80, description="Donor breed (FR6.6)"),
    culture_medium: str | None = Form(None, max_length=120, description="Culture medium, from its list (FR6.6)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),  # grading is lab work (DEC-82)
):
    """Poor or usable for an uploaded blastocyst image (option A, DEC-107 step 14), with the installed model's own
    test figures. Decision support: it never writes the embryo's grade. Named, an embryo recorded as discarded or
    not a blastocyst gets 422 ``outside_model`` instead of an answer (FR6.16). A blurred, dark or wrongly magnified image
    is refused or its answer is low confidence, with the reason (FR6.15)."""
    metadata = {"embryo_day": embryo_day, "stage": stage, "manual_grade": manual_grade,
                "donor_breed": (donor_breed or "").strip() or None,
                "culture_medium": controlled_lists.checked(db, current_user.organization_id, "culture_medium", culture_medium)}
    metadata = {k: v for k, v in metadata.items() if v is not None}
    embryo = _embryo_of(db, current_user, embryo_id) if embryo_id is not None else None
    if embryo is not None:
        refuse_if_outside(embryo)
        # The embryo's own record fills what was not entered (owner, 9 December): the page sends none of these for a
        # chosen embryo, so what is kept with the image is what its record says.
        recorded = grading_choices.describe(db, [embryo])[0]
        for key, value in (("embryo_day", recorded["embryo_day"]), ("stage", recorded["stage"]),
                           ("manual_grade", recorded["grade"]), ("donor_breed", recorded["donor_breed"])):
            if value is not None:
                metadata.setdefault(key, value)
    refuse_if_stated_outside(stage)
    graded = _grade(db, current_user, await image.read(), embryo, metadata)
    db.commit()
    kept, result, classifier = graded["assessment"], graded["result"], graded["classifier"]
    db.refresh(kept)
    evaluation = classifier.evaluation()
    return PoorUsableResponse(
        answer=result["answer"], answer_label=result["answer_label"], probability=result["probability"],
        probabilities=result["probabilities"], low_confidence=result["low_confidence"],
        low_confidence_reasons=graded["low_confidence_reasons"],
        model_version=classifier.version, evaluation=evaluation, caveats=_caveats(evaluation),
        assessment_id=kept.assessment_id, embryo_id=kept.embryo_id, image_id=kept.image_id,
        image_sha256=kept.image_sha256, assessed_by=current_user.username, assessed_at=kept.assessed_at,
        image_metadata=metadata, image_quality=graded["quality"], warnings=graded["warnings"],
        review_flag_id=graded["flag"].flag_id if graded["flag"] is not None else None,
        explanation=result.get("explanation", []),
    )


@router.get("/embryos", response_model=list[EmbryoChoice])
def embryos_to_grade(search: str | None = Query(None, max_length=50, description="An embryo ID or part of a donor tag"),
                     db: Session = Depends(get_db),
                     current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """The newest embryos the grader can assess (at most 100), each with the day, stage, grade and donor breed its record
    gives (owner, 9 December): the grading page chooses from these instead of typing an ID."""
    return grading_choices.choices(db, current_user.organization_id, search)


def _image_quality(image_bytes: bytes) -> dict | None:
    """FR6.15: refused (422) when the image lies far outside what the grader was tested on; None when it cannot be judged
    here (its reference or its software is missing)."""
    from ml.grading import image_quality

    try:
        quality = image_quality.check(image_bytes)
    except BlastocystNotFound:
        return None  # the grader itself refuses it, with its own words
    except (OSError, ImportError, KeyError, ValueError):
        logger.exception("Image quality could not be judged")
        return None
    if quality["verdict"] == "refused":
        raise HTTPException(422, {"code": "image_refused", "message": "This image cannot be graded: "
                                  + " and ".join(quality["reasons"]) + ". Take it again and send the new one; nothing was kept."})
    return quality


def _differences(embryo: Embryo | None, metadata: dict) -> list[str]:
    """What was entered with the image and does not match the embryo's own record (FR6.6)."""
    if embryo is None:
        return []
    return [f"The {what} entered ({metadata[key]}) is not the one on embryo {embryo_codes.label(embryo)}'s record ({recorded}); both are "
            "kept, and the record is unchanged."
            for key, what, recorded in (("stage", "stage", embryo.stage), ("manual_grade", "grade", embryo.grade))
            if key in metadata and recorded is not None and metadata[key] != recorded]


def _grade(db: Session, user: User, raw: bytes, embryo: Embryo | None, metadata: dict | None = None) -> dict:
    """One image graded and kept (FR6.9) with what was entered (FR6.6), how it measured (FR6.15), the same file's other
    embryo (FR6.17) and the disagreement flag (FR6.18). The caller commits."""
    metadata = metadata or {}
    embryo_id = embryo.embryo_id if embryo is not None else None
    # Validate (size, decodability) but measure the original pixels. The sanitised re-encode is for storage;
    # putting it before the measurement flipped the grade on 3 of 39 test images.
    stored, width, height = _validate_and_normalize_image(raw)
    quality = _image_quality(raw)
    classifier, result = _answer(raw)
    reasons = [f"The image is unusual: {reason}." for reason in (quality or {}).get("reasons", [])]
    if reasons:
        result = {**result, "low_confidence": True}
    warnings = grader_review.same_image_elsewhere(db, user.organization_id, embryo_id, hashlib.sha256(raw).hexdigest(),
                                                  hashlib.sha256(stored).hexdigest())
    assessment = _keep_answer(db, user, classifier, result, raw, stored, width, height, embryo_id, metadata, quality)
    flag = grader_review.flag_if_far(db, user.organization_id, embryo, assessment, metadata.get("manual_grade"))
    return {"assessment": assessment, "result": result, "classifier": classifier, "quality": quality,
            "low_confidence_reasons": reasons, "warnings": warnings + _differences(embryo, metadata), "flag": flag}


@router.post("/embryo/heatmap", response_model=GraderHeatmapResponse)
async def grader_heatmap(
    image: UploadFile = File(..., description="The image that was graded"),
    assessment_id: int = Form(..., description="The kept answer to explain"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """SRS FR6.7: the regions a kept answer rests on, from the model that gave it: the very file it measured and the same
    model version, or it is refused. It explains that answer; nothing is kept or changed."""
    import base64

    raw = await image.read()
    if len(raw) > _MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image too large (max 10MB)")
    kept = db.query(EmbryoAIAssessment).filter(EmbryoAIAssessment.assessment_id == assessment_id,
                                               EmbryoAIAssessment.organization_id == current_user.organization_id).first()
    if kept is None or kept.answer is None:
        raise HTTPException(404, "Assessment not found")
    if kept.image_sha256 != hashlib.sha256(raw).hexdigest():
        raise HTTPException(409, "This is not the image that answer measured.")
    from ml.grading.option_a import ModelMismatch
    from ml.grading.occlusion import explain

    try:
        classifier = _get_option_a()
    except (FileNotFoundError, ImportError, ModelMismatch) as e:
        raise _model_unavailable("Embryo grader", e)
    if classifier.version != kept.model_version:
        raise HTTPException(409, "That answer came from another model version, which is not installed, so it cannot be explained.")
    try:
        found = explain(classifier, raw, kept.answer)
    except BlastocystNotFound as e:
        raise HTTPException(422, f"No blastocyst could be located in this image ({e}).")
    except Exception:
        logger.exception("The grader's heatmap failed")
        raise HTTPException(500, "The heatmap failed; the details are in the server log")
    return GraderHeatmapResponse(
        assessment_id=kept.assessment_id, answer=kept.answer, probability=found["probability"], model_version=classifier.version,
        strongest=found["strongest"], weakest=found["weakest"], cells=len(found["cells"]),
        heatmap_image_base64=base64.b64encode(found["image_jpeg"]).decode("ascii"),
        note=(f"Each of {len(found['cells'])} parts of the embryo was covered in turn and the same model answered again. Where the "
              f"colour is strongest, covering that part lowers the probability of this answer by {found['strongest'] * 100:.1f} points. "
              "It shows what this answer rests on, not what is wrong with the embryo.")
        if found["strongest"] > 0 else
        "Covering no part of the embryo lowers the probability of this answer, so no region is marked.")


def _keep_answer(db: Session, user: User, classifier, result: dict, measured: bytes, stored: bytes, width: int,
                 height: int, embryo_id: int | None, metadata: dict | None = None,
                 quality: dict | None = None) -> EmbryoAIAssessment:
    """FR6.9: option A's answer as an assessment, with the model version, the image, the user and the time."""
    image = grading_record.keep_image(db, user, stored, width, height, embryo_id)
    return grading_record.record(
        db, user, model_name="option_a_poor_vs_usable", model_version=classifier.version, measured_bytes=measured,
        image=image, embryo_id=embryo_id, answer=result["answer"], confidence=result["probability"],
        probabilities=result["probabilities"], features=result["features"], image_metadata=metadata or None,
        image_quality=quality)


def _embryo_of(db: Session, user: User, embryo_id: int) -> Embryo:
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id,
                                     Embryo.organization_id == user.organization_id).first()
    if embryo is None:
        raise HTTPException(404, "Embryo not found")
    return embryo


def _answer(image_bytes: bytes):
    """The installed option A grader and its answer for these bytes, or the fixed refusal."""
    from ml.grading.option_a import ModelMismatch

    try:
        classifier = _get_option_a()
        return classifier, classifier.predict(image_bytes)
    except BlastocystNotFound as e:
        # A specific, actionable failure: the framing is wrong, not the model.
        raise HTTPException(
            422,
            f"No blastocyst could be located in this image ({e}). It should show a "
            "single, roughly centred embryo filling a good part of the frame.",
        )
    except (FileNotFoundError, ImportError, ModelMismatch) as e:
        raise _model_unavailable("Embryo grader", e)
    except Exception:
        logger.exception("Grading failed")
        raise HTTPException(500, "Grading failed; the details are in the server log")


@router.get("/model-info", response_model=GradingModelInfo)
async def grading_model_info(_current_user: User = Depends(get_current_user)):
    """Describe the model that POST /grade/embryo actually serves, with its recorded test (FR6.10, AIG-2).

    This once reported a similarity index that graded nothing. Naming the wrong model here is how one model's
    metrics end up attributed to another; the figures come from the installed model's own metadata, whose
    checksum must match the model file."""
    from ml.grading.option_a import ModelMismatch

    try:
        classifier = _get_option_a()
    except (FileNotFoundError, ImportError, ModelMismatch) as exc:
        logger.warning("Grading model info: %s", exc)
        return GradingModelInfo(
            model_type=f"poor-or-usable grader (unavailable: {_unavailable_reason(exc)})",
            backbone="none",
            trained=False,
            n_test_cases=None,
            timestamp=None,
        )
    except Exception:
        logger.exception("Failed to get grading model info")
        raise HTTPException(500, "Grading model information could not be read; the details are in the server log")

    evaluation = classifier.evaluation()
    chosen = evaluation["chosen"].split(". ", 1)[-1]
    return GradingModelInfo(
        model_type=f"poor against usable (option A): {chosen}",
        backbone="36 measurements of the image (ml/grading/morphometrics.py)",
        trained=True,
        n_test_cases=evaluation["tested_n"],
        timestamp=classifier.version,
        question=evaluation["question"],
        evaluation=evaluation,
    )


@router.post("/upload", response_model=ImageUploadResponse)
async def upload_embryo_image(
    image: UploadFile = File(..., description="Embryo image (any file format)"),
    embryo_id: int | None = Form(None, description="Optional embryo ID to link to"),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Upload and store an embryo image for later review: the file (without its metadata) and its record.

    It used to set no organization, so the record's insert always failed and the failure was hidden behind an
    image_id of 0 (Phase 2 step 28). A failure is now an error."""
    raw_image_bytes = await image.read()
    image_bytes, width, height = _validate_and_normalize_image(raw_image_bytes)
    if embryo_id is not None:
        _embryo_of(db, current_user, embryo_id)
    warnings = grader_review.same_image_elsewhere(db, current_user.organization_id, embryo_id,
                                                  stored_sha256=hashlib.sha256(image_bytes).hexdigest())  # FR6.17
    record = grading_record.keep_image(db, current_user, image_bytes, width, height, embryo_id, notes)
    db.commit()
    return ImageUploadResponse(image_id=record.image_id, file_path=record.file_path, width_px=width, height_px=height,
                               warnings=warnings)


@router.post("/embryo/{embryo_id}", response_model=EmbryoAIAssessmentResponse)
async def grade_and_record(
    embryo_id: int,
    image: UploadFile = File(..., description="Embryo image"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Grade an image and record the result against an embryo.

    Writes a row in ``embryo_ai_assessments`` and never touches
    ``embryos.grade``, which is the embryologist's own assessment. The SRS
    requires the two to stay independent: a model that edited the human record
    would make every later comparison between them meaningless.

    Assessments accumulate rather than replace, so re-grading after a model
    change leaves both results readable.
    """
    embryo = (
        db.query(Embryo)
        .filter(
            Embryo.embryo_id == embryo_id,
            Embryo.organization_id == current_user.organization_id,
        )
        .first()
    )
    if embryo is None:
        raise HTTPException(404, "Embryo not found")
    refuse_if_outside(embryo)  # FR6.16: nothing is measured or recorded for an embryo outside the grader's scope
    # Option A answers poor or usable, not a grade (migration 036); kept with its image, user and time (FR6.9).
    graded = _grade(db, current_user, await image.read(), embryo)
    db.commit()
    db.refresh(graded["assessment"])
    return graded["assessment"]


@router.get("/embryo/{embryo_id}/assessments", response_model=EmbryoGradeComparison)
async def embryo_grade_comparison(
    embryo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*RECORD_ROLES)),
):
    """The embryologist's grade and every AI assessment, side by side.

    Deliberately not reconciled into one number. ``agrees`` is reported so a
    reviewer can find disagreements, not so the system can resolve them.
    """
    embryo = (
        db.query(Embryo)
        .filter(
            Embryo.embryo_id == embryo_id,
            Embryo.organization_id == current_user.organization_id,
        )
        .first()
    )
    if embryo is None:
        raise HTTPException(404, "Embryo not found")

    assessments = (
        db.query(EmbryoAIAssessment)
        .filter(
            EmbryoAIAssessment.embryo_id == embryo_id,
            EmbryoAIAssessment.organization_id == current_user.organization_id,
        )
        .order_by(EmbryoAIAssessment.assessed_at.desc())
        .all()
    )
    latest = assessments[0] if assessments else None
    agrees = None
    if latest is not None and latest.answer is not None:
        # Poor is grade 3, usable grade 1 or 2; no grade is no comparison.
        manual = {1: "usable", 2: "usable", 3: "poor"}.get(embryo.grade)
        agrees = None if manual is None else manual == latest.answer
    elif latest is not None and latest.predicted_grade is not None and embryo.grade is not None:
        agrees = latest.predicted_grade == embryo.grade
    return EmbryoGradeComparison(
        embryo_id=embryo_id,
        manual_grade=embryo.grade,
        ai_assessments=assessments,
        latest_ai_grade=latest.predicted_grade if latest else None,
        latest_ai_answer=latest.answer if latest else None,
        agrees=agrees,
    )


# ── The grader beside the embryologist (SRS FR6.18; Phase 7g) ────────────────────────────────────────────────────────

class DisagreementAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    answer: Written = Field(min_length=3, max_length=4000)


@router.get("/agreement")
def grader_agreement(db: Session = Depends(get_db),
                     current_user: User = Depends(require_role(*LAB_READ_ROLES, "researcher"))) -> dict:
    """How often the grader and the embryologist agree, by month (FR6.18)."""
    return grader_review.agreement(db, current_user.organization_id)


@router.get("/disagreements")
def grader_disagreements(db: Session = Depends(get_db),
                         current_user: User = Depends(require_role(*LAB_READ_ROLES))) -> list[dict]:
    """The embryos flagged because the two differ by two grades, Open first (FR6.18)."""
    return grader_review.disagreements(db, current_user.organization_id)


@router.post("/disagreements/{flag_id}/answer")
def answer_disagreement(flag_id: int, payload: DisagreementAnswer, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*LAB_WRITE_ROLES))) -> dict:
    """The laboratory's answer to a flag of its own; an administrator closes it in the review queue. An administrator's
    own answer closes it at once (DEC-170)."""
    flag = review_flags.owned(db, current_user, flag_id)
    if flag.kind != grader_review.KIND:
        raise HTTPException(404, "Review flag not found")
    review_flags.answer(db, current_user, flag_id, payload.answer)
    db.commit()
    return next(f for f in grader_review.disagreements(db, current_user.organization_id) if f["flag_id"] == flag_id)
