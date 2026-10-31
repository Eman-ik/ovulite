"""Regression: the decision-support (autonomous agent) routes read every organization's records.

The watchdog and the agent's query helpers ran SQL over all organizations' transfers and predictions, and /query
ran any caller-written SELECT. Each organization's admin must now see only that organization's records, and the
routes stay admin-only.
"""
from datetime import date, timedelta

import pytest

from app.auth.security import hash_password
from app.models import ETTransfer, Organization, Prediction
from app.models.user import User

BASE = "/api/autonomous-agent"


def login(client, username):
    response = client.post("/auth/login", data={"username": username, "password": "Isolation!Test-2026"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def add_user(db_session, organization_id, username, role):
    db_session.add(User(organization_id=organization_id, username=username, role=role,
                        password_hash=hash_password("Isolation!Test-2026"), full_name=username))
    db_session.flush()


def seed_organization(db_session, organization_id, et_number):
    """One transfer tomorrow with nothing linked (upcoming and missing data), one low-confidence prediction."""
    transfer = ETTransfer(organization_id=organization_id, et_number=et_number,
                          et_date=date.today() + timedelta(days=1), farm_location=f"Farm {et_number}")
    db_session.add(transfer)
    db_session.flush()
    prediction = Prediction(organization_id=organization_id, transfer_id=transfer.transfer_id,
                            model_name="xgboost-test", probability=0.4, confidence_lower=0.2)
    db_session.add(prediction)
    db_session.flush()
    return transfer, prediction


@pytest.fixture
def two_organizations(client, auth_headers, admin_org_id, db_session):
    other = Organization(name="Isolation other org", slug="isolation-other-org")
    db_session.add(other)
    db_session.flush()
    add_user(db_session, other.organization_id, "other_admin", "admin")
    add_user(db_session, admin_org_id, "own_researcher", "researcher")
    mine = seed_organization(db_session, admin_org_id, 5001)
    theirs = seed_organization(db_session, other.organization_id, 6001)
    return {"mine": mine, "theirs": theirs, "my_headers": auth_headers, "their_headers": login(client, "other_admin")}


def test_upcoming_records_are_only_your_organizations(client, two_organizations):
    o = two_organizations
    mine = client.get(f"{BASE}/upcoming-et-records", headers=o["my_headers"])
    theirs = client.get(f"{BASE}/upcoming-et-records", headers=o["their_headers"])
    assert mine.status_code == 200 and theirs.status_code == 200, (mine.text, theirs.text)
    assert {r["transfer_id"] for r in mine.json()["records"]} == {o["mine"][0].transfer_id}
    assert {r["transfer_id"] for r in theirs.json()["records"]} == {o["theirs"][0].transfer_id}


def test_low_confidence_predictions_are_only_your_organizations(client, two_organizations):
    o = two_organizations
    mine = client.get(f"{BASE}/diagnostics/low-confidence", headers=o["my_headers"]).json()
    theirs = client.get(f"{BASE}/diagnostics/low-confidence", headers=o["their_headers"]).json()
    assert [p["prediction_id"] for p in mine["predictions"]] == [o["mine"][1].prediction_id]
    assert [p["prediction_id"] for p in theirs["predictions"]] == [o["theirs"][1].prediction_id]
    assert mine["predictions"][0]["et_number"] == 5001


def test_watchdog_check_reports_only_your_organizations_records(client, two_organizations):
    o = two_organizations
    response = client.post(f"{BASE}/watchdog/run-check", headers=o["my_headers"])
    assert response.status_code == 200, response.text
    found = {n["related_entity"] for n in response.json()["notifications"]}
    mine_transfer, mine_prediction = o["mine"]
    theirs_transfer, theirs_prediction = o["theirs"]
    assert found == {f"transfer_{mine_transfer.transfer_id}", f"prediction_{mine_prediction.prediction_id}"}
    assert {n["type"] for n in response.json()["notifications"]} == {"upcoming_et", "low_confidence", "missing_data"}
    assert f"transfer_{theirs_transfer.transfer_id}" not in found
    assert f"prediction_{theirs_prediction.prediction_id}" not in found


def test_diagnosis_refuses_another_organizations_transfer(client, two_organizations):
    o = two_organizations
    theirs = client.post(f"{BASE}/diagnose/prediction", headers=o["my_headers"],
                         params={"transfer_id": o["theirs"][0].transfer_id, "model_name": "xgboost",
                                 "prediction_score": 0.4},
                         json={"cl_measure_mm": 14})
    assert theirs.status_code == 404, theirs.text
    # Its own transfer, but no inputs: refused rather than explained with invented features.
    no_inputs = client.post(f"{BASE}/diagnose/prediction", headers=o["my_headers"],
                            params={"transfer_id": o["mine"][0].transfer_id, "model_name": "xgboost",
                                    "prediction_score": 0.4})
    assert no_inputs.status_code == 422, no_inputs.text


def test_free_form_sql_is_retired(client, two_organizations):
    response = client.post(f"{BASE}/query", headers=two_organizations["my_headers"],
                           json={"query": "SELECT transfer_id FROM et_transfers"})
    assert response.status_code == 410
    assert "results" not in response.json()


def test_watchdogs_are_per_organization(client, two_organizations):
    from app.api import autonomous_agent

    o = two_organizations
    try:
        assert client.post(f"{BASE}/watchdog/start", headers=o["my_headers"]).json()["status"] == "started"
        assert client.post(f"{BASE}/watchdog/start", headers=o["my_headers"]).json()["status"] == "already_running"
        assert client.get(f"{BASE}/watchdog/status", headers=o["my_headers"]).json()["status"] == "running"
        assert client.get(f"{BASE}/watchdog/status", headers=o["their_headers"]).json()["status"] == "stopped"
    finally:
        for watchdog in autonomous_agent._watchdogs.values():
            watchdog.stop_monitoring()
        autonomous_agent._watchdogs.clear()


def test_routes_stay_admin_only(client, two_organizations):
    researcher = login(client, "own_researcher")
    for method, path in (("get", "/upcoming-et-records"), ("get", "/diagnostics/low-confidence"),
                         ("post", "/watchdog/run-check"), ("get", "/watchdog/status")):
        assert getattr(client, method)(f"{BASE}{path}", headers=researcher).status_code == 403, path
    assert client.get(f"{BASE}/upcoming-et-records").status_code == 401
