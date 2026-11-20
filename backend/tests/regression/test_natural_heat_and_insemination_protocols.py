"""SRS FR4.10, FR4.27, FR4.33 (Phase 1 step 22, migration 039).

Natural heat is a protocol with no hormone steps; a transfer on it records the observed estrus date, and its heat day
follows from that date. An insemination cycle can run a protocol template from its start date: its steps are
scheduled like a synchronization's, each treatment can carry out a step, and the steps still to give are on the
veterinarian's worklist until the decision is recorded. Before: no protocol type, no estrus date, and an insemination
could only be recorded whole, after the fact.
"""
from datetime import date, timedelta

from app.models.et_transfer import ETTransfer
from tests.et_numbers import next_et_number

TODAY = date.today()


def _day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def _refused(response, code, *words):
    assert response.status_code == code, response.text
    detail = str(response.json()["detail"])
    assert all(w in detail for w in words), detail


def _protocol(client, h, **body):
    return _ok(client.post("/protocols/", headers=h, json={"name": f"NH-P-{next_et_number()}", **body}), 201)


def _recipient(client, h):
    return _ok(client.post("/recipients/", headers=h, json={"tag_id": f"NH-R-{next_et_number()}"}), 201)["recipient_id"]


def _transfer(client, h, **fields):
    return client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(0),
                                                         "recipient_id": _recipient(client, h), **fields})


def test_fr4_10_natural_heat_is_a_protocol_with_no_hormone_steps(client, auth_headers):
    h = auth_headers
    natural = _protocol(client, h, protocol_type="Natural heat")
    assert natural["protocol_type"] == "Natural heat"
    _refused(client.post(f"/vet/protocols/{natural['protocol_id']}/steps", headers=h,
                         json={"day_offset": 0, "step_name": "GnRH"}), 422, "no hormone steps")
    synced = _protocol(client, h)
    assert synced["protocol_type"] == "Synchronization"
    _ok(client.post(f"/vet/protocols/{synced['protocol_id']}/steps", headers=h,
                    json={"day_offset": 0, "step_name": "GnRH"}), 201)
    _refused(client.put(f"/protocols/{synced['protocol_id']}", headers=h, json={"protocol_type": "Natural heat"},
                        params={"version": synced["version"]}), 422, "has steps")


def test_fr4_27_a_transfer_on_natural_heat_records_the_observed_estrus_date(client, auth_headers):
    h = auth_headers
    natural = _protocol(client, h, protocol_type="Natural heat")["protocol_id"]
    _refused(_transfer(client, h, protocol_id=natural), 422, "observed estrus date", "FR4.27")
    _refused(_transfer(client, h, protocol_id=natural, estrus_date=_day(-7), heat_observed=False), 422,
             "heat was not observed")
    _refused(_transfer(client, h, protocol_id=natural, estrus_date=_day(-7), heat_day=6), 422,
             "heat day says 6", "7 days before")
    assert _transfer(client, h, protocol_id=natural, estrus_date=_day(1)).status_code == 422  # in the future
    done = _ok(_transfer(client, h, protocol_id=natural, estrus_date=_day(-7)), 201)
    assert (done["estrus_date"], done["heat_day"], done["heat_observed"]) == (_day(-7), 7, True)
    # Synchronization asks for no estrus date; one given still sets the heat day.
    synced = _protocol(client, h)["protocol_id"]
    assert _ok(_transfer(client, h, protocol_id=synced), 201)["estrus_date"] is None
    assert _ok(_transfer(client, h, protocol_id=synced, estrus_date=_day(-6)), 201)["heat_day"] == 6


def test_fr4_27_an_imported_natural_heat_transfer_stays_editable(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    natural = _protocol(client, h, protocol_type="Natural heat")["protocol_id"]
    old = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=TODAY - timedelta(days=40),
                     protocol_id=natural, heat_day=7)  # as the register wrote it: no estrus date
    db_session.add(old)
    db_session.flush()
    read = _ok(client.get(f"/transfers/{old.transfer_id}", headers=h))
    _ok(client.put(f"/transfers/{old.transfer_id}", headers=h, json={"assistant_name": "checked"},
                   params={"version": read["version"]}))
    synced = _ok(_transfer(client, h, protocol_id=_protocol(client, h)["protocol_id"]), 201)
    _refused(client.put(f"/transfers/{synced['transfer_id']}", headers=h, json={"protocol_id": natural},
                        params={"version": synced["version"]}), 422, "observed estrus date")
    moved = _ok(client.put(f"/transfers/{synced['transfer_id']}", headers=h,
                           json={"protocol_id": natural, "estrus_date": _day(-8)},
                           params={"version": synced["version"], "reason": "it was natural heat"}))
    assert (moved["heat_day"], moved["heat_observed"]) == (8, True)  # filled on an edit too


def _cycle_protocol(client, h):
    p = _protocol(client, h)
    steps = [_ok(client.post(f"/vet/protocols/{p['protocol_id']}/steps", headers=h, json=body), 201)
             for body in ({"day_offset": 0, "step_name": "GnRH", "drug_name": "Fertagyl", "dosage": "2 ml"},
                          {"day_offset": 7, "step_name": "PGF"},
                          {"day_offset": 9, "step_name": "Timed AI"})]
    return p, steps


def test_fr4_33_an_insemination_runs_its_protocol_and_its_steps_reach_the_worklist(client, auth_headers):
    h = auth_headers
    protocol, (gnrh, pgf, ai_step) = _cycle_protocol(client, h)
    cow = _recipient(client, h)
    _refused(client.post("/inseminations/", headers=h, json={"recipient_id": cow, "decision": "Not recorded",
                         "protocol_id": protocol["protocol_id"]}), 422, "start date")
    _refused(client.post("/inseminations/", headers=h, json={"recipient_id": cow, "decision": "Not recorded"}), 422,
             "name the protocol")
    cycle = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": cow, "decision": "Not recorded", "protocol_id": protocol["protocol_id"],
        "protocol_start_date": _day(-7)}), 201)
    assert cycle["protocol_name"] == protocol["name"]
    assert [(s["step_name"], s["due_date"], s["state"]) for s in cycle["schedule"]] == [
        ("GnRH", _day(-7), "Overdue"), ("PGF", _day(0), "Due today"), ("Timed AI", _day(2), "Upcoming")]
    listed = lambda: [s["step_name"] for s in _ok(client.get("/vet/worklist", headers=h))["insemination_steps"]
                      if s["cycle_id"] == cycle["cycle_id"]]
    assert listed() == ["GnRH", "PGF", "Timed AI"]

    path = f"/inseminations/{cycle['cycle_id']}/treatments"
    _refused(client.post(path, headers=h, json={"protocol_step_id": gnrh["step_id"], "treatment_date": _day(-8)}),
             422, "before the protocol's start date")
    given = _ok(client.post(path, headers=h, json={"protocol_step_id": gnrh["step_id"], "treatment_date": _day(-7)}),
                201)
    assert given["schedule"][0]["state"] == "Done" and given["treatments"][0]["treatment"] == "GnRH · Fertagyl · 2 ml"
    _refused(client.post(path, headers=h, json={"protocol_step_id": gnrh["step_id"], "treatment_date": _day(-7)}),
             409, "already recorded")
    other, (other_step, _, _) = _cycle_protocol(client, h)
    _refused(client.post(path, headers=h, json={"protocol_step_id": other_step["step_id"], "treatment_date": _day(0)}),
             422, "not part of this cycle's protocol")
    _refused(client.post(path, headers=h, json={"treatment_date": _day(0)}), 422, "Say which treatment")
    assert listed() == ["PGF", "Timed AI"]

    decided = _ok(client.post(f"/inseminations/{cycle['cycle_id']}/decision", headers=h,
                              json={"decision": "Inseminated", "insemination_date": _day(0)}))
    assert decided["decision"] == "Inseminated" and decided["insemination_date"] == _day(0)
    assert [s["state"] for s in decided["schedule"]] == ["Done", "Not recorded", "Not recorded"]
    assert listed() == []  # the decision ends the cycle's steps
    _refused(client.post(f"/inseminations/{cycle['cycle_id']}/decision", headers=h,
                         json={"decision": "Protocol stopped"}), 409, "already recorded")


def test_fr4_33_a_cycle_recorded_whole_still_works_as_before(client, auth_headers):
    h = auth_headers
    done = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": _recipient(client, h), "decision": "Inseminated", "insemination_date": _day(-1),
        "treatments": [{"treatment_date": _day(-10), "treatment": "GnRH"}]}), 201)
    assert done["schedule"] == [] and done["treatments"][0]["protocol_step_id"] is None
