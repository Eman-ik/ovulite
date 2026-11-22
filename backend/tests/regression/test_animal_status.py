"""SRS FR2.27 (the Must gaps, step 21): an animal is Active, Sold or moved, Died or Culled, with a date and reason.

An animal that is not Active cannot be scheduled from its status date on: no OPU session for a donor; no transfer,
protocol enrolment, insemination or planned transfer for a recipient. Her history stays: what was recorded before the
date can be read and edited, and an earlier event can still be entered. A sire's status blocks nothing (frozen semen
outlives the bull; DEC-120). Before: an animal could only be deactivated, and even that scheduled nothing less.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.recipient import Recipient
from tests.et_numbers import next_et_number

TODAY = date.today()


def _day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def _refused(response, code, *words):
    assert response.status_code == code, response.text
    detail = response.json()["detail"]
    assert all(w in str(detail) for w in words), detail
    return detail


def _recipient(client, h):
    return _ok(client.post("/recipients/", headers=h, json={"tag_id": f"STAT-R-{next_et_number()}"}), 201)


def _status(client, h, kind, animal, **body):
    key = {"recipients": "recipient_id", "donors": "donor_id", "sires": "sire_id"}[kind]
    return client.post(f"/{kind}/{animal[key]}/status", headers=h, json=body, params={"version": animal["version"]})


def _transfer(client, h, recipient_id, on):
    return client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": on,
                                                         "recipient_id": recipient_id})


def test_fr2_27_a_status_other_than_active_needs_its_date_and_reason(client, auth_headers):
    h, cow = auth_headers, _recipient(client, auth_headers)
    assert _status(client, h, "recipients", cow, status="Died").status_code == 422  # no reason
    _refused(_status(client, h, "recipients", cow, status="Died", reason="   ", status_date=_day(-3)), 422,
             "Give the reason")
    _refused(_status(client, h, "recipients", cow, status="Died", reason="found dead"), 422, "Give the date")
    assert _status(client, h, "recipients", cow, status="Died", reason="x", status_date=_day(1)).status_code == 422
    assert _status(client, h, "recipients", cow, status="Lost", reason="x", status_date=_day(0)).status_code == 422
    died = _ok(_status(client, h, "recipients", cow, status="Died", reason="found dead", status_date=_day(-3)))
    assert (died["status"], died["status_date"], died["status_reason"]) == ("Died", _day(-3), "found dead")
    history = _ok(client.get(f"/recipients/{cow['recipient_id']}/status-history", headers=h))
    assert [(c["status"], c["reason"], c["changed_by"]) for c in history] == [("Died", "found dead", "admin")]


def test_fr2_27_the_database_holds_the_rule_too(db_session, admin_org_id):
    db_session.add(Recipient(organization_id=admin_org_id, tag_id="STAT-DB-1", status="Died"))  # no date, no reason
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_fr2_27_a_recipient_sold_cannot_be_scheduled_from_her_date(client, auth_headers):
    h, cow = auth_headers, _recipient(client, auth_headers)
    _ok(_status(client, h, "recipients", cow, status="Sold or moved", reason="sold to a client", status_date=_day(-10)))
    _refused(_transfer(client, h, cow["recipient_id"], _day(0)), 409, "is recorded as sold or moved", "FR2.27")
    _refused(_transfer(client, h, cow["recipient_id"], _day(-10)), 409, "FR2.27")  # her status date itself
    protocol = _ok(client.post("/protocols/", headers=h, json={"name": f"STAT-P-{next_et_number()}"}), 201)
    _refused(client.post("/vet/enrollments", headers=h, json={"recipient_id": cow["recipient_id"],
                         "protocol_id": protocol["protocol_id"], "start_date": _day(0)}), 409, "FR2.27")
    _refused(client.post("/inseminations/", headers=h, json={"recipient_id": cow["recipient_id"],
                         "decision": "Inseminated", "insemination_date": _day(0)}), 409, "FR2.27")
    embryo = _ok(client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "fresh_or_frozen": "Fresh",
                                                           "status": "Transferable"}), 201)
    _refused(client.post("/vet/planned-transfers", headers=h, json={"recipient_id": cow["recipient_id"],
                         "embryo_id": embryo["embryo_id"], "planned_date": _day(0)}), 409, "FR2.27")
    # Her history stays: an earlier transfer can still be entered, then read and edited.
    earlier = _ok(_transfer(client, h, cow["recipient_id"], _day(-20)), 201)
    edited = _ok(client.put(f"/transfers/{earlier['transfer_id']}", headers=h, json={"assistant_name": "checked"},
                            params={"version": earlier["version"]}))
    assert edited["assistant_name"] == "checked"


def test_fr2_27_a_status_date_cannot_come_before_what_is_recorded(client, auth_headers):
    h, cow = auth_headers, _recipient(client, auth_headers)
    done = _ok(_transfer(client, h, cow["recipient_id"], _day(-5)), 201)
    _refused(_status(client, h, "recipients", cow, status="Culled", reason="lame", status_date=_day(-7)), 409,
             f"ET {done['et_number']} on {_day(-5)}")
    culled = _ok(_status(client, h, "recipients", cow, status="Culled", reason="lame", status_date=_day(-4)))
    assert culled["status"] == "Culled"


def test_fr2_27_a_status_recorded_in_error_is_set_back_to_active(client, auth_headers):
    h, cow = auth_headers, _recipient(client, auth_headers)
    died = _ok(_status(client, h, "recipients", cow, status="Died", reason="wrong cow", status_date=_day(-1)))
    _refused(_transfer(client, h, cow["recipient_id"], _day(0)), 409, "FR2.27")
    back = _ok(_status(client, h, "recipients", died, status="Active", reason="entered for the wrong cow"))
    assert (back["status"], back["status_date"]) == ("Active", None)
    _ok(_transfer(client, h, cow["recipient_id"], _day(0)), 201)
    history = _ok(client.get(f"/recipients/{cow['recipient_id']}/status-history", headers=h))
    assert [c["status"] for c in history] == ["Active", "Died"]  # newest first, both kept


def test_fr2_27_a_deactivated_recipient_cannot_be_scheduled(client, auth_headers):
    h, cow = auth_headers, _recipient(client, auth_headers)
    assert client.delete(f"/recipients/{cow['recipient_id']}", headers=h).status_code == 204
    _refused(_transfer(client, h, cow["recipient_id"], _day(0)), 409, "is deactivated")


def test_fr2_27_a_donor_gone_gets_no_new_opu_session(client, auth_headers):
    h = auth_headers
    gone = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STAT-D-{next_et_number()}"}), 201)
    other = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STAT-D-{next_et_number()}"}), 201)
    old = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": gone["donor_id"], "opu_date": _day(-30)}), 201)
    _refused(_status(client, h, "donors", gone, status="Culled", reason="old age", status_date=_day(-31)), 409,
             f"OPU session #{old['opu_id']}")
    _ok(_status(client, h, "donors", gone, status="Culled", reason="old age", status_date=_day(-10)))
    _refused(client.post("/opu-sessions/", headers=h, json={"donor_id": gone["donor_id"], "opu_date": _day(0)}), 409,
             "is recorded as culled")
    _refused(client.post("/opu-sessions/", headers=h, json={"donor_ids": [other["donor_id"], gone["donor_id"]],
                                                            "opu_date": _day(0)}), 409, "FR2.27")  # pooled
    _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": gone["donor_id"], "opu_date": _day(-12)}), 201)
    _ok(client.put(f"/opu-sessions/{old['opu_id']}", headers=h, json={"notes": "checked"}))  # history stays editable
    _refused(client.put(f"/opu-sessions/{old['opu_id']}", headers=h, json={"opu_date": _day(-5)},
                        params={"reason": "the date was misread"}), 409, "FR2.27")


def test_fr2_27_a_sire_status_is_kept_and_blocks_nothing(client, auth_headers):
    h = auth_headers
    sire = _ok(client.post("/sires/", headers=h, json={"name": f"STAT-S-{next_et_number()}"}), 201)
    died = _ok(_status(client, h, "sires", sire, status="Died", reason="old age", status_date=_day(-100)))
    assert died["status"] == "Died"
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STAT-SD-{next_et_number()}"}), 201)
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(-2)}), 201)
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h, json={"ivm_date": _day(-2)}), 201)
    _ok(client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                      "sire_id": sire["sire_id"], "ivf_date": _day(-1)}), 201)
