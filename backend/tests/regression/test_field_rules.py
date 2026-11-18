"""Regression: the field rules (SRS FR4.18, FR4.19, FR4.29; §3.12.3, §3.12.5; migration 035; DEC-107 step 11).

None of the three existed: a transfer went to a recipient evaluated Not Recommended with no reason kept, no embryo
could be reserved for a planned transfer (nor a cancelled one's embryo given its fate), and a treatment cycle ended
only as "Completed" or "Withdrawn", by hand, with no outcome.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Recipient
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.planned_transfer import PlannedTransfer
from app.models.protocol import Protocol
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.synchronization_enrollment import SynchronizationEnrollment

from ..et_numbers import next_et_number
from .two_organizations import add_user, headers, login

TODAY = date.today()


@pytest.fixture
def vet(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "fr_vet", "veterinarian")
    return headers(login(client, "fr_vet"))


def _cow(db_session, org, tag):
    cow = Recipient(organization_id=org, tag_id=tag)
    db_session.add(cow)
    db_session.flush()
    return cow


def _embryo(db_session, org, kind="fresh"):
    fields = {"fresh": {"fresh_or_frozen": "Fresh", "status": "Transferable"},
              "frozen": {"fresh_or_frozen": "Frozen", "status": "Frozen", "freezing_date": date(2025, 1, 5)},
              "thawed": {"fresh_or_frozen": "Frozen", "status": "Thawed", "freezing_date": date(2025, 1, 5)}}[kind]
    embryo = Embryo(organization_id=org, stage=7, grade=1, **fields)
    db_session.add(embryo)
    db_session.flush()
    if kind == "thawed":
        db_session.add(EmbryoThaw(organization_id=org, embryo_id=embryo.embryo_id, survived=True,
                                  thawed_at=datetime.now(timezone.utc) - timedelta(hours=2)))
        db_session.flush()
    return embryo


def _transfer(client, h, recipient_id, embryo_id=None, expected=201, **params):
    response = client.post("/transfers/", headers=h, params=params, json={
        "et_number": next_et_number(), "et_date": TODAY.isoformat(), "recipient_id": recipient_id, "embryo_id": embryo_id})
    assert response.status_code == expected, response.text
    return response.json()


def _plan(client, h, recipient_id, embryo_id, expected=201, on=TODAY):
    response = client.post("/vet/planned-transfers", headers=h, json={
        "recipient_id": recipient_id, "embryo_id": embryo_id, "planned_date": on.isoformat()})
    assert response.status_code == expected, response.text
    return response.json()


def test_fr4_18_a_recipient_evaluated_not_recommended_takes_a_transfer_only_with_the_reason(
        client, auth_headers, db_session, admin_org_id, vet):
    org = admin_org_id
    cow, fine = _cow(db_session, org, "FR-NR-1"), _cow(db_session, org, "FR-OK-1")
    later = _cow(db_session, org, "FR-LATE-1")
    db_session.add_all([
        RecipientEvaluation(organization_id=org, recipient_id=cow.recipient_id, evaluation_date=TODAY - timedelta(days=1),
                            eligibility="Not Recommended"),
        RecipientEvaluation(organization_id=org, recipient_id=fine.recipient_id, evaluation_date=TODAY,
                            eligibility="Acceptable"),
        # An evaluation after the transfer's date does not decide it.
        RecipientEvaluation(organization_id=org, recipient_id=later.recipient_id,
                            evaluation_date=TODAY + timedelta(days=2), eligibility="Not Recommended"),
    ])
    db_session.flush()

    refused = client.post("/transfers/", headers=vet, json={
        "et_number": next_et_number(), "et_date": TODAY.isoformat(), "recipient_id": cow.recipient_id})
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "eligibility_override_required"
    assert "FR-NR-1 was evaluated Not Recommended" in refused.json()["detail"]["message"]
    saved = _transfer(client, vet, cow.recipient_id, override_reason="the owner insists; CL palpated on the day")
    assert saved["eligibility_override_reason"] == "the owner insists; CL palpated on the day"
    assert _transfer(client, vet, fine.recipient_id)["eligibility_override_reason"] is None
    assert _transfer(client, vet, later.recipient_id)["eligibility_override_reason"] is None


def test_fr4_18_overrides_are_counted_in_analytics(client, auth_headers, db_session, admin_org_id, analytics_records, vet):
    cow = _cow(db_session, admin_org_id, "FR-NR-2")
    db_session.add(RecipientEvaluation(organization_id=admin_org_id, recipient_id=cow.recipient_id,
                                       evaluation_date=TODAY, eligibility="Not Recommended"))
    db_session.flush()
    _transfer(client, vet, cow.recipient_id, override_reason="no other recipient ready")
    funnel = client.get("/analytics/funnel", headers=auth_headers)
    assert funnel.status_code == 200, funnel.text
    line = next(c for c in funnel.json()["coverage"] if c["label"] == "Eligibility override recorded")
    assert line["count"] == 1 and line["total"] >= 25


def test_fr4_19_an_embryo_is_reserved_for_one_planned_transfer_which_the_transfer_carries_out(
        client, auth_headers, db_session, admin_org_id, vet):
    org = admin_org_id
    cow, other = _cow(db_session, org, "FR-PL-1"), _cow(db_session, org, "FR-PL-2")
    embryo, spare = _embryo(db_session, org), _embryo(db_session, org)
    plan = _plan(client, vet, cow.recipient_id, embryo.embryo_id)
    assert (plan["status"], plan["state"], db_session.get(Embryo, embryo.embryo_id).status) == ("Planned", "today", "Assigned")
    assert "already reserved" in _plan(client, vet, other.recipient_id, embryo.embryo_id, expected=409)["detail"]
    assert "reserved for recipient FR-PL-1" in _transfer(client, vet, other.recipient_id, embryo.embryo_id, expected=409)["detail"]
    assert "Use that embryo" in _transfer(client, vet, cow.recipient_id, spare.embryo_id, expected=409)["detail"]
    done = _transfer(client, vet, cow.recipient_id, embryo.embryo_id)
    closed = client.get("/vet/planned-transfers", headers=vet, params={"status": "Done"}).json()
    assert [(p["planned_id"], p["transfer_id"]) for p in closed if p["planned_id"] == plan["planned_id"]] == [
        (plan["planned_id"], done["transfer_id"])]
    assert db_session.get(Embryo, embryo.embryo_id).status == "Transferred"
    # A recipient awaiting her check takes no new plan (FR4.15).
    assert _plan(client, vet, cow.recipient_id, spare.embryo_id, expected=409)


def test_fr4_19_a_cancelled_plan_gives_the_embryo_the_fate_its_state_allows(client, db_session, admin_org_id, vet):
    org = admin_org_id
    cases = {kind: (_cow(db_session, org, f"FR-CX-{kind}"), _embryo(db_session, org, kind)) for kind in ("fresh", "frozen", "thawed")}
    plans = {kind: _plan(client, vet, cow.recipient_id, embryo.embryo_id) for kind, (cow, embryo) in cases.items()}

    def cancel(kind, fate, expected=200):
        response = client.post(f"/vet/planned-transfers/{plans[kind]['planned_id']}/cancel", headers=vet,
                               json={"reason": "recipient rejected on the day", "embryo_fate": fate})
        assert response.status_code == expected, response.text
        return response.json()

    assert "never thawed" in cancel("frozen", "Discarded", 422)["detail"]
    assert cancel("frozen", "Returned to stock")["embryo_fate"] == "Returned to stock"
    assert db_session.get(Embryo, cases["frozen"][1].embryo_id).status == "Frozen"
    assert "never frozen again" in cancel("thawed", "Returned to stock", 422)["detail"]
    cancel("thawed", "Discarded")
    thawed = db_session.get(Embryo, cases["thawed"][1].embryo_id)
    assert (thawed.status, thawed.discarded_reason) == ("Discarded", "Planned transfer cancelled: recipient rejected on the day")
    cancel("fresh", "Returned to stock")
    assert db_session.get(Embryo, cases["fresh"][1].embryo_id).status == "Transferable"
    assert cancel("fresh", "Discarded", 409)  # a cancelled plan is not cancelled again


def test_fr4_19_a_plan_past_its_day_is_listed_for_action(client, auth_headers, db_session, admin_org_id):
    org = admin_org_id
    states = {}
    for days, tag in ((3, "stale"), (1, "past"), (0, "today"), (-5, "upcoming")):
        cow, embryo = _cow(db_session, org, f"FR-ST-{tag}"), _embryo(db_session, org)
        db_session.add(PlannedTransfer(organization_id=org, recipient_id=cow.recipient_id, embryo_id=embryo.embryo_id,
                                       planned_date=TODAY - timedelta(days=days)))
        states[f"FR-ST-{tag}"] = tag
    db_session.flush()
    listed = {p["recipient_tag"]: p["state"] for p in client.get("/vet/worklist", headers=auth_headers).json()["planned_transfers"]}
    assert {tag: listed.get(tag) for tag in states} == states


def test_fr4_29_a_cycle_ends_with_its_outcome_and_is_not_reopened(client, db_session, admin_org_id, vet):
    org = admin_org_id
    protocol = Protocol(organization_id=org, name="FR protocol")
    db_session.add(protocol)
    db_session.flush()

    def cycle(tag):
        cow = _cow(db_session, org, tag)
        enrollment = SynchronizationEnrollment(organization_id=org, recipient_id=cow.recipient_id,
                                               protocol_id=protocol.protocol_id, start_date=TODAY - timedelta(days=8))
        db_session.add(enrollment)
        db_session.flush()
        return cow, enrollment

    def end(enrollment, expected=200, **body):
        response = client.post(f"/vet/enrollments/{enrollment.enrollment_id}/end", headers=vet, json=body)
        assert response.status_code == expected, response.text
        return response.json()

    _, no_cl = cycle("FR-CY-1")
    assert "reason" in end(no_cl, 422, outcome="Not transferred")["detail"]
    ended = end(no_cl, outcome="Not transferred", reason="No CL")
    assert (ended["status"], ended["outcome"], ended["outcome_reason"], ended["ended_on"]) == (
        "Completed", "Not transferred", "No CL", TODAY.isoformat())
    assert "not reopened" in end(no_cl, 409, outcome="Cancelled", reason="changed my mind")["detail"]
    assert end(no_cl, 422, outcome="Transferred")  # Transferred comes only from a saved transfer

    _, sick = cycle("FR-CY-2")
    cancelled = end(sick, outcome="Cancelled", reason="Sick")
    assert (cancelled["status"], db_session.get(SynchronizationEnrollment, sick.enrollment_id).withdrawn_reason) == (
        "Withdrawn", "Sick")

    cow, transferred = cycle("FR-CY-3")
    saved = _transfer(client, vet, cow.recipient_id)
    db_session.expire_all()
    done = db_session.get(SynchronizationEnrollment, transferred.enrollment_id)
    assert (done.status, done.outcome, done.transfer_id, done.ended_on) == ("Completed", "Transferred", saved["transfer_id"], TODAY)

    # A cycle is not ended by setting its status, nor while a transfer is planned for her.
    cow4, patched = cycle("FR-CY-4")
    assert client.patch(f"/vet/enrollments/{patched.enrollment_id}", headers=vet,
                        json={"status": "Completed"}).status_code == 422
    _plan(client, vet, cow4.recipient_id, _embryo(db_session, org).embryo_id)
    assert "cancel it first" in end(patched, 409, outcome="Inseminated")["detail"]


def test_the_importer_reads_a_case_rule_as_conditional_not_as_allowed_values():
    """The importer's offline check once read "CASE WHEN outcome IN ('Not transferred', 'Cancelled') THEN a reason"
    as "outcome may only be Not transferred or Cancelled", and refused all 764 imported cycles' "Transferred"."""
    from app.services.dataset_import import _check_rules

    rules, unparsed = _check_rules(SynchronizationEnrollment.__table__)
    assert [arg for kind, arg in rules["outcome"] if kind == "in"] == [
        {"Transferred", "Inseminated", "Not transferred", "Cancelled"}]
    assert any(text.upper().startswith("CASE") for text in unparsed)


def test_fr4_29_the_database_holds_the_status_to_the_outcome(db_session, admin_org_id):
    cow = _cow(db_session, admin_org_id, "FR-DB-1")
    protocol = Protocol(organization_id=admin_org_id, name="FR db protocol")
    db_session.add(protocol)
    db_session.flush()
    db_session.add(SynchronizationEnrollment(organization_id=admin_org_id, recipient_id=cow.recipient_id,
                                             protocol_id=protocol.protocol_id, start_date=TODAY, status="Completed"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
