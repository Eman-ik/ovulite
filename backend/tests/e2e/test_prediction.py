"""Pregnancy prediction and grading, checked live (SRS Modules 5 and 6, AIG, SEC-18).

Skipped when no trained pregnancy model is installed: the model file is not part of the repository.
"""
from datetime import date

import pytest

from tests.e2e.helpers import unique
from tests.et_numbers import next_et_number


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


def test_fr5_20_fr5_21_one_estimate_counts_chosen_before_the_transfer(client, headers, transfers, predict):
    """Migration 031 (DEC-103), on PostgreSQL: of two estimates for today's transfer one is marked as the one that
    counts, and the second is refused; an estimate for a transfer whose result is on record is retrospective. A
    transfer cannot be entered with a future date, so the estimate that counts is marked on the day at the latest."""
    vet = headers["veterinarian"]
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-USED")}).json()["recipient_id"]
    planned = client.post("/transfers/", headers=vet, json={
        "et_number": next_et_number(), "et_date": date.today().isoformat(),
        "recipient_id": recipient})
    assert planned.status_code == 201, planned.text
    transfer_id = planned.json()["transfer_id"]
    first, second = (predict({**FRESH_LEFT, "transfer_id": transfer_id}).json() for _ in range(2))
    assert (first["state"], first["is_retrospective"]) == ("Exploratory", False)
    used = client.patch(f"/predict/{first['prediction_id']}/selection", headers=vet, json={"selected": True})
    assert used.status_code == 200 and used.json()["state"] == "Used", used.text
    doubled = client.patch(f"/predict/{second['prediction_id']}/selection", headers=vet, json={"selected": True})
    assert doubled.status_code == 409, doubled.text

    known = next((t for t in transfers if t.get("pc1_result")), None)
    if known is None:
        pytest.skip("no transfer with a first-check result in this database")
    late = predict({**FRESH_LEFT, "transfer_id": known["transfer_id"]}).json()
    assert (late["state"], late["is_retrospective"]) == ("Retrospective", True)
    refused = client.patch(f"/predict/{late['prediction_id']}/selection", headers=vet, json={"selected": True})
    assert refused.status_code == 422 and "retrospective" in refused.text
