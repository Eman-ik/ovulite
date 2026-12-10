"""
Integration tests for validation - API error handling.

Tests:
- CT-6: POST /transfers with invalid CL size returns 422
- CT-7: POST /transfers with missing required field returns 422
- Validation error response format

Each test starts from a transfer the API accepts and changes one value, then checks the refusal names that value.
These tests used to send a body that was refused anyway (no recipient, later no ET number), so they passed whatever the
rule under test did; test_the_starting_transfer_is_accepted keeps that from happening again.
"""
from datetime import date, timedelta

import pytest

from tests.et_numbers import next_et_number


def _error_fields(response) -> set[str]:
    """The body fields a 422 names. Errors raised by a whole-record rule name the body itself."""
    detail = response.json()["detail"]
    assert isinstance(detail, list), detail
    return {str(error["loc"][-1]) for error in detail if error.get("loc")}


@pytest.fixture
def valid_transfer(client, auth_headers):
    recipient = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"VAL-{next_et_number()}"})
    assert recipient.status_code == 201, recipient.text
    return {"et_number": next_et_number(), "et_date": "2026-03-01", "recipient_id": recipient.json()["recipient_id"],
            "cl_measure_mm": 25.0}


@pytest.mark.integration
class TestTransferValidationAPI:
    """Test transfer validation error responses - CT-6, CT-7"""

    def test_the_starting_transfer_is_accepted(self, client, auth_headers, valid_transfer):
        response = client.post("/transfers/", json=valid_transfer, headers=auth_headers)
        assert response.status_code == 201, response.text

    @pytest.mark.parametrize("field,value", [
        ("cl_measure_mm", 55.0),        # CT-6: above 50 mm (SRS DR-1)
        ("cl_measure_mm", -5.0),        # below 0 mm
        ("cl_side", "middle"),          # Left or Right only
        ("pc1_result", "unknown"),      # Pregnant, Open or Recheck only
        ("et_date", "15/03/2026"),      # not an ISO date
    ])
    def test_one_bad_value_is_refused_and_named(self, client, auth_headers, valid_transfer, field, value):
        response = client.post("/transfers/", json={**valid_transfer, field: value}, headers=auth_headers)
        assert response.status_code == 422
        assert _error_fields(response) == {field}, response.text

    @pytest.mark.parametrize("missing", ["et_date", "recipient_id"])  # DEC-178: a missing ET number is the server's to give
    def test_missing_required_field_returns_422(self, client, auth_headers, valid_transfer, missing):
        """CT-7, and SRS FR2.3 / BR4.3: the date, the recipient and the ET number are required."""
        body = {k: v for k, v in valid_transfer.items() if k != missing}
        response = client.post("/transfers/", json=body, headers=auth_headers)
        assert response.status_code == 422
        assert _error_fields(response) == {missing}, response.text

    @pytest.mark.parametrize("et_date,words", [
        ((date.today() + timedelta(days=1)).isoformat(), "future"),
        ("1999-12-31", "1 January 2000"),
    ])
    def test_a_transfer_date_outside_the_allowed_range_is_refused(self, client, auth_headers, valid_transfer,
                                                                  et_date, words):
        """SRS FR4.28: not in the future, nor before 1 January 2000."""
        response = client.post("/transfers/", json={**valid_transfer, "et_date": et_date}, headers=auth_headers)
        assert response.status_code == 422
        assert _error_fields(response) == {"et_date"} and words in response.text


@pytest.mark.integration
class TestValidationErrorFormat:
    """Test that validation errors return proper FastAPI/Pydantic format"""

    def test_validation_error_has_proper_structure(self, client, auth_headers):
        """Test that 422 errors follow FastAPI validation format"""
        response = client.post("/transfers/", json={"invalid_field": "value"}, headers=auth_headers)
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)

    def test_multiple_validation_errors_returned(self, client, auth_headers, valid_transfer):
        """Several bad values are reported together, each by name."""
        body = {**valid_transfer, "et_date": "invalid-date", "cl_measure_mm": 100.0, "cl_side": "middle"}
        response = client.post("/transfers/", json=body, headers=auth_headers)
        assert response.status_code == 422
        assert {"et_date", "cl_measure_mm", "cl_side"} <= _error_fields(response)
