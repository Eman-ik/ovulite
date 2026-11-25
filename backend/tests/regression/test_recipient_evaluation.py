"""Regression: a recipient's evaluation before a transfer (SRS FR4.1; migration 058, DEC-154)."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from .two_organizations import add_user, headers, login

ROOT = Path(__file__).resolve().parents[3]
WHOLE = {"cl_present": True, "cl_side": "Left", "cl_diameter_mm": "16.25", "cl_quality": "Good", "follicle_count": 4, "largest_follicle_mm": "9.5",
         "uterine_tone": "Fair", "progesterone_ng_ml": "3.625", "body_condition_score": "3.25", "eligibility": "Acceptable", "notes": "Calm"}


@pytest.fixture
def cow(client, auth_headers):
    made = client.post("/recipients/", headers=auth_headers, json={"tag_id": "EVAL-1"})
    assert made.status_code == 201, made.text
    return made.json()["recipient_id"]


def test_fr4_1_every_part_of_an_evaluation_is_kept_as_written(client, auth_headers, db_session, cow):
    kept = client.post(f"/vet/recipients/{cow}/evaluations", headers=auth_headers, json={"evaluation_date": str(date.today()), **WHOLE})
    assert kept.status_code == 201, kept.text
    db_session.expire_all()
    read = client.get(f"/vet/recipients/{cow}/evaluations", headers=auth_headers).json()[0]
    for field, value in WHOLE.items():
        assert (float(read[field]) == float(value)) if isinstance(value, str) and value[0].isdigit() else (read[field] == value), (field, read[field])
    assert float(read["body_condition_score"]) == 3.25  # it came back as 3.3: the column kept one decimal


def test_fr4_1_what_was_not_measured_stays_empty(client, auth_headers, cow):
    kept = client.post(f"/vet/recipients/{cow}/evaluations", headers=auth_headers,
                       json={"evaluation_date": str(date.today()), "cl_present": False, "eligibility": "Not Recommended"}).json()
    assert kept["cl_present"] is False and all(kept[f] is None for f in ("cl_side", "cl_diameter_mm", "progesterone_ng_ml", "body_condition_score", "technician_id"))


@pytest.mark.parametrize("changed", [{"evaluation_date": str(date.today() + timedelta(days=1))}, {"evaluation_date": "1999-12-31"}, {"body_condition_score": "5.25"},
                                     {"progesterone_ng_ml": "-1"}, {"cl_diameter_mm": "61"}, {"cl_side": "Both"}, {"eligibility": "Perhaps"}, {"colour": "red"}])
def test_fr4_1_a_value_out_of_its_limits_is_refused(client, auth_headers, cow, changed):
    refused = client.post(f"/vet/recipients/{cow}/evaluations", headers=auth_headers, json={"evaluation_date": str(date.today()), "eligibility": "Acceptable", **changed})
    assert refused.status_code == 422, (changed, refused.status_code)


def test_fr4_1_the_people_who_record_transfers_record_it(client, db_session, admin_org_id, cow):
    for role, code in (("veterinarian", 201), ("embryologist", 403), ("researcher", 403)):
        add_user(db_session, admin_org_id, f"eval_{role}", role)
        said = client.post(f"/vet/recipients/{cow}/evaluations", headers=headers(login(client, f"eval_{role}")), json={"evaluation_date": str(date.today()), "eligibility": "Acceptable"})
        assert said.status_code == code, (role, said.status_code)


def test_fr4_1_a_screen_records_it():
    """It was marked Built on the API alone: no screen could write one (found 25 November)."""
    form = (ROOT / "frontend/src/features/recipients/RecordEvaluation.tsx").read_text(encoding="utf-8")
    assert "api.post(`/vet/recipients/${recipientId}/evaluations`" in form and all(f"{field}:" in form for field in WHOLE)
    assert "<RecordEvaluation" in (ROOT / "frontend/src/features/recipients/RecipientDetailPage.tsx").read_text(encoding="utf-8")
