"""Regression: review flags with a lifecycle, lost to follow-up, and the check's method (SRS FR2.48, UC-31, FR4.20,
FR4.23, FR7.23; migrations 032 and 033, PLAN step 3.2, DEC-104, DEC-105).

The import's open questions sat in a JSON list nobody could answer or close; now each is a record that a veterinarian
answers (the vet team's answer) and an administrator closes, saying what was done or why it is not an issue. A
transfer whose recipient could not be checked stayed "awaiting" forever; now it is recorded as lost to follow-up with
a reason, takes no check, and is counted apart from the rate and from the transfers awaiting a result.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, CaseMetadata, ETTransfer, ReviewFlag
from app.models.record_correction import RecordCorrection
from app.services.review_flags import sync_from_cases

from .two_organizations import add_organization, add_user, headers, login

QUESTIONS = [
    {"kind": "pc1_pregnant_pc2_open", "status": "awaiting veterinary confirmation",
     "detail": "Pregnant at PC1, not pregnant at PC2"},
    {"kind": "ambiguous_client", "status": "awaiting veterinary confirmation",
     "detail": "Client recorded as 'Dayzee Fahad'"},
]


def _flagged_transfer(db_session, org_id):
    transfer = ETTransfer(organization_id=org_id, et_date=date(2025, 3, 1))
    db_session.add(transfer)
    db_session.flush()
    db_session.add(CaseMetadata(organization_id=org_id, transfer_id=transfer.transfer_id,
                                data={"review_flags": QUESTIONS}, source_type="dataset", version=1,
                                source_reference="test", updated_by="test"))
    db_session.flush()
    return transfer


def _open_questions(client, h, transfer_id):
    return client.get(f"/transfers/{transfer_id}", headers=h).json()["open_questions"]


def test_fr2_48_a_flag_is_answered_by_the_vet_team_and_closed_by_an_administrator(
        client, auth_headers, db_session, admin_org_id):
    transfer = _flagged_transfer(db_session, admin_org_id)
    assert sync_from_cases(db_session, admin_org_id) == 2
    assert sync_from_cases(db_session, admin_org_id) == 0  # an import run again copies nothing twice
    add_user(db_session, admin_org_id, "flag_vet", "veterinarian")
    add_user(db_session, admin_org_id, "flag_lab", "embryologist")
    vet, lab = headers(login(client, "flag_vet")), headers(login(client, "flag_lab"))

    assert client.get("/review-flags/", headers=lab).status_code == 403
    queue = client.get("/review-flags/", headers=vet, params={"transfer_id": transfer.transfer_id}).json()
    assert (queue["open_count"], [f["status"] for f in queue["items"]]) == (2, ["Open", "Open"])
    assert _open_questions(client, auth_headers, transfer.transfer_id) == 2
    loss, client_question = (next(f for f in queue["items"] if f["kind"] == k)
                             for k in ("pc1_pregnant_pc2_open", "ambiguous_client"))
    assert loss["kind_text"] == "Pregnant at PC1, not pregnant at PC2"

    assert client.post(f"/review-flags/{loss['flag_id']}/answer", headers=vet, json={"answer": "ok"}).status_code == 422
    answered = client.post(f"/review-flags/{loss['flag_id']}/answer", headers=vet,
                           json={"answer": "Aborted between the checks, on about day 50"})
    assert answered.status_code == 200 and answered.json()["status"] == "Answered", answered.text
    assert answered.json()["answered_by"] and answered.json()["answered_at"]
    assert client.post(f"/review-flags/{loss['flag_id']}/answer", headers=vet,
                       json={"answer": "Something else"}).status_code == 409

    # Only an administrator closes a flag, and an Open one only as "not an issue", saying why.
    assert client.post(f"/review-flags/{loss['flag_id']}/close", headers=vet,
                       json={"action_taken": "Loss recorded"}).status_code == 403
    assert client.post(f"/review-flags/{client_question['flag_id']}/close", headers=auth_headers,
                       json={"action_taken": "Merged the clients"}).status_code == 409
    assert client.post(f"/review-flags/{client_question['flag_id']}/close", headers=auth_headers,
                       json={"action_taken": "no", "not_an_issue": True}).status_code == 422
    not_an_issue = client.post(f"/review-flags/{client_question['flag_id']}/close", headers=auth_headers,
                               json={"action_taken": "The register names the client; kept as recorded",
                                     "not_an_issue": True})
    assert (not_an_issue.json()["status"], not_an_issue.json()["not_an_issue"]) == ("Closed", True)
    closed = client.post(f"/review-flags/{loss['flag_id']}/close", headers=auth_headers,
                         json={"action_taken": "Loss recorded on the transfer, dated from the vet team's answer"})
    assert closed.status_code == 200 and closed.json()["status"] == "Closed", closed.text
    assert client.post(f"/review-flags/{loss['flag_id']}/close", headers=auth_headers,
                       json={"action_taken": "again"}).status_code == 409
    assert _open_questions(client, auth_headers, transfer.transfer_id) == 0
    # Closing a flag changes no other record: the transfer is as it was.
    assert db_session.get(ETTransfer, transfer.transfer_id).pc1_result is None

    other = add_organization(db_session, "flags-other")
    add_user(db_session, other.organization_id, "flags_other_vet", "veterinarian")
    assert client.post(f"/review-flags/{loss['flag_id']}/answer", headers=headers(login(client, "flags_other_vet")),
                       json={"answer": "Not ours"}).status_code == 404
    events = db_session.query(AuditEvent).filter(AuditEvent.target_type == "review_flag",
                                                 AuditEvent.target_id == str(loss["flag_id"])).count()
    assert events >= 2  # answered, closed (BR2.48: the trail says who and when)


@pytest.mark.filterwarnings("ignore:transaction already deassociated from connection")
def test_dec170_an_administrators_answer_closes_the_flag_at_once(client, auth_headers, db_session, admin_org_id):
    """The owner, 8 December: a flag the administrator answered stayed in the queue as Answered until it was closed in a
    second step. Now an administrator's answer closes it, the answer standing as the action taken; a veterinarian's
    answer still waits for an administrator."""
    transfer = _flagged_transfer(db_session, admin_org_id)
    sync_from_cases(db_session, admin_org_id)
    add_user(db_session, admin_org_id, "flag_answer_vet", "veterinarian")
    vet = headers(login(client, "flag_answer_vet"))
    flags = client.get("/review-flags/", headers=auth_headers, params={"transfer_id": transfer.transfer_id}).json()["items"]
    first, second = flags
    by_admin = client.post(f"/review-flags/{first['flag_id']}/answer", headers=auth_headers,
                           json={"answer": "Checked with the vet team: kept as recorded"})
    body = by_admin.json()
    assert by_admin.status_code == 200 and body["status"] == "Closed", by_admin.text
    assert body["action_taken"] == body["answer"] == "Checked with the vet team: kept as recorded"
    assert body["closed_by"] and body["closed_at"] and body["answered_at"] and not body["not_an_issue"]
    assert client.post(f"/review-flags/{first['flag_id']}/close", headers=auth_headers,
                       json={"action_taken": "again"}).status_code == 409

    by_vet = client.post(f"/review-flags/{second['flag_id']}/answer", headers=vet, json={"answer": "The register is right"})
    assert by_vet.json()["status"] == "Answered" and by_vet.json()["closed_at"] is None
    queue = client.get("/review-flags/", headers=auth_headers, params={"transfer_id": transfer.transfer_id}).json()
    assert (queue["open_count"], queue["answered_count"], queue["closed_count"]) == (0, 1, 1)
    assert _open_questions(client, auth_headers, transfer.transfer_id) == 1  # the vet's answer waits for an administrator


def test_fr2_48_the_database_refuses_a_flag_answered_or_closed_without_words(db_session, admin_org_id):
    transfer = _flagged_transfer(db_session, admin_org_id)
    for broken in ({"status": "Answered"}, {"status": "Closed"}, {"record_type": "transfer", "transfer_id": None}):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.add(ReviewFlag(**{"organization_id": admin_org_id, "record_type": "transfer",
                                             "transfer_id": transfer.transfer_id, "kind": "k", "source_key": str(broken),
                                             **broken}))
                db_session.flush()


def test_fr4_20_a_recipient_that_could_not_be_checked_is_lost_to_follow_up(client, auth_headers, db_session,
                                                                           admin_org_id):
    today = date.today()
    transfer = ETTransfer(organization_id=admin_org_id, et_date=today - timedelta(days=40))
    checked = ETTransfer(organization_id=admin_org_id, et_date=today - timedelta(days=40), pc1_result="Open")
    db_session.add_all([transfer, checked])
    db_session.flush()
    add_user(db_session, admin_org_id, "follow_vet", "veterinarian")
    vet = headers(login(client, "follow_vet"))
    url = f"/vet/transfers/{transfer.transfer_id}/lost-to-follow-up"

    for refused in ({"lost_on": (today - timedelta(days=41)).isoformat(), "reason": "Sold"},
                    {"lost_on": (today + timedelta(days=1)).isoformat(), "reason": "Sold"},
                    {"lost_on": today.isoformat(), "reason": "Other"},
                    {"lost_on": today.isoformat(), "reason": "Stolen"}):
        assert client.post(url, headers=vet, json=refused).status_code == 422, refused
    assert client.post(f"/vet/transfers/{checked.transfer_id}/lost-to-follow-up", headers=vet,
                       json={"lost_on": today.isoformat(), "reason": "Sold"}).status_code == 409
    lost = client.post(url, headers=vet, json={"lost_on": (today - timedelta(days=5)).isoformat(), "reason": "Sold",
                                               "note": "Sold at the Okara market before PC1"})
    assert lost.status_code == 200, lost.text
    assert (lost.json()["follow_up_lost_reason"], lost.json()["follow_up_lost_note"]) == (
        "Sold", "Sold at the Okara market before PC1")
    assert client.post(url, headers=vet, json={"lost_on": today.isoformat(), "reason": "Died"}).status_code == 409
    check = client.post(f"/vet/transfers/{transfer.transfer_id}/pregnancy-checks", headers=vet,
                        json={"check_date": today.isoformat(), "result": "Pregnant"})
    assert check.status_code == 409 and "lost to follow-up" in check.text

    # Only an administrator clears it, as a correction with a reason, which is kept (FR2.46).
    assert client.delete(url, headers=vet, params={"reason": "entered on the wrong transfer"}).status_code == 403
    assert client.delete(url, headers=auth_headers).status_code == 422
    cleared = client.delete(url, headers=auth_headers, params={"reason": "entered on the wrong transfer"})
    assert cleared.status_code == 200 and cleared.json()["follow_up_lost_on"] is None, cleared.text
    kept = db_session.query(RecordCorrection).filter(RecordCorrection.transfer_id == transfer.transfer_id,
                                                     RecordCorrection.field == "follow_up_lost_on").one()
    assert kept.reason == "entered on the wrong transfer" and "Sold" in kept.old_value


def test_fr7_23_lost_to_follow_up_is_neither_a_result_nor_awaiting_one(client, auth_headers, db_session, admin_org_id):
    on = date(2025, 6, 15)
    for result, lost in (("Pregnant", False), ("Open", False), (None, False), (None, True)):
        db_session.add(ETTransfer(organization_id=admin_org_id, et_date=on, pc1_result=result,
                                  follow_up_lost_on=on + timedelta(days=20) if lost else None,
                                  follow_up_lost_reason="Died" if lost else None))
    db_session.flush()
    kpis = client.get("/dashboard/kpis", headers=auth_headers,
                      params={"date_from": "2025-06-01", "date_to": "2025-06-30"}).json()["kpis"]
    rate = next(k for k in kpis if k["key"] == "pregnancy_rate")
    assert (rate["value"], rate["n"], rate["awaiting"]) == (50.0, 2, 1)
    assert "1 lost to follow-up" in rate["detail"]


def test_fr4_23_a_check_records_its_method_as_the_srs_names_them(client, auth_headers, db_session, admin_org_id):
    transfer = ETTransfer(organization_id=admin_org_id, et_date=date.today() - timedelta(days=60))
    db_session.add(transfer)
    db_session.flush()
    url = f"/vet/transfers/{transfer.transfer_id}/pregnancy-checks"
    for old in ("Blood Test", "Other"):
        assert client.post(url, headers=auth_headers, json={
            "check_date": (date.today() - timedelta(days=30)).isoformat(), "result": "Pregnant",
            "method": old}).status_code == 422
    made = client.post(url, headers=auth_headers, json={
        "check_date": (date.today() - timedelta(days=30)).isoformat(), "result": "Pregnant",
        "method": "Blood Test (PAG)"})
    assert made.status_code == 201 and made.json()["method"] == "Blood Test (PAG)", made.text
