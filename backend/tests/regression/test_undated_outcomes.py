"""Regression: losses and calvings without a date (schema proposal change 2, migration 022, PLAN step 3.2, DEC-94).

The register gives 12 pregnancy losses only as an age ("Abort 152 days") and 10 calvings with no date, and a calving
record needed one, so none of them could be stored and the live-birth count was all missing data. A record can now say
that no date was recorded; none is ever estimated.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.calving_record import CalvingRecord
from tests.et_numbers import next_et_number

TODAY = date.today()


def _pregnant_transfer(client, h, days_ago=280):
    recipient = client.post("/recipients/", headers=h, json={"tag_id": f"UNDATED-{next_et_number()}"}).json()
    on = (TODAY - timedelta(days=days_ago)).isoformat()
    transfer = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": on,
                                                           "recipient_id": recipient["recipient_id"]})
    assert transfer.status_code == 201, transfer.text
    return transfer.json()


def _calving(client, h, transfer_id, **body):
    return client.post(f"/vet/transfers/{transfer_id}/calving", headers=h, json=body)


def test_a_calving_can_be_recorded_without_a_date_and_none_is_estimated(client, auth_headers):
    transfer = _pregnant_transfer(client, auth_headers)
    created = _calving(client, auth_headers, transfer["transfer_id"], outcome="Abortion", recorded_as="Abort 152 days")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["calving_date"] is None and body["date_basis"] == "not_recorded"
    assert body["recorded_as"] == "Abort 152 days" and body["gestation_days"] is None


@pytest.mark.parametrize("body", [
    {"outcome": "Live Birth", "date_basis": "recorded"},
    {"outcome": "Live Birth", "date_basis": "not_recorded", "calving_date": (TODAY - timedelta(days=5)).isoformat()},
])
def test_the_date_basis_is_the_servers_not_the_callers(client, auth_headers, body):
    """It follows the date; a caller cannot claim a recorded date it did not send, or hide one it did (SEC-14)."""
    transfer = _pregnant_transfer(client, auth_headers)
    assert _calving(client, auth_headers, transfer["transfer_id"], **body).status_code == 422


def test_a_date_added_later_is_checked_and_gives_the_gestation(client, auth_headers):
    transfer = _pregnant_transfer(client, auth_headers, days_ago=280)
    calving_id = _calving(client, auth_headers, transfer["transfer_id"], outcome="Live Birth").json()["calving_id"]
    dated = client.patch(f"/vet/calving/{calving_id}", headers=auth_headers,
                         json={"calving_date": (TODAY - timedelta(days=5)).isoformat()})
    assert dated.status_code == 200, dated.text
    assert dated.json()["date_basis"] == "recorded" and dated.json()["gestation_days"] == 275
    too_early = client.patch(f"/vet/calving/{calving_id}", headers=auth_headers,
                             json={"calving_date": (TODAY - timedelta(days=270)).isoformat()})
    assert too_early.status_code == 422, too_early.text
    # Removing a recorded date is a correction: it needs a reason (FR2.46, migration 027).
    undated = client.patch(f"/vet/calving/{calving_id}", headers=auth_headers, json={"calving_date": None},
                           params={"reason": "the date was the herd's, not this calf's"})
    assert undated.status_code == 200, undated.text
    assert undated.json()["date_basis"] == "not_recorded" and undated.json()["gestation_days"] is None


def test_an_undated_outcome_frees_the_recipient(client, auth_headers):
    """DEC-87: a recipient recorded pregnant is held until a calving or loss is recorded; an undated one counts."""
    transfer = _pregnant_transfer(client, auth_headers, days_ago=100)
    check = client.post(f"/vet/transfers/{transfer['transfer_id']}/pregnancy-checks", headers=auth_headers,
                        json={"check_date": (TODAY - timedelta(days=60)).isoformat(), "result": "Pregnant"})
    assert check.status_code == 201, check.text
    again = {"et_number": next_et_number(), "et_date": TODAY.isoformat(), "recipient_id": transfer["recipient_id"]}
    assert client.post("/transfers/", headers=auth_headers, json=again).status_code == 409
    assert _calving(client, auth_headers, transfer["transfer_id"], outcome="Abortion").status_code == 201
    assert client.post("/transfers/", headers=auth_headers, json=again).status_code == 201


def test_the_database_refuses_a_date_that_disagrees_with_its_basis(db_session, client, auth_headers, admin_org_id):
    transfer = _pregnant_transfer(client, auth_headers)
    db_session.add(CalvingRecord(organization_id=admin_org_id, transfer_id=transfer["transfer_id"],
                                 outcome="Live Birth", calving_date=None, date_basis="recorded"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_the_funnel_says_live_births_are_recorded_outcomes_only(client, auth_headers):
    transfer = _pregnant_transfer(client, auth_headers, days_ago=100)
    # Pregnant at both checks (days 30 and 70), so the stage before live births is not empty and a conversion could be
    # computed.
    checked = client.put(f"/transfers/{transfer['transfer_id']}", headers=auth_headers, json={
        "pc1_date": (TODAY - timedelta(days=70)).isoformat(), "pc1_result": "Pregnant",
        "pc2_date": (TODAY - timedelta(days=30)).isoformat(), "pc2_result": "Pregnant"})
    assert checked.status_code == 200, checked.text
    assert _calving(client, auth_headers, transfer["transfer_id"], outcome="Live Birth").status_code == 201
    stages = client.get("/dashboard/funnel", headers=auth_headers,
                        params={"date_from": (TODAY - timedelta(days=120)).isoformat(),
                                "date_to": TODAY.isoformat()}).json()["stages"]
    births = next(s for s in stages if s["name"] == "Live Births")
    assert births["value"] == 1 and births["conversion_pct_from_previous"] is None
    assert births["cohort_note"].startswith("Recorded outcomes only: 1 of 1 pregnancies")
