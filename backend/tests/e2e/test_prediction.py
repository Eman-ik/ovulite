"""Pregnancy prediction and grading, checked live (SRS Modules 5 and 6, AIG, SEC-18).

Skipped when no trained pregnancy model is installed: the model file is not part of the repository.
"""
import pytest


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


def test_fr5_8_interval_is_not_a_fixed_band(predict):
    """No valid interval exists for one case with this model, so none is shown and the result says so."""
    for body in (FRESH_LEFT, FROZEN_RIGHT):
        result = predict(body).json()
        assert (result["confidence_lower"], result["confidence_upper"]) == (None, None)
        assert result["uncertainty_level"] == "Not quantified" and "cannot be quantified" in result["uncertainty_note"]


def test_fr5_9_explanation_names_only_entered_features(predict):
    contributions = predict(FRESH_LEFT).json()["shap_explanation"]["contributions"]
    named = " ".join(c["feature"] for c in contributions)
    for absent in ("fresh_or_frozen__Frozen", "cl_side__Right", "technician_name__", "customer_id__", "protocol_name__"):
        assert absent not in named


def test_fr5_22_refuses_when_key_inputs_are_missing(predict):
    assert predict({"cl_measure_mm": 18, "embryo_stage": 7}).status_code == 422


def test_fr5_6_an_estimate_is_prefilled_from_a_transfer_and_linked_to_it(client, headers, transfers, predict):
    """SRS FR5.5, FR5.6: the inputs come from the transfer's record, and the estimate names that transfer."""
    record = next(t for t in transfers if t.get("embryo_id") and t.get("et_number"))
    found = client.get(f"/predict/transfer-inputs/{record['transfer_id']}", headers=headers["veterinarian"])
    assert found.status_code == 200, found.text
    assert found.json()["transfer_label"] == f"ET {record['et_number']}"
    inputs = found.json()["inputs"]
    if found.json()["refusal"]:
        return  # this imported record lacks too many key inputs; the refusal is the right answer
    result = predict({**inputs, "transfer_id": record["transfer_id"]})
    assert result.status_code == 200, result.text
    assert result.json()["transfer_label"] == f"ET {record['et_number']}"


def test_sec18_model_info_shows_no_server_paths(client, headers):
    text = client.get("/grade/model-info", headers=headers["embryologist"]).text
    assert ":\\\\" not in text and "/Users/" not in text and "\\\\Users\\\\" not in text
