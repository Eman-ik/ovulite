"""No model learns from another model's output unless the combination was validated (SRS AIG-10; Phase 2 step 29).

Ovulite's models produce four kinds of output, each kept apart from the records people enter:

* the pregnancy estimate: ``predictions`` (probability, risk band, interval, explanation, summary);
* the embryo grader: ``embryo_ai_assessments`` (answer or grade, confidence, probabilities), never ``embryos.grade``,
  which is the embryologist's (DEC-112);
* the quality-control detectors: the anomaly score, label and severity they compute, kept in ``anomalies``;
* the literature assistant's answers, which no model trains on.

Every script that fits a model calls :func:`check_training_inputs` with its input columns before fitting; it refuses
any column that is one of those outputs, unless the combination is listed in ``VALIDATED`` with the evaluation against
outcomes that validated it. None has been validated, so ``VALIDATED`` is empty: adding to it is an owner's decision,
with the evaluation recorded beside the entry. A test (``ml/tests/test_model_inputs.py``) fails on a script that fits a
model without calling the check, and on a training input that is a model's output.
"""
from __future__ import annotations

from collections.abc import Iterable

# Column names under which a model's output is kept or passed on, in the database, the CSV exports and the
# detectors' own frames. Matched case-insensitively.
MODEL_OUTPUTS = frozenset({
    # The pregnancy estimate (app/models/prediction.py, /predict answers)
    "probability", "pregnancy_probability", "predicted_probability", "risk_band", "confidence_lower",
    "confidence_upper", "uncertainty_level", "is_ood", "ood_reasons", "shap_json", "plain_language_summary",
    "similar_cases", "selected_for_case", "counts_in_monitoring",
    # The embryo grader (app/models/embryo_ai_assessment.py, /grade answers)
    "predicted_grade", "predicted_label", "answer", "answer_label", "confidence", "probabilities", "low_confidence",
    "latest_ai_grade", "latest_ai_answer",
    # The quality-control detectors (ml/qc/anomaly_detector.py, app/models/anomaly.py)
    "anomaly_score", "anomaly_label", "anomaly_severity", "is_anomaly", "composite_anomaly_score", "metric_value",
    "baseline_value", "severity", "description", "snapshot",
})
# Any column named this way is a model's output too.
OUTPUT_PREFIXES = ("predicted_", "prediction_", "ai_", "grader_", "anomaly_", "model_")

# (the model being trained, the other model's output it may learn from) -> the evaluation against outcomes that
# validated the combination (a document or an experiment record). Empty: no combination has been validated.
VALIDATED: dict[tuple[str, str], str] = {}


class ModelOutputAsInput(ValueError):
    """A training input is another model's output (SRS AIG-10)."""


def is_model_output(column: str) -> bool:
    name = str(column).strip().lower()
    return name in MODEL_OUTPUTS or name.startswith(OUTPUT_PREFIXES)


def model_outputs_in(columns: Iterable[str]) -> list[str]:
    return [str(c) for c in columns if is_model_output(c)]


def check_training_inputs(model: str, columns: Iterable[str]) -> list[str]:
    """Refuse to train ``model`` on another model's output unless that combination is in VALIDATED (AIG-10).

    Returns the columns checked, so a script can call it where it builds its inputs."""
    columns = [str(c) for c in columns]
    refused = [c for c in model_outputs_in(columns) if (model, c.strip().lower()) not in VALIDATED]
    if refused:
        raise ModelOutputAsInput(
            f"{model} would learn from another model's output ({', '.join(refused)}). SRS AIG-10: only a combination "
            "validated against outcomes may, and none is (ml/model_inputs.py, VALIDATED).")
    return columns
