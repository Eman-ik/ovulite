"""Pydantic schemas for the embryo grading API.

Note: this module previously defined GradingResult / GradingResultWithHeatmap
for a Grade 1/2/3 + Grad-CAM classifier, removed because the local ET dataset's
"Embryo Grade" column is 482/488 = Grade 1 (no exploitable signal). That gap
is now closed: the 482 images were verified (MD5) to be a published, openly
licensed dataset (Rocha et al. 2017, Scientific Data) which carries real,
varied expert grade labels for those exact images — see
docs/dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md and
ml/grading/real_labels.py. GradePrediction / GradePredictionResponse below
are the restored classifier endpoints, now backed by a real trained model
(ml/grading/train_real_grading.py).
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class GradeProbability(BaseModel):
    """Predicted probability for one grade class."""
    grade: int = Field(..., ge=1, le=3)
    label: str
    probability: float = Field(..., ge=0, le=1)


class GradePredictionResponse(BaseModel):
    """Response from the real, trained embryo grade classifier.

    Trained on Rocha et al. 2017's verified grade labels for these 482
    images (CC0/CC-BY, see DATASET_CARD.md) — NOT on Ovulite's own local
    ET records, which have no usable per-image grade ground truth. See
    `caveats` for what this model does and does not support.
    """
    predicted_grade: int = Field(..., ge=1, le=3, description="1=excellent/good, 2=fair, 3=poor")
    predicted_label: str
    confidence: float = Field(..., ge=0, le=1, description="Softmax probability of the predicted class")
    probabilities: list[GradeProbability]
    model_type: str = "efficientnet_b0_grade_classifier"
    model_version: str
    caveats: list[str] = Field(
        default_factory=lambda: [
            "Experimental decision support, not a diagnosis. Trained on a small "
            "published dataset (Rocha et al. 2017, 479 images), not on Ovulite's "
            "own farm images.",
            "The three embryologists who produced the labels agree unanimously on "
            "58.7% of these images (pairs agree 61 to 82%, kappa 0.411-0.727). The "
            "label needs only two of them, so this is not an upper limit on accuracy.",
            "Does not replace the embryologist's grade. Both are recorded; a "
            "disagreement between them is information, not an error.",
        ]
    )


class ImageUploadResponse(BaseModel):
    """Response from image upload endpoint."""
    image_id: int
    file_path: str
    width_px: int | None = None
    height_px: int | None = None
    warnings: list[str] = []  # SRS FR6.17: the same file for another embryo


# ── Option A: poor against usable (DEC-107 step 14; ml/grading/option_a.py) ──────────────────────────────────────────

class AnswerProbability(BaseModel):
    """The model's probability for one of the two answers."""
    answer: Literal["usable", "poor"]
    label: str
    probability: float = Field(..., ge=0, le=1)


class GraderEvaluation(BaseModel):
    """What the recorded test of the installed model showed (AIG-2: never written by hand, read from its metadata)."""
    question: str
    tested_correct: int
    tested_n: int
    tested_accuracy: float
    tested_interval: list[float]
    always_usable: float
    beats_always_usable: bool
    poor_found: int
    poor_n: int
    usable_found: int
    usable_n: int
    low_confidence_below: float  # the line in use (FR6.4: OVULITE_GRADER_LOW_CONFIDENCE, else the model's own)
    low_confidence_measured_below: Optional[float] = None  # the line the test measured
    low_confidence_correct: Optional[int] = None  # None under another line: not measured there
    low_confidence_n: Optional[int] = None
    three_grade_correct: int
    three_grade_n: int
    three_grade_interval: list[float]
    trained_on: str
    species: str
    label_source: str
    images: int
    fitted_on: int
    chosen: str
    locked_history: str
    trained_at: str


class PartMeasurement(BaseModel):
    name: str
    value: float
    average: float = Field(..., description="The average of the images the grader was fitted on")


class AnswerPart(BaseModel):
    """One part of the embryo and how much it moves the answer (owner, 9 December): its measurements set to the fitted
    images' average, the change in the probability of poor, in percentage points (positive toward poor)."""
    key: str
    label: str
    points: float
    toward: Literal["poor", "usable", "neither"]
    measurements: list[PartMeasurement]


class EmbryoChoice(BaseModel):
    """An embryo the grading page can name, with the details its record gives (owner, 9 December: chosen from a list,
    its day, stage, grade and donor breed taken from the record, never typed)."""
    embryo_id: int
    status: Optional[str] = None
    fresh_or_frozen: Optional[str] = None
    stage: Optional[int] = None
    grade: Optional[int] = None
    embryo_day: Optional[int] = None
    day_basis: Optional[str] = None
    donor_tag: Optional[str] = None
    donor_breed: Optional[str] = None
    opu_date: Optional[str] = None


class PoorUsableResponse(BaseModel):
    """Option A's answer for one image, with the figures its own test gave (FR6.4, FR6.10, AIG-1, AIG-8)."""
    model_config = ConfigDict(protected_namespaces=())

    question: Literal["poor_vs_usable"] = "poor_vs_usable"
    answer: Literal["usable", "poor"]
    answer_label: str
    probability: float = Field(..., ge=0, le=1, description="The model's probability for its own answer")
    probabilities: list[AnswerProbability]
    low_confidence: bool
    model_type: str = "option_a_poor_vs_usable"
    model_version: str
    heatmap_available: bool = True  # POST /grade/embryo/heatmap (FR6.7)
    evaluation: GraderEvaluation
    caveats: list[str]
    # SRS FR6.9 (Phase 2 step 28): the answer as it was kept, with its image, who asked and when.
    assessment_id: int | None = None
    embryo_id: int | None = None
    image_id: int | None = None
    image_sha256: str | None = None
    assessed_by: str | None = None
    assessed_at: datetime | None = None
    # SRS FR6.6, FR6.15, FR6.17, FR6.18 (Phase 7g).
    image_metadata: dict = {}
    image_quality: dict | None = None
    low_confidence_reasons: list[str] = []
    warnings: list[str] = []
    review_flag_id: int | None = None
    # Why this answer (owner, 9 December): each part of the embryo, the one that moves it most first.
    explanation: list[AnswerPart] = []


class GraderHeatmapResponse(BaseModel):
    """Which regions the kept answer rests on, from the model that gave it (SRS FR6.7)."""
    model_config = ConfigDict(protected_namespaces=())

    assessment_id: int
    answer: Literal["usable", "poor"]
    probability: float
    model_version: str
    strongest: float
    weakest: float
    cells: int
    heatmap_image_base64: str
    note: str


class GradingModelInfo(BaseModel):
    """Info about the grader that POST /grade/embryo serves."""
    model_type: str
    backbone: str
    trained: bool
    n_test_cases: int | None = None
    timestamp: str | None = None
    # What it answers and its recorded test, so the screen can say so before grading (FR6.10).
    question: str | None = None
    evaluation: "GraderEvaluation | None" = None


class EmbryoAIAssessmentResponse(BaseModel):
    """A persisted AI assessment, reported beside the manual grade."""

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    assessment_id: int
    embryo_id: int | None = None
    model_name: str
    model_version: str
    # A grade, or for option A an answer, poor or usable (migration 036): exactly one of the two.
    predicted_grade: int | None = None
    answer: str | None = None
    confidence: float
    probabilities: list[GradeProbability] | list[AnswerProbability] | None = None
    # SRS FR6.9: the image (as measured, and the stored copy), who asked and when.
    image_sha256: str | None = None
    image_id: int | None = None
    assessed_by_name: str | None = None
    assessed_at: datetime | None = None


class EmbryoGradeComparison(BaseModel):
    """Manual and AI assessments side by side.

    They are never reconciled into one number. `agrees` is reported so a
    reviewer can find the disagreements, not so the system can resolve them.
    """

    embryo_id: int
    manual_grade: int | None = Field(None, description="embryos.grade — the embryologist's")
    ai_assessments: list[EmbryoAIAssessmentResponse]
    latest_ai_grade: int | None = None
    latest_ai_answer: str | None = Field(None, description="poor or usable, from option A")
    agrees: bool | None = Field(
        None, description="null when either grade is missing"
    )
