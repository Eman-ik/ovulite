"""Pregnancy prediction and grading, checked live (SRS Modules 5 and 6, AIG, SEC-18).

Skipped when no trained pregnancy model is installed: the model file is not part of the repository.
"""
import pytest

from tests.e2e.helpers import known_gap

pytestmark = pytest.mark.e2e

FRESH_LEFT = {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "cl_side": "Left", "fresh_or_frozen": "Fresh",
              "heat_day": 7, "bc_score": 3}
FROZEN_RIGHT = {"cl_measure_mm": 12, "embryo_stage": 6, "embryo_grade": 2, "cl_side": "Right", "fresh_or_frozen": "Frozen",
                "heat_day": 6, "bc_score": 2}


@pytest.fixture(scope="module")
def predict(client, headers):
    if client.get("/predict/model-info", headers=headers["veterinarian"]).status_code != 200:
        pytest.skip("no trained pregnancy model is installed")

    def run(body):
        response = client.post("/predict/pregnancy", headers=headers["veterinarian"], json=body)
        return response
    return run


def test_fr5_25_same_inputs_give_the_same_output(predict):
    first, second = predict(FRESH_LEFT).json(), predict(FRESH_LEFT).json()
    assert (first["probability"], first["confidence_lower"], first["confidence_upper"]) == \
           (second["probability"], second["confidence_lower"], second["confidence_upper"])


@known_gap("FR5.8", "2.4")
def test_fr5_8_interval_is_not_a_fixed_band(predict):
    widths = []
    for body in (FRESH_LEFT, FROZEN_RIGHT):
        result = predict(body).json()
        if result.get("confidence_lower") is None:
            return  # no interval shown: allowed when it cannot be computed honestly
        widths.append(round(result["confidence_upper"] - result["confidence_lower"], 3))
    assert widths[0] != widths[1]


@known_gap("FR5.9", "2.4")
def test_fr5_9_explanation_names_only_entered_features(predict):
    contributions = predict(FRESH_LEFT).json()["shap_explanation"]["contributions"]
    named = " ".join(c["feature"] for c in contributions)
    for absent in ("fresh_or_frozen__Frozen", "cl_side__Right", "technician_name__", "customer_id__", "protocol_name__"):
        assert absent not in named


@known_gap("FR5.22", "2.4")
def test_fr5_22_refuses_when_key_inputs_are_missing(predict):
    assert predict({"cl_measure_mm": 18, "embryo_stage": 7}).status_code == 422


def test_sec18_model_info_shows_no_server_paths(client, headers):
    text = client.get("/grade/model-info", headers=headers["embryologist"]).text
    assert ":\\\\" not in text and "/Users/" not in text and "\\\\Users\\\\" not in text
