"""Integration tests for critical backend endpoints currently lacking coverage.

These tests are intended to run against a PostgreSQL test database.
Set TEST_DATABASE_URL to a PostgreSQL DSN before running.
"""

from pathlib import Path
import os

import pytest
from tests.et_numbers import next_et_number


REQUIRES_POSTGRES = not (os.getenv("TEST_DATABASE_URL", "").startswith("postgresql"))


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_donors_crud(client, auth_headers):
    create_payload = {
        "tag_id": "DONOR-AUDIT-001",
        "breed": "Angus",
        "birth_weight_epd": 2.1,
        "notes": "integration audit",
    }

    created = client.post("/donors/", json=create_payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    donor_id = created.json()["donor_id"]

    fetched = client.get(f"/donors/{donor_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["tag_id"] == create_payload["tag_id"]

    listed = client.get("/donors/?search=AUDIT-001", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    updated = client.put(
        f"/donors/{donor_id}",
        json={"breed": "Brahman"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["breed"] == "Brahman"

    deleted = client.delete(f"/donors/{donor_id}", headers=auth_headers)
    assert deleted.status_code == 204
    # Deactivated, never deleted (FR2.13).
    assert client.get(f"/donors/{donor_id}", headers=auth_headers).json()["active"] is False


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_sires_crud(client, auth_headers):
    create_payload = {
        "name": "SIRE-AUDIT-001",
        "breed": "Angus",
        "birth_weight_epd": 1.7,
        "semen_type": "Conventional",
        "notes": "integration audit",
    }

    created = client.post("/sires/", json=create_payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    sire_id = created.json()["sire_id"]

    fetched = client.get(f"/sires/{sire_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == create_payload["name"]

    listed = client.get("/sires/?search=SIRE-AUDIT-001", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    updated = client.put(
        f"/sires/{sire_id}",
        json={"semen_type": "Sexed"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["semen_type"] == "Sexed"

    deleted = client.delete(f"/sires/{sire_id}", headers=auth_headers)
    assert deleted.status_code == 204
    # Deactivated, never deleted (FR2.13).
    assert client.get(f"/sires/{sire_id}", headers=auth_headers).json()["active"] is False


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_recipients_crud(client, auth_headers):
    create_payload = {
        "tag_id": "RECIP-AUDIT-001",
        "farm_location": "Audit Farm",
        "cow_or_heifer": "Cow",
        "notes": "integration audit",
    }

    created = client.post("/recipients/", json=create_payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    recipient_id = created.json()["recipient_id"]

    fetched = client.get(f"/recipients/{recipient_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["tag_id"] == create_payload["tag_id"]

    listed = client.get("/recipients/?search=RECIP-AUDIT-001", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    updated = client.put(
        f"/recipients/{recipient_id}",
        json={"cow_or_heifer": "Heifer"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["cow_or_heifer"] == "Heifer"

    deleted = client.delete(f"/recipients/{recipient_id}", headers=auth_headers)
    assert deleted.status_code == 204
    # Deactivated, never deleted (FR2.13).
    assert client.get(f"/recipients/{recipient_id}", headers=auth_headers).json()["active"] is False


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_embryos_crud(client, auth_headers):
    create_payload = {
        "stage": 7,
        "grade": 1,
        "fresh_or_frozen": "Fresh",
        "notes": "integration audit",
        "origin": "Brought in",
    }

    created = client.post("/embryos/", json=create_payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    embryo_id = created.json()["embryo_id"]

    fetched = client.get(f"/embryos/{embryo_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["stage"] == 7

    listed = client.get("/embryos/?fresh_or_frozen=Fresh", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    updated = client.put(
        f"/embryos/{embryo_id}",
        json={"grade": 2},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["grade"] == 2

    deleted = client.delete(f"/embryos/{embryo_id}", headers=auth_headers, params={"reason": "entered in error"})
    assert deleted.status_code == 204


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_transfers_crud(client, auth_headers):
    recipient = client.post("/recipients/", json={"tag_id": f"CRUD-{next_et_number()}"}, headers=auth_headers)
    assert recipient.status_code == 201, recipient.text
    create_payload = {
        "et_number": next_et_number(),
        "recipient_id": recipient.json()["recipient_id"],
        "et_date": "2026-03-06",
        "cl_side": "Left",
        "cl_measure_mm": 23.4,
        "pc1_result": "Open",
    }

    created = client.post("/transfers/", json=create_payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    transfer_id = created.json()["transfer_id"]

    fetched = client.get(f"/transfers/{transfer_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["cl_side"] == "Left"

    listed = client.get("/transfers/?pc1_result=Open", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    # A recorded result changes only with a reason, kept as a correction (DEC-99).
    refused = client.put(f"/transfers/{transfer_id}", json={"pc1_result": "Pregnant"}, headers=auth_headers)
    assert refused.status_code == 422, refused.text
    assert "correction_reason_required" in refused.text
    updated = client.put(
        f"/transfers/{transfer_id}",
        params={"reason": "The first check was read again"},
        json={"pc1_result": "Pregnant"},
        headers=auth_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["pc1_result"] == "Pregnant"

    deleted = client.delete(f"/transfers/{transfer_id}", headers=auth_headers, params={"reason": "entered in error"})
    assert deleted.status_code == 204


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_retired_csv_upload_points_to_data_import(client, auth_headers):
    """The old one-step CSV upload kept no mapping or source; files now go through Data Import (FR2.25 to FR2.44)."""
    csv_path = Path(__file__).resolve().parents[3] / "docs" / "dataset" / "ET Summary - ET Data.csv"
    assert csv_path.exists(), f"Expected dataset at {csv_path}"
    with open(csv_path, "rb") as f:
        imported = client.post("/import/csv", files={"file": ("ET Summary - ET Data.csv", f, "text/csv")}, headers=auth_headers)
    assert imported.status_code == 410, imported.text
    assert "/intake/preview" in imported.text


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_predict_with_real_et_record_payload(client, auth_headers):
    """An estimate for a recorded transfer, from the inputs on its record (FR5.5, FR5.22)."""
    recipient = client.post("/recipients/", json={"tag_id": f"PRED-{next_et_number()}"}, headers=auth_headers)
    assert recipient.status_code == 201, recipient.text
    created = client.post("/transfers/", json={"et_number": next_et_number(), "recipient_id": recipient.json()["recipient_id"],
                                               "et_date": "2026-03-06", "cl_side": "Left", "cl_measure_mm": 18.5, "heat_day": 7,
                                               "bc_score": 3.25}, headers=auth_headers)
    assert created.status_code == 201, created.text
    transfer = created.json()
    # The record's own inputs, and the embryo's stage as the person enters it (the estimate needs it, PredictionInput).
    payload = {"transfer_id": transfer["transfer_id"], "cl_measure_mm": transfer["cl_measure_mm"], "heat_day": transfer["heat_day"],
               "bc_score": transfer["bc_score"], "cl_side": transfer["cl_side"], "embryo_stage": 7}
    response = client.post("/predict/pregnancy", json=payload, headers=auth_headers)
    # 200 where a model is installed, 503 where none is (a clean checkout has no model files)
    assert response.status_code in (200, 503), response.text
    if response.status_code == 200:
        body = response.json()
        assert 0 <= body["probability"] <= 1 and body["risk_band"]
        assert body["confidence_lower"] is None and body["confidence_upper"] is None  # not quantified (PLAN 2.4)
        assert body["experimental"] is True and "shap_explanation" in body
        assert body["missing_inputs"], "the embryo's grade is not on this record, and the answer names what is missing"


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_analytics_and_qc_endpoints_smoke(client, auth_headers):
    # With no transfer recorded, analytics says so instead of showing 0 (the house style).
    empty = client.post("/analytics/run", headers=auth_headers)
    assert empty.status_code == 404, empty.text
    assert "no transfer records" in empty.text
    for n, result in enumerate(("Pregnant", "Open", "Pregnant")):
        recipient = client.post("/recipients/", json={"tag_id": f"AN-{next_et_number()}"}, headers=auth_headers)
        assert recipient.status_code == 201, recipient.text
        made = client.post("/transfers/", json={"et_number": next_et_number(), "recipient_id": recipient.json()["recipient_id"],
                                                "et_date": f"2026-03-0{n + 2}", "cl_measure_mm": 17.0, "pc1_result": result}, headers=auth_headers)
        assert made.status_code == 201, made.text
    run_analytics = client.post("/analytics/run", headers=auth_headers)
    assert run_analytics.status_code == 200, run_analytics.text

    for endpoint in [
        "/analytics/kpis",
        "/analytics/trends",
        "/analytics/funnel",
        "/analytics/protocols",
        "/analytics/donors",
        "/analytics/breeds",
        "/analytics/biomarkers",
    ]:
        resp = client.get(endpoint, headers=auth_headers)
        assert resp.status_code == 200, f"{endpoint} failed: {resp.text}"

    run_qc = client.post("/qc/run", headers=auth_headers)
    assert run_qc.status_code == 200, run_qc.text

    anomalies = client.get("/qc/anomalies", headers=auth_headers)
    charts = client.get("/qc/charts", headers=auth_headers)
    assert anomalies.status_code == 200, anomalies.text
    assert charts.status_code == 200, charts.text


@pytest.mark.integration
@pytest.mark.skipif(REQUIRES_POSTGRES, reason="Requires PostgreSQL TEST_DATABASE_URL")
def test_predict_pregnancy_endpoint(client, auth_headers):
    payload = {
        "cl_measure_mm": 22.5,
        "embryo_stage": 7,
        "embryo_grade": 1,
        "protocol_name": "CIDR",
        "fresh_or_frozen": "Fresh",
    }

    response = client.post("/predict/pregnancy", json=payload, headers=auth_headers)

    # 200: model available and prediction succeeded
    # 503: model artifacts missing in environment (expected on fresh setup)
    assert response.status_code in (200, 503), response.text
    if response.status_code == 503:
        assert "model" in response.text.lower()
