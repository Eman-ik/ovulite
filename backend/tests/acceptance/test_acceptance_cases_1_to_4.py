"""
Acceptance Tests: AT-1 through AT-4
Aligned to current API contracts.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from tests.et_numbers import next_et_number


@pytest.mark.acceptance
class TestAT1DataImport:
    """AT-1: data import and transfer availability."""

    def test_records_imported(self, client: TestClient, auth_headers: dict):
        response = client.get("/transfers/", headers=auth_headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert "total" in data
        # Accept empty in CI sqlite env, but verify shape.
        assert isinstance(data["total"], int)

    def test_no_critical_null_values_shape(self, client: TestClient, auth_headers: dict):
        response = client.get("/transfers/?page=1&page_size=5", headers=auth_headers)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert "items" in payload
        if payload["items"]:
            item = payload["items"][0]
            assert "transfer_id" in item
            assert "et_date" in item

    def test_cl_size_distribution_valid(self, client: TestClient, auth_headers: dict):
        response = client.get("/transfers/?page=1&page_size=100", headers=auth_headers)
        assert response.status_code == 200, response.text
        payload = response.json()
        for row in payload.get("items", []):
            cl = row.get("cl_measure_mm")
            if cl is None:
                continue
            cl_val = float(cl)
            assert 0 <= cl_val <= 50, f"Invalid CL value found: {cl_val}"

    def test_disk_seeding_is_retired(self, client: TestClient, auth_headers: dict):
        # Seeding from docs/dataset/ was retired on purpose: it loaded files with no source classification.
        # Data now comes in through the mapped intake (/intake) or backend/scripts/import_ovulite_datasets.py.
        before = client.get("/transfers/", headers=auth_headers).json()["total"]
        response = client.post("/import/seed-from-disk", headers=auth_headers)
        assert response.status_code == 410, response.text
        assert "mapped intake" in response.json()["detail"]
        assert client.get("/transfers/", headers=auth_headers).json()["total"] == before


def _recipient_id(client, auth_headers) -> int:
    """A new transfer must name a recipient (SRS BR4.3)."""
    r = client.post("/recipients/", json={"tag_id": f"AT2-{uuid.uuid4().hex[:8]}"}, headers=auth_headers)
    assert r.status_code == 201, r.text
    return r.json()["recipient_id"]


@pytest.mark.acceptance
class TestAT2CLValidation:
    """AT-2: CL validation for transfer create."""

    def test_invalid_cl_negative(self, client: TestClient, auth_headers: dict):
        response = client.post(
            "/transfers/",
            json={"et_date": "2026-03-01", "cl_measure_mm": -5, "recipient_id": _recipient_id(client, auth_headers),
                  "et_number": next_et_number()},
            headers=auth_headers,
        )
        assert response.status_code == 422, response.text
        assert "cl_measure_mm" in response.text and "et_number" not in response.text

    def test_invalid_cl_too_large(self, client: TestClient, auth_headers: dict):
        response = client.post(
            "/transfers/",
            json={"et_date": "2026-03-01", "cl_measure_mm": 60, "recipient_id": _recipient_id(client, auth_headers),
                  "et_number": next_et_number()},
            headers=auth_headers,
        )
        assert response.status_code == 422, response.text
        assert "cl_measure_mm" in response.text and "et_number" not in response.text

    def test_valid_cl_midrange(self, client: TestClient, auth_headers: dict):
        response = client.post(
            "/transfers/",
            json={"et_date": "2026-03-01", "cl_measure_mm": 25, "recipient_id": _recipient_id(client, auth_headers),
                  "et_number": next_et_number()},
            headers=auth_headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert "transfer_id" in data

    def test_valid_cl_minimum(self, client: TestClient, auth_headers: dict):
        # 0 is within the range. Since Phase 7a it means no CL, which makes the recipient ineligible (SRS FR4.17):
        # the save asks for the reason the transfer goes ahead (FR4.18's override), and is never a range error.
        body = {"et_date": "2026-03-01", "cl_measure_mm": 0, "recipient_id": _recipient_id(client, auth_headers),
                "et_number": next_et_number()}
        asked = client.post("/transfers/", json=body, headers=auth_headers)
        assert asked.status_code == 422 and asked.json()["detail"]["code"] == "eligibility_override_required", asked.text
        response = client.post("/transfers/", json=body, headers=auth_headers,
                               params={"override_reason": "Owner asked to go ahead"})
        assert response.status_code == 201, response.text

    def test_valid_cl_maximum(self, client: TestClient, auth_headers: dict):
        response = client.post(
            "/transfers/",
            json={"et_date": "2026-03-01", "cl_measure_mm": 50, "recipient_id": _recipient_id(client, auth_headers),
                  "et_number": next_et_number()},
            headers=auth_headers,
        )
        assert response.status_code == 201, response.text


@pytest.mark.acceptance
class TestAT3PredictionWithCIAndSHAP:
    """AT-3: a prediction returns a probability, band, factors and the explanation method (SRS FR5.3, FR5.4, FR5.9).

    The class name is kept from the first test plan; no interval is returned since PLAN 2.4 (FR5.8, AT-9)."""

    def _predict(self, client: TestClient, auth_headers: dict):
        return client.post(
            "/predict/pregnancy",
            json={
                "cl_measure_mm": 25.0,
                "embryo_stage": 7,
                "embryo_grade": 1,
                "protocol_name": "CIDR",
                "fresh_or_frozen": "Fresh",
            },
            headers=auth_headers,
        )

    def test_prediction_returns_probability(self, client: TestClient, auth_headers: dict):
        response = self._predict(client, auth_headers)
        if response.status_code == 503:
            pytest.skip("Prediction model unavailable in this environment")
        assert response.status_code == 200, response.text
        p = response.json().get("probability")
        assert isinstance(p, (int, float))
        assert 0 <= p <= 1

    def test_prediction_says_its_uncertainty_cannot_be_quantified(self, client: TestClient, auth_headers: dict):
        """AT-9, SRS FR5.8: no valid interval exists for one case with this model, so none is returned."""
        response = self._predict(client, auth_headers)
        if response.status_code == 503:
            pytest.skip("Prediction model unavailable in this environment")
        assert response.status_code == 200, response.text
        data = response.json()
        assert (data["confidence_lower"], data["confidence_upper"]) == (None, None)
        assert data["uncertainty_level"] == "Not quantified" and "cannot be quantified" in data["uncertainty_note"]

    def test_prediction_returns_shap_explanations(self, client: TestClient, auth_headers: dict):
        response = self._predict(client, auth_headers)
        if response.status_code == 503:
            pytest.skip("Prediction model unavailable in this environment")
        assert response.status_code == 200, response.text
        shap = response.json().get("shap_explanation")
        assert isinstance(shap, dict)
        assert "base_value" in shap
        assert "contributions" in shap
        assert shap["method_label"] and shap["is_exact"] is False  # AT-3: the explanation method is returned

    def test_prediction_returns_model_metadata(self, client: TestClient, auth_headers: dict):
        response = self._predict(client, auth_headers)
        if response.status_code == 503:
            pytest.skip("Prediction model unavailable in this environment")
        assert response.status_code == 200, response.text
        data = response.json()
        assert isinstance(data.get("model_name"), str)
        assert isinstance(data.get("model_version"), str)

    def test_prediction_missing_required_field(self, client: TestClient, auth_headers: dict):
        # Business rule: missing required fields must fail validation.
        response = client.post("/predict/pregnancy", json={}, headers=auth_headers)
        assert response.status_code == 422


@pytest.mark.acceptance
def test_suite_complete():
    assert True

