"""Regression: the veterinarian's worklist (SRS FR4.12, FR4.21, Appendix F; demo critical path step 10, DEC-107).

Activity & Tasks computed "check due" in the browser: a transfer lost to follow-up still showed as overdue, a Recheck
counted as a result so an unresolved recheck never showed (FR4.21), second checks and inseminations were not there,
and the vet board used other day limits. Now one worklist on the server follows Appendix F.
"""
from datetime import date, timedelta

from app.models import ETTransfer, Recipient
from app.models.calving_record import CalvingRecord
from app.models.insemination import InseminationCycle
from app.models.pregnancy_check import PregnancyCheck
from app.models.protocol import Protocol
from app.models.protocol_step import ProtocolStep
from app.models.synchronization_enrollment import SynchronizationEnrollment

from ..et_numbers import next_et_number
from .two_organizations import add_user, headers, login

TODAY = date.today()


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def _transfer(db_session, org_id, days_ago, *checks, **fields):
    """A transfer `days_ago`, with check records given as (days ago, result)."""
    t = ETTransfer(organization_id=org_id, et_number=next_et_number(), et_date=_ago(days_ago), **fields)
    db_session.add(t)
    db_session.flush()
    for when, result in checks:
        db_session.add(PregnancyCheck(organization_id=org_id, transfer_id=t.transfer_id, check_date=_ago(when),
                                      result=result, days_post_transfer=days_ago - when))
    db_session.flush()
    return t


def _worklist(client, h):
    response = client.get("/vet/worklist", headers=h)
    assert response.status_code == 200, response.text
    return response.json()


def test_fr4_12_fr4_21_each_transfer_check_is_listed_by_the_appendix_f_windows(client, auth_headers, db_session,
                                                                               admin_org_id):
    org = admin_org_id
    t = {
        "first due": _transfer(db_session, org, 30),
        "first overdue": _transfer(db_session, org, 70),
        "too early": _transfer(db_session, org, 10),
        "lost to follow-up": _transfer(db_session, org, 70, follow_up_lost_on=_ago(5), follow_up_lost_reason="Sold"),
        "recheck overdue": _transfer(db_session, org, 50, (30, "Recheck")),
        "recheck due": _transfer(db_session, org, 40, (5, "Recheck")),
        "second": _transfer(db_session, org, 90, (60, "Pregnant")),
        "calved": _transfer(db_session, org, 280, (250, "Pregnant")),
        "both checks": _transfer(db_session, org, 120, (90, "Pregnant"), (40, "Pregnant")),
        "open": _transfer(db_session, org, 60, (30, "Open")),
        "older record pregnant": _transfer(db_session, org, 100, pc1_date=_ago(70), pc1_result="Pregnant"),
        "older record open": _transfer(db_session, org, 100, pc1_date=_ago(70), pc1_result="Open"),
        "past the hold": _transfer(db_session, org, 320, (290, "Pregnant")),
    }
    db_session.add(CalvingRecord(organization_id=org, transfer_id=t["calved"].transfer_id, outcome="Live Birth",
                                 calving_date=_ago(1)))
    db_session.flush()

    body = _worklist(client, auth_headers)
    listed = {c["transfer_id"]: (c["kind"], c["state"]) for c in body["checks"]}
    found = {name: listed.get(record.transfer_id) for name, record in t.items()}
    assert found == {
        "first due": ("first", "due"), "first overdue": ("first", "overdue"), "too early": None,
        "lost to follow-up": None, "recheck overdue": ("recheck", "overdue"), "recheck due": ("recheck", "due"),
        "second": ("second", "to schedule"), "calved": None, "both checks": None, "open": None,
        "older record pregnant": ("second", "to schedule"), "older record open": None, "past the hold": None,
    }
    assert body["windows"]["first_check_from"] == 25 and body["windows"]["recheck_overdue_after"] == 21
    # Overdue first, then due, then the second checks to schedule.
    states = [c["state"] for c in body["checks"]]
    assert states == sorted(states, key={"overdue": 0, "due": 1, "to schedule": 2}.get)


def test_fr4_12_transfer_days_treatments_and_inseminations_for_their_readers(client, auth_headers, db_session,
                                                                             admin_org_id):
    org = admin_org_id
    cow = Recipient(organization_id=org, tag_id="WL-COW-1")
    protocol = Protocol(organization_id=org, name="WL protocol")
    db_session.add_all([cow, protocol])
    db_session.flush()
    db_session.add_all([
        ProtocolStep(organization_id=org, protocol_id=protocol.protocol_id, day_offset=0, step_name="CIDR in", drug_name="CIDR"),
        ProtocolStep(organization_id=org, protocol_id=protocol.protocol_id, day_offset=7, step_name="Transfer",
                     is_transfer_day=True),
        SynchronizationEnrollment(organization_id=org, recipient_id=cow.recipient_id, protocol_id=protocol.protocol_id,
                                  start_date=_ago(7), status="Active"),
        InseminationCycle(organization_id=org, animal_tag="WL-AI-1", decision="Inseminated", insemination_date=_ago(35)),
        InseminationCycle(organization_id=org, animal_tag="WL-AI-2", decision="Inseminated", insemination_date=_ago(10)),
    ])
    db_session.flush()

    body = _worklist(client, auth_headers)
    day = next(d for d in body["transfer_days"] if d["recipient_tag"] == "WL-COW-1")
    assert (day["state"], day["transfer_due_date"], day["eligibility"]) == ("today", TODAY.isoformat(), None)
    steps = {s["step_name"]: s["state"] for s in body["treatments"] if s["recipient_tag"] == "WL-COW-1"}
    assert steps["CIDR in"] == "Overdue" and "Transfer" in steps
    tags = [c["animal_tag"] for c in body["inseminations"]]
    assert "WL-AI-1" in tags and "WL-AI-2" not in tags  # due from 30 days after the insemination

    # The embryologist reads the worklist but not inseminations: that part is left out, not shown empty.
    add_user(db_session, org, "wl_lab", "embryologist")
    assert _worklist(client, headers(login(client, "wl_lab")))["inseminations"] is None
    add_user(db_session, org, "wl_vet", "veterinarian")
    assert "WL-AI-1" in [c["animal_tag"] for c in _worklist(client, headers(login(client, "wl_vet")))["inseminations"]]
