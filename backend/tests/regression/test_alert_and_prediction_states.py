"""Regression: QC-alert and prediction states (SRS FR8.5, FR8.6, FR5.20, FR5.21, §3.12.10, §3.12.12; migration 031,
PLAN step 3.2, DEC-103).

QC alerts were computed on every request and forgotten: nobody could acknowledge or resolve one. Now an administrator
acknowledges an Open alert (optionally assigning it) and resolves it, saying how; a new run replaces only the Open
alerts. A prediction could be "selected" at any time and any number per transfer; now one estimate per transfer counts,
chosen before the transfer, and an estimate made after the outcome was recorded is retrospective and never counts.
"""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, ETTransfer, Prediction
from app.models.pregnancy_check import PregnancyCheck

from .two_organizations import add_organization, add_user, headers, login

RATE = {"alert_type": "ewma_violation", "entity_type": "system_metric", "entity_id": "pregnancy_rate",
        "severity": "warning", "metric": "pregnancy_rate", "metric_value": 0.21, "baseline_value": 0.4,
        "description": "The pregnancy rate is below its control limit", "period": "2026-05"}
BATCH = {"alert_type": "isolation_forest", "entity_type": "technician_batch", "entity_id": "Tech A", "severity": "critical",
         "metric": "anomaly_score", "metric_value": -0.31, "description": "An unusual batch", "period": "2026-05"}
LATER = {**RATE, "period": "2026-06", "description": "The pregnancy rate is below its control limit again"}


def _qc_returns(monkeypatch, *alerts):
    summary = {"total_records": 0}
    monkeypatch.setattr("app.services.qc_data.run_organization_qc",
                        lambda db, organization_id, **_: {"alerts": [dict(a) for a in alerts], "summary": summary})


def _alerts(client, h, **params):
    response = client.get("/qc/anomalies", headers=h, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_fr8_6_an_alert_is_acknowledged_then_resolved_and_a_new_run_replaces_only_open_ones(
        client, auth_headers, db_session, admin_org_id, monkeypatch):
    lab = add_user(db_session, admin_org_id, "qc_lab", "embryologist")
    add_user(db_session, admin_org_id, "qc_viewer", "viewer")
    lab_h = headers(login(client, "qc_lab"))
    _qc_returns(monkeypatch, RATE, BATCH)

    listed = _alerts(client, auth_headers)
    assert [(a["status"], a["alert_id"]) for a in listed["alerts"]] == [("Open", None), ("Open", None)]
    assert listed["open_count"] == 2
    rate = next(a for a in listed["alerts"] if a["entity_id"] == "pregnancy_rate")

    # Only administrators act on alerts (FR8.7); the lab reads them.
    assert client.post("/qc/alerts", headers=lab_h, json={"fingerprint": rate["fingerprint"]}).status_code == 403
    assert client.post("/qc/alerts", headers=auth_headers, json={"fingerprint": "not|in|the|run"}).status_code == 404
    viewer_id = next(u.user_id for u in db_session.query(type(lab)).filter_by(username="qc_viewer"))
    refused = client.post("/qc/alerts", headers=auth_headers,
                          json={"fingerprint": rate["fingerprint"], "assigned_to_user_id": viewer_id})
    assert refused.status_code == 422 and "member of staff" in refused.text

    acknowledged = client.post("/qc/alerts", headers=auth_headers, json={
        "fingerprint": rate["fingerprint"], "assigned_to_user_id": lab.user_id, "note": "Checking the May batches"})
    assert acknowledged.status_code == 201, acknowledged.text
    body = acknowledged.json()
    assert (body["status"], body["assigned_to_user_id"], body["acknowledgement_note"]) == (
        "Acknowledged", lab.user_id, "Checking the May batches")
    assert body["acknowledged_by"] and body["acknowledged_at"] and body["alert_id"]
    again = client.post("/qc/alerts", headers=auth_headers, json={"fingerprint": rate["fingerprint"]})
    assert again.status_code == 409

    alert_id = body["alert_id"]
    for short in ("", "ok"):
        assert client.post(f"/qc/alerts/{alert_id}/resolve", headers=auth_headers,
                           json={"resolution": short}).status_code == 422
    assert client.post(f"/qc/alerts/{alert_id}/resolve", headers=lab_h,
                       json={"resolution": "Media lot replaced"}).status_code == 403
    resolved = client.post(f"/qc/alerts/{alert_id}/resolve", headers=auth_headers,
                           json={"resolution": "Media lot 2026-05 replaced; June rate back in range"})
    assert resolved.status_code == 200, resolved.text
    assert (resolved.json()["status"], resolved.json()["resolution"]) == (
        "Resolved", "Media lot 2026-05 replaced; June rate back in range")
    assert resolved.json()["resolved_by"] and resolved.json()["resolved_at"]
    assert client.post(f"/qc/alerts/{alert_id}/resolve", headers=auth_headers,
                       json={"resolution": "again"}).status_code == 409

    # A new run: May's rate alert is gone and June's is new. The Open batch alert is replaced by the run; the resolved
    # one is kept, marked as no longer detected.
    _qc_returns(monkeypatch, LATER)
    after = _alerts(client, lab_h)["alerts"]
    assert [(a["period"], a["status"], a["still_detected"]) for a in after] == [
        ("2026-06", "Open", True), ("2026-05", "Resolved", False)]
    assert [a["status"] for a in _alerts(client, auth_headers, status="Resolved")["alerts"]] == ["Resolved"]

    # Acting on alerts is audited (BR8.5).
    events = db_session.query(AuditEvent).filter(AuditEvent.target_type == "qc_alert",
                                                 AuditEvent.target_id == str(alert_id)).all()
    assert {e.event_type for e in events} >= {"record.created", "record.updated"}


def test_fr8_6_another_organization_cannot_resolve_an_alert(client, auth_headers, db_session, admin_org_id, monkeypatch):
    _qc_returns(monkeypatch, RATE)
    rate = _alerts(client, auth_headers)["alerts"][0]
    alert_id = client.post("/qc/alerts", headers=auth_headers, json={"fingerprint": rate["fingerprint"]}).json()["alert_id"]
    other = add_organization(db_session, "qc-other")
    add_user(db_session, other.organization_id, "qc_other_admin", "admin")
    other_h = headers(login(client, "qc_other_admin"))
    assert client.post(f"/qc/alerts/{alert_id}/resolve", headers=other_h,
                       json={"resolution": "Not ours to resolve"}).status_code == 404
    assert _alerts(client, other_h)["alerts"][0]["status"] == "Open"


STUB = {"model_name": "stub", "model_version": "0", "probability": 0.42, "probability_percent": 42.0,
        "confidence_lower": None, "confidence_upper": None, "risk_band": "Moderate", "feature_schema_version": "v1",
        "uncertainty_level": "high", "is_ood": False, "ood_reasons": [], "similar_cases": [],
        "shap_values": {"contributions": [], "base_value": 0}}
INPUTS = {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "protocol_name": "CIDR"}


def _predict(client, h, transfer_id=None):
    response = client.post("/predict/pregnancy", headers=h, json={**INPUTS, "transfer_id": transfer_id})
    assert response.status_code == 200, response.text
    return response.json()


def _mark(client, h, prediction_id, selected=True):
    return client.patch(f"/predict/{prediction_id}/selection", headers=h, json={"selected": selected})


def test_fr5_20_fr5_21_one_estimate_counts_chosen_before_the_transfer(client, auth_headers, db_session, admin_org_id,
                                                                      monkeypatch):
    monkeypatch.setattr("ml.predict.get_predictor", lambda: SimpleNamespace(predict=lambda features: dict(STUB)))
    today = date.today()
    coming = ETTransfer(organization_id=admin_org_id, et_date=today + timedelta(days=5))
    known = ETTransfer(organization_id=admin_org_id, et_date=today - timedelta(days=40), pc1_result="Pregnant")
    passed = ETTransfer(organization_id=admin_org_id, et_date=today - timedelta(days=3))
    checked = ETTransfer(organization_id=admin_org_id, et_date=today - timedelta(days=35))
    db_session.add_all([coming, known, passed, checked])
    db_session.flush()
    # An outcome recorded as a pregnancy check only (no first-check result on the transfer) also counts as known.
    db_session.add(PregnancyCheck(organization_id=admin_org_id, transfer_id=checked.transfer_id,
                                  check_date=today - timedelta(days=5), result="Open"))
    db_session.flush()

    # Made after the outcome was recorded: retrospective, and it never counts (FR5.20).
    late = _predict(client, auth_headers, known.transfer_id)
    assert (late["is_retrospective"], late["state"]) == (True, "Retrospective")
    refused = _mark(client, auth_headers, late["prediction_id"])
    assert refused.status_code == 422 and "retrospective" in refused.text
    assert _predict(client, auth_headers, checked.transfer_id)["state"] == "Retrospective"

    first = _predict(client, auth_headers, coming.transfer_id)
    second = _predict(client, auth_headers, coming.transfer_id)
    assert (first["is_retrospective"], first["state"]) == (False, "Exploratory")
    unlinked = _predict(client, auth_headers)
    assert _mark(client, auth_headers, unlinked["prediction_id"]).status_code == 422

    used = _mark(client, auth_headers, first["prediction_id"])
    assert used.status_code == 200, used.text
    assert (used.json()["state"], used.json()["counts_in_monitoring"]) == ("Used", True)
    assert used.json()["used_marked_at"]
    doubled = _mark(client, auth_headers, second["prediction_id"])
    assert doubled.status_code == 409 and str(first["prediction_id"]) in doubled.text
    assert _mark(client, auth_headers, first["prediction_id"], selected=False).json()["state"] == "Exploratory"
    assert _mark(client, auth_headers, second["prediction_id"]).json()["state"] == "Used"

    # Chosen before the transfer, and not changed after it.
    after = _predict(client, auth_headers, passed.transfer_id)
    assert after["is_retrospective"] is False
    too_late = _mark(client, auth_headers, after["prediction_id"])
    assert too_late.status_code == 422 and "before the transfer" in too_late.text

    outcome = client.patch(f"/predict/{second['prediction_id']}/outcome", headers=auth_headers,
                           json={"actual_outcome": "Pregnant"})
    assert (outcome.json()["state"], outcome.json()["counts_in_monitoring"]) == ("Resolved", True)
    history = client.get("/predict/history", headers=auth_headers, params={"transfer_id": coming.transfer_id}).json()
    assert sorted(p["state"] for p in history["predictions"]) == ["Exploratory", "Resolved"]


@pytest.mark.filterwarnings("ignore:transaction already deassociated from connection")
def test_fr5_21_the_database_keeps_one_used_estimate_per_transfer(db_session, admin_org_id):
    transfer, other = (ETTransfer(organization_id=admin_org_id, et_date=date.today() + timedelta(days=5))
                       for _ in range(2))
    db_session.add_all([transfer, other])
    db_session.flush()

    def estimate(on=transfer, **fields):
        return Prediction(organization_id=admin_org_id, transfer_id=on.transfer_id if on else None, model_name="stub",
                          probability=0.4, **fields)

    db_session.add(estimate(selected_for_case=True))
    db_session.flush()
    # A second used estimate for the transfer; a used one that is retrospective, or linked to no transfer.
    for broken in (estimate(selected_for_case=True), estimate(on=other, selected_for_case=True, is_retrospective=True),
                   estimate(on=None, selected_for_case=True)):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.add(broken)
                db_session.flush()
