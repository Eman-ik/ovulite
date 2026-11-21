"""Embryo grading API endpoints.

Provides:
- POST /grade/embryo — upload image → poor or usable (option A, DEC-107 step 14: ml/grading/option_a.py), with the
  figures of the installed model's own recorded test
- POST /grade/embryo-with-heatmap — same, plus a Grad-CAM visual explanation
- GET  /grade/model-info — metadata of the grader that POST /grade/embryo serves
- POST /grade/upload — upload and store an embryo image

The classifiers are trained on a published, openly licensed dataset (Rocha et al. 2017, Scientific Data), byte-identical
to the 482 local images and carrying real expert grade labels; the local ET dataset's `Embryo Grade` column is 482/488
rows = Grade 1, with no exploitable signal. See docs/dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md and
GradePredictionResponse.caveats for what the model does and does not support. The similar-image search that used to
live here was removed from the SRS (FR6.13).
"""


import io
import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    LAB_WRITE_ROLES,
    get_current_user,
    require_role,
)
from app.database import get_db
from app.services import upload_limits
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.user import User
from app.services import grading_record
from app.services.grader_scope import refuse_if_outside
from app.schemas.grading import (
    EmbryoAIAssessmentResponse,
    EmbryoGradeComparison,
    GradePredictionResponse,
    GradePredictionWithHeatmapResponse,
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
    vs 0.192 Grade-2 recall) and is ~30x faster on CPU. The CNN is still used by
    /grade/embryo-with-heatmap, which needs Grad-CAM.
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


def _get_grade_classifier():
    """Lazy-load the singleton grade classifier. Raises on failure (no fake fallback)."""
    from ml.grading.grade_classifier import get_grade_classifier

    return get_grade_classifier()


@router.post("/embryo", response_model=PoorUsableResponse)
async def grade_embryo(
    image: UploadFile = File(..., description="Embryo image (JPEG or PNG, at most 10 MB)"),
    embryo_id: int | None = Form(None, description="The embryo the image shows: one outside what the grader can "
                                                    "assess is refused before the image is measured (FR6.16)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),  # grading is lab work (DEC-82)
):
    """Poor or usable for an uploaded blastocyst image (option A, DEC-107 step 14), with the installed model's own
    test figures. Decision support: it never writes the embryo's grade. Named, an embryo recorded as degenerate or
    not a blastocyst gets 422 ``outside_model`` instead of an answer (FR6.16)."""
    if embryo_id is not None:
        refuse_if_outside(_embryo_of(db, current_user, embryo_id))
    raw_image_bytes = await image.read()
    # Validate (size, decodability) but measure the original pixels. The sanitised re-encode is for storage;
    # putting it before the measurement flipped the grade on 3 of 39 test images.
    stored, width, height = _validate_and_normalize_image(raw_image_bytes)
    classifier, result = _answer(raw_image_bytes)
    evaluation = classifier.evaluation()
    # FR6.9 (Phase 2 step 28): every answer is kept, with or without an embryo named.
    kept = _keep_answer(db, current_user, classifier, result, raw_image_bytes, stored, width, height, embryo_id)
    db.commit()
    db.refresh(kept)
    return PoorUsableResponse(
        answer=result["answer"], answer_label=result["answer_label"], probability=result["probability"],
        probabilities=result["probabilities"], low_confidence=result["low_confidence"],
        model_version=classifier.version, evaluation=evaluation, caveats=_caveats(evaluation),
        assessment_id=kept.assessment_id, embryo_id=kept.embryo_id, image_id=kept.image_id,
        image_sha256=kept.image_sha256, assessed_by=current_user.username, assessed_at=kept.assessed_at,
    )


def _keep_answer(db: Session, user: User, classifier, result: dict, measured: bytes, stored: bytes, width: int,
                 height: int, embryo_id: int | None) -> EmbryoAIAssessment:
    """FR6.9: option A's answer as an assessment, with the model version, the image, the user and the time."""
    image = grading_record.keep_image(db, user, stored, width, height, embryo_id)
    return grading_record.record(
        db, user, model_name="option_a_poor_vs_usable", model_version=classifier.version, measured_bytes=measured,
        image=image, embryo_id=embryo_id, answer=result["answer"], confidence=result["probability"],
        probabilities=result["probabilities"], features=result["features"])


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


@router.post("/embryo-with-heatmap", response_model=GradePredictionWithHeatmapResponse)
async def grade_embryo_with_heatmap(
    image: UploadFile = File(..., description="Embryo image (any file format)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),  # grading is lab work (DEC-82)
):
    """Predict embryo grade and return a Grad-CAM overlay explaining the prediction. Kept like every grading result
    (FR6.9); no such model is installed, so this answers 503."""
    import base64

    raw_image_bytes = await image.read()
    image_bytes, width, height = _validate_and_normalize_image(raw_image_bytes)

    try:
        classifier = _get_grade_classifier()
        result, overlay_bytes = classifier.predict_with_heatmap(image_bytes)
    except (FileNotFoundError, ImportError) as e:
        raise _model_unavailable("Embryo grade classifier", e)
    except Exception:
        logger.exception("Grade prediction with heatmap failed")
        raise HTTPException(500, "Grade prediction failed; the details are in the server log")

    kept = grading_record.record(
        db, current_user, model_name="efficientnet_grade", model_version=classifier.version,
        measured_bytes=image_bytes, image=grading_record.keep_image(db, current_user, image_bytes, width, height),
        predicted_grade=result["predicted_grade"], confidence=result["confidence"],
        probabilities=result["probabilities"])
    db.commit()
    return GradePredictionWithHeatmapResponse(
        assessment_id=kept.assessment_id,
        predicted_grade=result["predicted_grade"],
        predicted_label=result["predicted_label"],
        confidence=result["confidence"],
        probabilities=result["probabilities"],
        model_version=classifier.version,
        heatmap_available=True,
        heatmap_image_base64=base64.b64encode(overlay_bytes).decode("ascii"),
    )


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
    record = grading_record.keep_image(db, current_user, image_bytes, width, height, embryo_id, notes)
    db.commit()
    return ImageUploadResponse(image_id=record.image_id, file_path=record.file_path, width_px=width, height_px=height)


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

    raw_image_bytes = await image.read()
    stored, width, height = _validate_and_normalize_image(raw_image_bytes)
    classifier, result = _answer(raw_image_bytes)
    # Option A answers poor or usable, not a grade (migration 036); kept with its image, user and time (FR6.9).
    assessment = _keep_answer(db, current_user, classifier, result, raw_image_bytes, stored, width, height, embryo_id)
    db.commit()
    db.refresh(assessment)
    return assessment


@router.get("/embryo/{embryo_id}/assessments", response_model=EmbryoGradeComparison)
async def embryo_grade_comparison(
    embryo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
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
        # Poor is grade 3, usable grade 1 or 2; a degenerate grade 4 or no grade is no comparison.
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
