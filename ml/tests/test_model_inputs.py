"""No model learns from another model's output unless the combination was validated (SRS AIG-10; Phase 2 step 29).

Every script that fits a model checks its inputs first (ml/model_inputs.py); every column in which a model's output is
kept is named there, a new column of those tables failing here until someone decides what it is; the training file
and every model's declared inputs hold none; and no combination has been validated, so none is allowed.
"""
import ast
import re
from pathlib import Path

import pandas as pd
import pytest

from ml.config import BINARY_FLAGS, CATEGORICAL_FEATURES, NUMERIC_FEATURES
from ml.model_inputs import VALIDATED, ModelOutputAsInput, check_training_inputs, is_model_output, model_outputs_in

ROOT = Path(__file__).resolve().parents[2]


def _fitting_scripts():
    for path in sorted((ROOT / "ml").rglob("*.py")):
        if "tests" in path.parts or path.name == "model_inputs.py":
            continue
        text = path.read_text(encoding="utf-8")
        if ".fit(" in text:
            yield path, text


def _list_literal(path: Path, name: str) -> list[str]:
    """A list of strings assigned to `name` in a file, read without importing it (its imports need OpenCV)."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets) \
                and isinstance(node.value, ast.List):
            return [ast.literal_eval(e) for e in node.value.elts]
    raise AssertionError(f"{name} not found in {path}")


def _columns(model_file: str) -> set[str]:
    text = (ROOT / model_file).read_text(encoding="utf-8")
    return set(re.findall(r"^\s+(\w+): Mapped\[", text, flags=re.M))


def test_every_script_that_fits_a_model_checks_its_inputs():
    scripts = list(_fitting_scripts())
    assert len(scripts) >= 7, [p.name for p, _ in scripts]
    assert [p.relative_to(ROOT).as_posix() for p, t in scripts if "check_training_inputs(" not in t] == []


def test_another_models_output_is_refused_unless_the_combination_was_validated(monkeypatch):
    for column in ("probability", "pregnancy_probability", "risk_band", "predicted_grade", "answer", "Confidence",
                   "ai_grade", "anomaly_score", "severity"):
        with pytest.raises(ModelOutputAsInput, match="AIG-10"):
            check_training_inputs("pregnancy_experiment", ["cl_measure_mm", column])
    monkeypatch.setitem(VALIDATED, ("pregnancy_experiment", "predicted_grade"), "an evaluation against outcomes")
    assert check_training_inputs("pregnancy_experiment", ["cl_measure_mm", "predicted_grade"])
    with pytest.raises(ModelOutputAsInput):  # validated for that pair only
        check_training_inputs("pregnancy_pipeline", ["cl_measure_mm", "predicted_grade"])


def test_no_combination_has_been_validated():
    assert VALIDATED == {}


def test_every_models_declared_inputs_are_records_not_outputs():
    pregnancy = NUMERIC_FEATURES + ["et_month_number", "et_quarter", "et_dayofweek"] + CATEGORICAL_FEATURES + BINARY_FLAGS
    grader = _list_literal(ROOT / "ml/grading/morphometrics.py", "FEATURE_NAMES")
    quality = _list_literal(ROOT / "ml/qc/features.py", "feature_cols")
    for model, inputs in (("pregnancy", pregnancy), ("option_a_grader", grader), ("qc_isolation_forest", quality),
                          ("protocol_logistic_regression", ["cl_measure_mm", "heat_day", "protocol_Ovsynch"])):
        assert len(inputs) >= 3 and model_outputs_in(inputs) == [], (model, model_outputs_in(inputs))
    # The pregnancy model's embryo grade is the embryologist's: the grader's answer is never written there (DEC-112).
    assert "embryo_grade" in pregnancy and not is_model_output("embryo_grade")


def test_the_training_file_holds_no_models_output():
    header = pd.read_csv(ROOT / "docs/dataset/ovulite_cleaned_et_data.csv", nrows=0).columns
    assert len(header) > 10 and model_outputs_in(header) == []


# What each output table keeps beside its outputs: keys, who and when, the model's name, its inputs, the outcome.
NOT_OUTPUTS = {
    "backend/app/models/prediction.py": {
        "prediction_id", "transfer_id", "model_name", "model_version", "feature_snapshot", "feature_schema_version",
        "request_id", "actual_outcome", "actual_outcome_recorded_at", "predicted_at", "is_retrospective",
        "used_marked_at", "used_marked_by_user_id", "transfer", "used_marked_by"},
    "backend/app/models/embryo_ai_assessment.py": {
        "assessment_id", "embryo_id", "model_name", "model_version", "features", "image_sha256", "image_id",
        "assessed_by_user_id", "assessed_at", "notes", "embryo", "assessed_by", "image", "image_metadata", "image_quality"},
    "backend/app/models/anomaly.py": {
        "anomaly_id", "entity_type", "entity_id", "detected_at", "fingerprint", "metric", "period", "status", "run_key",
        "assigned_to_user_id", "acknowledged_by_user_id", "acknowledged_at", "acknowledgement_note",
        "resolved_by_user_id", "resolved_at", "resolution", "assigned_to", "acknowledged_by", "resolved_by"},
}


@pytest.mark.parametrize("model_file", sorted(NOT_OUTPUTS))
def test_every_column_of_an_output_table_is_named_an_output_or_not(model_file):
    columns = _columns(model_file)
    undecided = sorted(c for c in columns if c not in NOT_OUTPUTS[model_file] and not is_model_output(c))
    assert undecided == [], f"{model_file}: decide whether these are a model's output (ml/model_inputs.py): {undecided}"
