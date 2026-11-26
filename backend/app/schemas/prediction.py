"""Pydantic schemas for pregnancy prediction API."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict

from app.schemas.rules import FreshOrFrozen, HeatDay, PlainText, Side, WithinAYear


class PredictionInput(BaseModel):
    """Input features for pregnancy prediction.

    These map to the canonical feature set from REQUIREMENTS §3.4.
    Required fields enforce the business rule that prediction cannot run on incomplete ET input.
    """
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    # Numeric features
    cl_measure_mm: float = Field(..., ge=0, le=50, allow_inf_nan=False, description="CL diameter in mm")
    embryo_stage: int = Field(..., ge=1, le=9, description="IETS embryo stage")
    embryo_grade: Optional[int] = Field(None, ge=1, le=3, description="Embryo quality grade, 1 to 3")
    heat_day: Optional[HeatDay] = Field(None, description="Days since heat")
    donor_bw_epd: Optional[float] = Field(None, ge=-50, le=50, allow_inf_nan=False, description="Donor birth weight EPD")
    sire_bw_epd: Optional[float] = Field(None, ge=-50, le=50, allow_inf_nan=False, description="Sire birth weight EPD")
    days_opu_to_et: Optional[int] = Field(None, ge=0, le=3650, description="Days from OPU to ET")
    bc_score: Optional[float] = Field(None, ge=1, le=5, allow_inf_nan=False, description="Body condition score")

    # Categorical features
    cl_side: Side = Field(None, description="CL side: Left or Right")
    protocol_name: Optional[str] = Field(None, description="Synchronization protocol name")
    fresh_or_frozen: FreshOrFrozen = Field(None, description="Embryo preservation: Fresh or Frozen")
    technician_name: Optional[str] = Field(None, description="ET Technician name")
    donor_breed: Optional[str] = Field(None, description="Donor breed")
    semen_type: Optional[str] = Field(None, description="Semen type: Conventional, Sexed, etc.")
    customer_id: Optional[str] = Field(None, description="Customer identifier")

    # Optional: transfer_id for linking prediction to existing record
    transfer_id: Optional[int] = Field(None, description="Link prediction to existing transfer")


class ShapContribution(BaseModel):
    """One input's contribution, for an input this case has, with this case's value (SRS FR5.9)."""

    feature: str
    value: float
    case_value: Optional[str] = None


class ShapExplanation(BaseModel):
    """Feature-contribution explanation for a prediction.

    `method` distinguishes a real SHAP explainer run from the fast linear
    surrogate used by default for calibrated models (see ml/predict.py) —
    the surrogate is accurate for the deployed logistic model but is not
    SHAP, and callers should not present it to users as such.
    """

    base_value: float = 0.0
    contributions: list[ShapContribution] = Field(default_factory=list)
    method: str = Field(
        default="shap",
        description=(
            "'shap' — genuine SHAP explainer output. "
            "'calibrated_linear_surrogate' — coefficients of the calibrated model's "
            "underlying linear estimator times feature deviation; fast and stable, "
            "but an approximation, not SHAP."
        ),
    )
    # SRS FR5.9: which method produced the factors, and whether they are exact or approximate.
    method_label: str = ""
    is_exact: bool = False
    explanation: str = ""


class PredictionOutput(BaseModel):
    """Prediction result with probability, CI, risk band, and SHAP."""

    probability: float = Field(..., description="P(pregnant)")
    probability_percent: float
    # SRS FR5.8: an interval only when computed for the case by a valid method. None today: the model has none.
    confidence_lower: Optional[float] = Field(None, description="Lower bound of a valid 95% interval, if any")
    confidence_upper: Optional[float] = Field(None, description="Upper bound of a valid 95% interval, if any")
    risk_band: str = Field(..., description="Low / Moderate / High")
    uncertainty_level: str
    uncertainty_note: str = ""
    # SRS FR5.22: the inputs not entered, key inputs first; the model used its training defaults for them.
    missing_inputs: list[str] = Field(default_factory=list)
    # SRS FR5.5: the transfer this estimate is for, if any, named by its ET number.
    transfer_id: Optional[int] = None
    transfer_label: Optional[str] = None
    is_ood: bool = False
    ood_reasons: list[str] = Field(default_factory=list)
    similar_cases: list[dict] = Field(default_factory=list)
    plain_language_summary: str
    feature_schema_version: str
    request_id: str
    created_at: datetime
    model_name: str = Field(..., description="Name of model used")
    model_version: str = Field(..., description="Model artifact version")
    model_sha256: Optional[str] = Field(None, description="SHA-256 of the model file that made it (AIG-5)")
    shap_explanation: ShapExplanation = Field(
        default_factory=ShapExplanation,
        description="SHAP feature contributions",
    )
    prediction_id: Optional[int] = Field(None, description="DB prediction_id if persisted")
    # Made after the transfer's outcome was recorded: it never counts in monitoring (FR5.20, migration 031).
    is_retrospective: bool = False
    state: str = "Exploratory"
    # SRS AIG-8 (DEC-107 step 15): the model's own recorded test, with every estimate (app/services/model_verdict.py).
    experimental: bool = True
    evaluation_note: str = ""
    band_note: str = ""
    # SRS FR5.24: the rate it was trained on beside the programme's since (app/services/training_rate.py).
    training_rate: Optional[dict] = None


class FormPredictionInputs(BaseModel):
    """SRS FR5.6 (Phase 4e): what the new-transfer form holds, before it is saved. Every field optional."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    et_date: Optional[WithinAYear] = None
    embryo_id: Optional[int] = None
    protocol_id: Optional[int] = None
    technician_id: Optional[int] = None
    cl_measure_mm: Optional[float] = Field(None, ge=0, le=50)
    bc_score: Optional[float] = Field(None, ge=1, le=5)
    heat_day: Optional[HeatDay] = None
    cl_side: Side = None
    customer_id: Optional[PlainText] = Field(None, max_length=100)


class TransferPredictionInputs(BaseModel):
    """The estimate's inputs as a transfer records them (SRS FR5.6), and what is missing from them (FR5.22). A transfer
    being entered and not saved has no transfer_id: an estimate made from it is not linked and does not count."""

    transfer_id: Optional[int] = None
    transfer_label: str
    inputs: dict
    missing_inputs: list[str] = Field(default_factory=list)
    missing_key_inputs: list[str] = Field(default_factory=list)
    refusal: Optional[str] = None


class ModelInfoResponse(BaseModel):
    """Information about the currently loaded model."""

    model_name: str
    model_version: str
    n_features: int
    best_model_key: str
    feature_schema_version: str = "unknown"
    artifact_integrity_verified: bool = False
    # SRS FR5.3 (Phase 4e): how this model came to be served, and the SHA-256 of its file (AIG-5).
    selected_by: Optional[str] = None
    model_sha256: Optional[str] = None
    training_split: dict = Field(default_factory=dict)
    top_features: list = Field(default_factory=list)


class PredictionHistoryItem(BaseModel):
    """Single prediction history record."""

    prediction_id: int
    transfer_id: Optional[int] = None
    model_name: str
    model_version: Optional[str] = None
    model_sha256: Optional[str] = None  # SRS AIG-5: null for estimates made before migration 047
    probability: float
    confidence_lower: Optional[float] = None
    confidence_upper: Optional[float] = None
    risk_band: Optional[str] = None
    predicted_at: datetime
    shap_json: Optional[dict] = None
    request_id: Optional[str] = None
    uncertainty_level: Optional[str] = None
    is_ood: bool = False
    selected_for_case: bool = False  # the SRS's "used" (FR5.21)
    actual_outcome: Optional[str] = None
    # SRS §3.12.12 (migration 031): Exploratory, Used, Retrospective or Resolved; only Used and Resolved count.
    state: str = "Exploratory"
    is_retrospective: bool = False
    counts_in_monitoring: bool = False
    used_marked_at: Optional[datetime] = None


class PredictionHistoryResponse(BaseModel):
    """List of prediction history records."""

    predictions: list[PredictionHistoryItem]
    total: int


class PredictionOutcomeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    actual_outcome: str = Field(pattern="^(Pregnant|Open)$")


class PredictionSelectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    selected: bool = True





class ModelMetricSet(BaseModel):
    """Holdout metrics for one trained model, exactly as the artifact records them."""

    model_key: str
    display_name: str
    roc_auc: Optional[float] = None
    pr_auc: Optional[float] = None
    brier_score: Optional[float] = None
    accuracy: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1: Optional[float] = None
    confusion_matrix: Optional[dict] = None
    note: Optional[str] = None
    """Any caveat the artifact itself recorded — e.g. that TabPFN was not
    installed and a fallback was trained in its place."""


class ModelPerformanceResponse(BaseModel):
    """Real, artifact-derived model performance.

    Every field comes from the trained artifact's metadata. There is no
    fallback: if an artifact cannot be read the endpoint fails, because a
    plausible-looking number here would be read as the model's actual
    performance by someone deciding whether to trust it.
    """

    available: bool
    model_version: Optional[str] = None
    trained_at: Optional[str] = None
    best_model: Optional[str] = None
    models: list[ModelMetricSet] = []
    n_features: Optional[int] = None
    split: Optional[dict] = None
    shap_top_features: Optional[list] = []
    # The sentence every estimate of this model carries (app/services/model_verdict.py, SRS AIG-8, DEC-107 step 15).
    experimental: Optional[bool] = None
    statement: Optional[str] = None
    band_note: Optional[str] = None
    training_rate: Optional[dict] = None  # SRS FR5.24

    # Honest interpretation, computed rather than asserted.
    discrimination_vs_chance_pct: Optional[float] = None
    is_better_than_chance: Optional[bool] = None
    interpretation: str
    unavailable_reason: Optional[str] = None
