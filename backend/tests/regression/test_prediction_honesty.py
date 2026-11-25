"""Regression: what the pregnancy estimate claimed beyond its model (PLAN step 2.4).

QA on 1 November: every interval was the estimate plus or minus about 0.09 whatever was entered (FR5.8); a Fresh
embryo's explanation named "Frozen", the right CL side and a technician, client and protocol nobody entered (FR5.9);
CL size and stage alone returned 18.2% with no word about the missing inputs (FR5.22); the screen never sent the
transfer, so no estimate could be judged against its outcome (FR5.5); and the performance endpoint put the loader's
exception text, with server paths, into its response (FR5.26, SEC-18).
"""
from datetime import date

import pytest

from app.models import Donor, Embryo, ETTransfer, Prediction, Protocol, Technician
from tests.et_numbers import next_et_number

FRESH_LEFT = {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "cl_side": "Left", "fresh_or_frozen": "Fresh",
              "heat_day": 7, "bc_score": 3}
FROZEN_RIGHT = {"cl_measure_mm": 12, "embryo_stage": 6, "embryo_grade": 2, "cl_side": "Right", "fresh_or_frozen": "Frozen",
                "heat_day": 6, "bc_score": 2, "protocol_name": "CIDR"}


def _predict(client, headers, body):
    response = client.post("/predict/pregnancy", headers=headers, json=body)
    if response.status_code == 503:
        pytest.skip("no trained pregnancy model in this checkout (model files are not in git, PLAN 6.1)")
    return response


def test_fr5_8_no_fixed_noise_interval(client, auth_headers):
    for body in (FRESH_LEFT, FROZEN_RIGHT):
        result = _predict(client, auth_headers, body)
        assert result.status_code == 200, result.text
        data = result.json()
        assert (data["confidence_lower"], data["confidence_upper"], data["uncertainty_level"]) == (None, None, "Not quantified")


def test_fr5_9_explanation_names_only_this_cases_inputs_with_their_values(client, auth_headers):
    result = _predict(client, auth_headers, FRESH_LEFT)
    assert result.status_code == 200, result.text
    contributions = result.json()["shap_explanation"]["contributions"]
    assert contributions
    named = {c["feature"]: c["case_value"] for c in contributions}
    assert set(named) <= set(FRESH_LEFT), named  # nothing the case does not have: no technician, client or protocol
    assert all("__" not in feature for feature in named)
    assert named.get("fresh_or_frozen") in (None, "Fresh") and named.get("cl_side") in (None, "Left")
    for feature, value in named.items():
        assert value == str(FRESH_LEFT[feature]), (feature, value)


def test_fr5_22_three_missing_key_inputs_are_refused_and_named(client, auth_headers):
    refused = client.post("/predict/pregnancy", headers=auth_headers,
                          json={"cl_measure_mm": 18, "embryo_stage": 7, "fresh_or_frozen": "Unknown"})
    assert refused.status_code == 422
    assert refused.json()["detail"].startswith("Too many key inputs are missing to estimate: fresh or frozen, protocol, heat day")


def test_fr5_22_the_result_lists_what_was_missing(client, auth_headers):
    result = _predict(client, auth_headers, {"cl_measure_mm": 18, "embryo_stage": 7, "fresh_or_frozen": "Fresh"})
    assert result.status_code == 200, result.text
    missing = result.json()["missing_inputs"]
    assert missing[:2] == ["protocol", "heat day"] and "technician" in missing and "CL size" not in missing
    assert "Not entered, so the model used its training default: protocol, heat day" in result.json()["plain_language_summary"]


def test_an_input_not_entered_is_not_an_unseen_category(client, auth_headers):
    """Found in the browser check, 12 November: a transfer with no CL side was flagged "Unseen cl_side category: None"."""
    body = {**FRESH_LEFT, "cl_side": None, "protocol_name": "CIDR"}
    result = _predict(client, auth_headers, body)
    assert result.status_code == 200, result.text
    assert not any("cl_side" in reason for reason in result.json()["ood_reasons"]), result.json()["ood_reasons"]
    assert _predict(client, auth_headers, {**body, "cl_side": "Middle"}).status_code == 422  # a side there is none of (DEC-151)
    unseen = _predict(client, auth_headers, {**body, "protocol_name": "Magic"}).json()["ood_reasons"]
    assert any("Magic does not appear in the training cases" in reason for reason in unseen), unseen  # in words (DEC-107 step 16)
    assert not any("_" in reason for reason in unseen), unseen  # no internal names such as cl_side


@pytest.fixture
def recorded_transfer(db_session, admin_org_id):
    org = admin_org_id
    donor = Donor(organization_id=org, tag_id=f"PRED-DONOR-{next_et_number()}", breed="Brahman")
    protocol = Protocol(organization_id=org, name=f"PRED-PROTOCOL-{next_et_number()}")
    technician = Technician(organization_id=org, name=f"PRED-TECH-{next_et_number()}")
    db_session.add_all([donor, protocol, technician])
    db_session.flush()
    embryo = Embryo(organization_id=org, donor_id=donor.donor_id, stage=7, grade=2, fresh_or_frozen="Frozen",
                    opu_date=date(2026, 3, 1), status="Transferred")
    db_session.add(embryo)
    db_session.flush()
    transfer = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=date(2026, 3, 8), embryo_id=embryo.embryo_id,
                          cl_measure_mm=19, cl_side="Left", heat_day=7, protocol_id=protocol.protocol_id,
                          technician_id=technician.technician_id)
    db_session.add(transfer)
    db_session.flush()
    return transfer, protocol, technician


def test_fr5_6_the_estimate_is_prefilled_from_the_transfer(client, auth_headers, recorded_transfer):
    transfer, protocol, technician = recorded_transfer
    response = client.get(f"/predict/transfer-inputs/{transfer.transfer_id}", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["transfer_label"] == f"ET {transfer.et_number}"
    inputs = body["inputs"]
    assert (inputs["cl_measure_mm"], inputs["embryo_stage"], inputs["fresh_or_frozen"], inputs["heat_day"]) == (19.0, 7, "Frozen", 7)
    assert (inputs["protocol_name"], inputs["technician_name"], inputs["donor_breed"], inputs["days_opu_to_et"]) == \
        (protocol.name, technician.name, "Brahman", 7)
    assert body["missing_key_inputs"] == [] and body["refusal"] is None


def test_fr5_5_an_estimate_for_a_transfer_carries_its_link(client, auth_headers, db_session, recorded_transfer):
    transfer = recorded_transfer[0]
    inputs = client.get(f"/predict/transfer-inputs/{transfer.transfer_id}", headers=auth_headers).json()["inputs"]
    result = _predict(client, auth_headers, {**inputs, "transfer_id": transfer.transfer_id})
    assert result.status_code == 200, result.text
    assert result.json()["transfer_label"] == f"ET {transfer.et_number}"
    stored = db_session.query(Prediction).filter_by(request_id=result.json()["request_id"]).one()
    assert stored.transfer_id == transfer.transfer_id


def test_fr5_5_another_organizations_transfer_is_refused(client, auth_headers):
    assert client.get("/predict/transfer-inputs/987654321", headers=auth_headers).status_code == 404
    refused = client.post("/predict/pregnancy", headers=auth_headers, json={**FRESH_LEFT, "protocol_name": "CIDR",
                                                                            "transfer_id": 987654321})
    assert refused.status_code == 422 and "does not identify a record in your organization" in refused.text


def test_fr5_26_without_a_model_the_reason_is_plain_and_names_no_path(client, auth_headers, monkeypatch):
    import ml.predict

    def no_model(*_args, **_kwargs):
        raise FileNotFoundError(r"No model artifacts found in C:\Users\someone\ovulite\ml\artifacts")

    monkeypatch.setattr(ml.predict, "get_predictor", no_model)
    performance = client.get("/predict/performance", headers=auth_headers)
    assert performance.status_code == 200
    assert performance.json()["unavailable_reason"] == "no trained model is installed"
    assert "Users" not in performance.text and "artifacts" not in performance.text
    info = client.get("/predict/model-info", headers=auth_headers)
    assert info.status_code == 503 and info.json()["detail"] == "Prediction is not available: no trained model is installed"
