"""Phase 4c to 4e: orders, laboratory and veterinary work, rates, quality control and AI records (migration 047,
DEC-132).

Before: a farm's client could not be set through the API, nor an insemination's farm; semen had no sorted sex on an
order line, an IVF batch or an insemination; a client-owned embryo was stored 2 years whatever its order said; an
embryo could be recorded with no IVF batch and no word of where it came from; a Transferred or Discarded embryo's
status could be changed by hand; an embryo still in culture could be transferred, and a transfer dated before its
embryo's OPU or IVF; a transfer had no side, location, difficulty or notes; a pregnancy lost between checks was not
shown; an insemination's calving could not be recorded, so a cow pregnant from one was never freed.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from tests.et_numbers import next_et_number

TODAY = date.today()


def _day(n):
    return (TODAY - timedelta(days=n)).isoformat()


def _ok(response, code=201):
    assert response.status_code == code, response.text
    return response.json()


# ══ Orders (4c) ══════════════════════════════════════════════════════════════════════════════════════════════

def _client(client, h, name=None):
    made = client.post("/clients/", headers=h, json={"name": name or f"Client {next_et_number()}"})
    assert made.status_code == 201, made.text
    return made.json()


# ── FR2.51 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_51_a_client_is_added_and_edited_and_its_farms_belong_to_it(client, auth_headers):
    h = auth_headers
    c = client.post("/clients/", headers=h, json={"name": f"New Dairy {next_et_number()}",
                                                  "contact_name": "Ali", "contact_phone": "0300 0000000"})
    assert c.status_code == 201, c.text
    c = c.json()
    changed = client.put(f"/clients/{c['client_id']}", headers=h, params={"version": c["version"]},
                         json={"contact_email": "farm@example.org", "notes": "met at the show"})
    assert changed.status_code == 200 and changed.json()["contact_email"] == "farm@example.org"
    assert c["client_id"] in {x["client_id"] for x in client.get("/clients/", headers=h,
                                                                 params={"page_size": 100}).json()["items"]
                              } or client.get(f"/clients/{c['client_id']}", headers=h).status_code == 200
    farm = client.post("/laboratories/", headers=h, json={"name": f"Owned Farm {next_et_number()}", "site_type": "Farm",
                                                          "client_id": c["client_id"]})
    assert farm.status_code == 201 and farm.json()["client_id"] == c["client_id"], farm.text
    other = _client(client, h)
    moved = client.put(f"/laboratories/{farm.json()['laboratory_id']}", headers=h,
                       params={"version": farm.json().get("version")}, json={"client_id": other["client_id"]})
    assert moved.status_code == 200 and moved.json()["client_id"] == other["client_id"]
    assert client.put(f"/laboratories/{farm.json()['laboratory_id']}", headers=h,
                      params={"version": moved.json().get("version")}, json={"client_id": 999999}).status_code == 422


# ── FR2.52 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_52_an_insemination_is_linked_to_its_client_and_farm_when_known(client, auth_headers):
    h = auth_headers
    c = _client(client, h)
    farm = client.post("/laboratories/", headers=h, json={"name": f"AI Farm {next_et_number()}", "site_type": "Farm"}).json()
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"AI-{next_et_number()}"}).json()
    cycle = client.post("/inseminations/", headers=h, json={"recipient_id": cow["recipient_id"],
                                                            "decision": "Not inseminated", "decision_reason": "small follicle"})
    assert cycle.status_code == 201, cycle.text
    cycle = cycle.json()
    assert cycle["client_id"] is None and cycle["client"] is None  # shown as "client not recorded"
    linked = client.patch(f"/inseminations/{cycle['cycle_id']}", headers=h,
                          json={"client_id": c["client_id"], "farm_id": farm["laboratory_id"]})
    assert linked.status_code == 200, linked.text
    assert (linked.json()["client_id"], linked.json()["client"]) == (c["client_id"], c["name"])
    assert (linked.json()["farm_id"], linked.json()["farm"]) == (farm["laboratory_id"], farm["name"])
    listed = {x["cycle_id"]: x for x in client.get("/inseminations/", headers=h).json()["items"]}
    assert listed[cycle["cycle_id"]]["client"] == c["name"]
    assert client.patch(f"/inseminations/{cycle['cycle_id']}", headers=h, json={"client_id": None}).json()["client_id"] is None
    assert client.patch(f"/inseminations/{cycle['cycle_id']}", headers=h, json={"decision": "Inseminated"}).status_code == 422
    lab = client.post("/laboratories/", headers=h, json={"name": f"Lab {next_et_number()}", "site_type": "Laboratory"}).json()
    assert client.patch(f"/inseminations/{cycle['cycle_id']}", headers=h, json={"farm_id": lab["laboratory_id"]}).status_code == 422


def test_fr2_52_a_new_cycle_records_its_farm_or_takes_its_cows(client, auth_headers):
    h = auth_headers
    farm = client.post("/laboratories/", headers=h, json={"name": f"Cow Farm {next_et_number()}", "site_type": "Farm"}).json()
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"AI2-{next_et_number()}", "farm_id": farm["laboratory_id"]}).json()
    cycle = client.post("/inseminations/", headers=h, json={"recipient_id": cow["recipient_id"],
                                                            "decision": "Not inseminated", "decision_reason": "no heat"})
    assert cycle.status_code == 201 and cycle.json()["farm_id"] == farm["laboratory_id"]


# ── FR2.54 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _order(client, h, **fields):
    c = _client(client, h)
    made = client.post("/orders/", headers=h, json={"client_id": c["client_id"], "pregnancies_ordered": 1, **fields})
    assert made.status_code == 201, made.text
    return made.json()


def test_fr2_54_an_order_line_names_the_sex_its_semen_was_sorted_to(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    order = _order(client, h)
    path = f"/orders/{order['order_id']}/lines"
    made = client.post(path, headers=h, json={"purpose": "Embryo transfer", "semen_type": "Sexed", "sorted_sex": "Female",
                                              "quantity": 3})
    assert made.status_code == 201, made.text
    assert made.json()["lines"][-1]["sorted_sex"] == "Female"
    for semen, sex in (("Conventional", "Female"), ("Sexed", "Not sorted"), (None, "Male")):
        refused = client.post(path, headers=h, json={"semen_type": semen, "sorted_sex": sex})
        assert refused.status_code == 422, (semen, sex)
    assert client.post(path, headers=h, json={"semen_type": "Conventional", "sorted_sex": "Not sorted"}).status_code == 201
    assert client.post(path, headers=h, json={"sorted_sex": "Unisex"}).status_code == 422
    from app.models.client_order import ClientOrderLine
    db_session.add(ClientOrderLine(organization_id=admin_org_id, order_id=order["order_id"], semen_type="Conventional",
                                   sorted_sex="Male"))
    with pytest.raises(IntegrityError):  # the database holds it too
        db_session.flush()
    db_session.rollback()


# ── FR3.18 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr3_18_a_client_embryo_is_stored_as_long_as_its_order_says(client, auth_headers):
    """Storage is in months since migration 061 (owner, 10 December): 0 (not frozen) or 6 to 36, 6 by default."""
    h = auth_headers
    order = _order(client, h, storage_months=30)
    assert order["storage_months"] == 30
    line = client.post(f"/orders/{order['order_id']}/lines", headers=h, json={"purpose": "Embryo transfer"}).json()["lines"][-1]
    frozen = date(2026, 1, 31)

    def embryo(expected=201, **owner):
        made = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Frozen",
                                                         "fresh_or_frozen": "Frozen", "freezing_date": frozen.isoformat(),
                                                         **owner})
        assert made.status_code == expected, made.text
        return made.json()

    by_order = embryo(owner_client_id=order["client_id"], order_line_id=line["line_id"])
    assert by_order["storage_end_date"] == "2028-07-31"  # thirty months, from the order
    six = _order(client, h)  # none given: six months
    assert six["storage_months"] == 6
    six_line = six["lines"][0]
    assert embryo(owner_client_id=six["client_id"], order_line_id=six_line["line_id"])["storage_end_date"] == "2026-07-31"
    unfrozen = _order(client, h, storage_months=0)
    refused = embryo(422, owner_client_id=unfrozen["client_id"], order_line_id=unfrozen["lines"][0]["line_id"])
    assert "not frozen" in refused["detail"]
    for months in (3, 37, -1):
        assert client.put(f"/orders/{order['order_id']}", headers=h, json={"storage_months": months}).status_code == 422
    stored = client.put(f"/orders/{order['order_id']}", headers=h, json={"storage_months": 0},
                        params={"version": client.get(f"/orders/{order['order_id']}", headers=h).json()["version"]})
    assert stored.status_code == 409 and "frozen in the bank" in stored.text


# ══ Laboratory and veterinary work (4d) ═════════════════════════════════════════════════════════════════════

def _chain(client, h, opu_days=60, ivf_days=59):
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"D4D-{next_et_number()}"}))
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(opu_days),
                                                             "oocytes_recovered": 20}))
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h,
                          json={"ivm_date": _day(opu_days), "oocytes_in": 20, "mature_oocytes_out": 18}))
    return opu, ivm


def _ivf(client, h, opu, ivm, **fields):
    return client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                         "ivf_date": _day(59), "oocytes_used": 18, **fields})


def _recipient(client, h):
    return _ok(client.post("/recipients/", headers=h, json={"tag_id": f"R4D-{next_et_number()}"}))["recipient_id"]


def _transfer(client, h, **fields):
    return client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(30),
                                                       "recipient_id": _recipient(client, h), **fields})


# ── FR3.3 and FR4.31: sorted sex ───────────────────────────────────────────────────────────────────────────────────

def test_fr3_3_an_ivf_batch_names_the_sex_its_semen_was_sorted_to(client, auth_headers):
    h = auth_headers
    opu, ivm = _chain(client, h)
    made = _ok(_ivf(client, h, opu, ivm, semen_type="Sexed", sorted_sex="Female"))
    assert made["sorted_sex"] == "Female"
    for semen, sex in (("Conventional", "Male"), ("Sexed", "Not sorted"), (None, "Female")):
        assert _ivf(client, h, opu, ivm, semen_type=semen, sorted_sex=sex).status_code == 422, (semen, sex)
    changed = client.put(f"/ivf-batches/{made['ivf_batch_id']}", headers=h, params={"version": made["version"]},
                         json={"semen_type": "Conventional"})
    assert changed.status_code == 422  # it would leave Female on conventional semen


def test_fr4_31_an_insemination_names_the_sex_its_semen_was_sorted_to(client, auth_headers):
    h = auth_headers
    body = {"recipient_id": _recipient(client, h), "decision": "Inseminated", "insemination_date": _day(40),
            "semen_type": "Sexed", "sorted_sex": "Male"}
    cycle = _ok(client.post("/inseminations/", headers=h, json=body))
    assert (cycle["semen_type"], cycle["sorted_sex"]) == ("Sexed", "Male")
    wrong = {**body, "recipient_id": _recipient(client, h), "semen_type": "Conventional", "sorted_sex": "Male"}
    assert client.post("/inseminations/", headers=h, json=wrong).status_code == 422


# ── FR3.5: stages are not skipped ──────────────────────────────────────────────────────────────────────────────────

def test_fr3_5_an_embryo_made_here_comes_from_its_ivf_batch(client, auth_headers):
    h = auth_headers
    opu, ivm = _chain(client, h)
    batch = _ok(_ivf(client, h, opu, ivm, cleaved_embryos=10, blastocysts=6))
    plain = {"stage": 7, "grade": 1, "status": "Transferable", "fresh_or_frozen": "Fresh"}
    refused = client.post("/embryos/", headers=h, json=plain)
    assert refused.status_code == 422 and "stages are not skipped" in refused.json()["detail"]
    made = _ok(client.post("/embryos/", headers=h, json={**plain, "ivf_batch_id": batch["ivf_batch_id"]}))
    assert made["origin"] == "IVF"
    assert client.post("/embryos/", headers=h, json={**plain, "ivf_batch_id": batch["ivf_batch_id"],
                                                     "origin": "Brought in"}).status_code == 422
    bought = _ok(client.post("/embryos/", headers=h, json={**plain, "origin": "Brought in",
                                                           "origin_note": "frozen embryo from another laboratory"}))
    assert (bought["origin"], bought["ivf_batch_id"]) == ("Brought in", None)
    assert _ok(client.post("/embryos/", headers=h, json={**plain, "origin": "MOET"}))["origin"] == "MOET"
    unlinked = client.put(f"/embryos/{made['embryo_id']}", headers=h, params={"version": made["version"], "reason": "test"},
                          json={"ivf_batch_id": None})
    assert unlinked.status_code == 422  # taking the batch away needs where it came from instead
    fresh = _ok(client.post(f"/lab/ivf-batches/{batch['ivf_batch_id']}/embryos", headers=h,
                            json={"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}]}))
    assert fresh  # recorded from the batch's own page: IVF


# ── FR3.7: final statuses ──────────────────────────────────────────────────────────────────────────────────────────

def test_fr3_7_transferred_and_discarded_are_final(client, auth_headers):
    h = auth_headers
    embryo = _ok(client.post("/embryos/", headers=h, json={"stage": 7, "grade": 1, "status": "Transferable",
                                                           "origin": "Brought in"}))
    _ok(_transfer(client, h, embryo_id=embryo["embryo_id"]))
    now = _ok(client.get(f"/embryos/{embryo['embryo_id']}", headers=h), 200)
    assert now["status"] == "Transferred"
    back = client.put(f"/embryos/{embryo['embryo_id']}", headers=h, params={"version": now["version"]},
                      json={"status": "Transferable"})
    assert back.status_code == 409 and "final" in back.json()["detail"]
    discarded = _ok(client.post("/embryos/", headers=h, json={"stage": 7, "grade": 1, "status": "Discarded",
                                                              "discarded_reason": "degenerated", "origin": "Brought in"}))
    again = client.put(f"/embryos/{discarded['embryo_id']}", headers=h, params={"version": discarded["version"]},
                       json={"status": "Transferable"})
    assert again.status_code == 409


# ── FR4.2: an eligible embryo ──────────────────────────────────────────────────────────────────────────────────────

def test_fr4_2_only_an_available_embryo_or_a_thawed_one_is_transferred(client, auth_headers):
    h = auth_headers
    plain = {"stage": 7, "grade": 1, "origin": "Brought in"}
    in_culture = _ok(client.post("/embryos/", headers=h, json={**plain, "status": "In Culture"}))
    refused = _transfer(client, h, embryo_id=in_culture["embryo_id"])
    assert refused.status_code == 409 and "still in culture" in refused.json()["detail"]
    discarded = _ok(client.post("/embryos/", headers=h, json={**plain, "status": "Discarded", "discarded_reason": "x"}))
    assert _transfer(client, h, embryo_id=discarded["embryo_id"]).status_code == 409
    frozen = _ok(client.post("/embryos/", headers=h, json={**plain, "status": "Frozen", "fresh_or_frozen": "Frozen",
                                                           "freezing_date": _day(200)}))
    assert _transfer(client, h, embryo_id=frozen["embryo_id"]).status_code == 409  # no thaw recorded
    _ok(client.post(f"/embryos/{frozen['embryo_id']}/thaw", headers=h,
                    json={"thawed_at": datetime.now(timezone.utc).isoformat(), "survived": True}))
    assert _transfer(client, h, embryo_id=frozen["embryo_id"], et_date=_day(0)).status_code == 201
    available = _ok(client.post("/embryos/", headers=h, json={**plain, "status": "Transferable"}))
    first = _ok(_transfer(client, h, embryo_id=available["embryo_id"]))
    assert _transfer(client, h, embryo_id=available["embryo_id"]).status_code == 409  # Transferred: never again
    assert first["embryo_id"] == available["embryo_id"]


# ── FR4.3: what a transfer records ─────────────────────────────────────────────────────────────────────────────────

def test_fr4_3_a_transfer_records_its_side_location_difficulty_and_notes(client, auth_headers):
    h = auth_headers
    t = _ok(_transfer(client, h, transfer_side="Left", transfer_location="Uterine horn, tip",
                      transfer_difficulty="Easy", notes="Calm cow", assistant_name="Bilal"))
    assert (t["transfer_side"], t["transfer_location"], t["transfer_difficulty"], t["notes"]) == (
        "Left", "Uterine horn, tip", "Easy", "Calm cow")
    assert _transfer(client, h, transfer_side="Middle").status_code == 422
    assert client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(30)}).status_code == 422
    edited = client.put(f"/transfers/{t['transfer_id']}", headers=h, params={"version": t["version"]},
                        json={"transfer_difficulty": "Difficult: cervix", "notes": None})
    assert edited.status_code == 200 and edited.json()["transfer_difficulty"] == "Difficult: cervix"


# ── FR4.13: dates in order across a case ───────────────────────────────────────────────────────────────────────────

def test_fr4_13_a_case_keeps_its_dates_in_order_and_names_them(client, auth_headers):
    h = auth_headers
    opu, ivm = _chain(client, h, opu_days=60)
    early = client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                          "ivf_date": _day(70), "oocytes_used": 5})
    assert early.status_code == 422 and _day(70) in early.text  # IVF before its OPU, the date named
    batch = _ok(_ivf(client, h, opu, ivm, cleaved_embryos=8, blastocysts=5))
    frozen_before = client.post("/embryos/", headers=h, json={"stage": 7, "grade": 1, "status": "Frozen",
                                                              "fresh_or_frozen": "Frozen", "freezing_date": _day(65),
                                                              "ivf_batch_id": batch["ivf_batch_id"]})
    assert frozen_before.status_code == 422  # frozen before its IVF
    embryo = _ok(client.post("/embryos/", headers=h, json={"stage": 7, "grade": 1, "status": "Transferable",
                                                           "ivf_batch_id": batch["ivf_batch_id"]}))
    before_opu = _transfer(client, h, embryo_id=embryo["embryo_id"], et_date=_day(61))
    assert before_opu.status_code == 422 and _day(61) in before_opu.text  # a transfer before the OPU, named
    late_estrus = _transfer(client, h, estrus_date=_day(10), et_date=_day(20))
    assert late_estrus.status_code == 422 and _day(10) in late_estrus.text and _day(20) in late_estrus.text
    early_check = _transfer(client, h, et_date=_day(20), pc1_date=_day(25), pc1_result="Open")
    assert early_check.status_code == 422 and _day(25) in early_check.text
    frozen = _ok(client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Frozen",
                                                           "fresh_or_frozen": "Frozen", "freezing_date": _day(5)}))
    early_thaw = client.post(f"/embryos/{frozen['embryo_id']}/thaw", headers=h, json={
        "thawed_at": datetime.combine(TODAY - timedelta(days=8), datetime.min.time(), timezone.utc).isoformat(),
        "survived": True})
    assert early_thaw.status_code == 422 and _day(8) in early_thaw.text and _day(5) in early_thaw.text


# ── FR4.24: a pregnancy lost between checks ────────────────────────────────────────────────────────────────────────

def test_fr4_24_pregnant_then_open_is_a_loss_and_the_first_result_stays(client, auth_headers):
    h = auth_headers
    t = _ok(_transfer(client, h, et_date=_day(90)))
    path = f"/vet/transfers/{t['transfer_id']}/pregnancy-checks"
    _ok(client.post(path, headers=h, json={"check_date": _day(60), "result": "Pregnant"}))
    _ok(client.post(path, headers=h, json={"check_date": _day(20), "result": "Open"}))
    now = _ok(client.get(f"/transfers/{t['transfer_id']}", headers=h), 200)
    assert now["pc1_result"] == "Pregnant"  # the earlier result is never overwritten
    events = _ok(client.get(f"/case-timeline/{t['transfer_id']}/timeline", headers=h), 200)["events"]
    loss = [e for e in events if e["kind"] == "loss_between_checks"]
    assert len(loss) == 1 and loss[0]["date"] == _day(20) and _day(60) in loss[0]["detail"]
    steady = _ok(_transfer(client, h, et_date=_day(90)))
    _ok(client.post(f"/vet/transfers/{steady['transfer_id']}/pregnancy-checks", headers=h,
                    json={"check_date": _day(60), "result": "Pregnant"}))
    steady_events = _ok(client.get(f"/case-timeline/{steady['transfer_id']}/timeline", headers=h), 200)["events"]
    assert not [e for e in steady_events if e["kind"] == "loss_between_checks"]


# ── FR4.32: an insemination's calving ──────────────────────────────────────────────────────────────────────────────

def test_fr4_32_an_insemination_calves_once_by_a_transfers_rules(client, auth_headers):
    h = auth_headers
    cycle = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": _recipient(client, h), "decision": "Inseminated", "insemination_date": _day(280),
        "semen_type": "Conventional"}))
    path = f"/inseminations/{cycle['cycle_id']}/calving"
    assert client.post(path, headers=h, json={"outcome": "Live Birth", "calving_date": _day(290)}).status_code == 422
    assert client.post(path, headers=h, json={"outcome": "Live Birth"}).status_code == 422  # no date, nothing written
    assert client.post(path, headers=h, json={"outcome": "Live Birth", "calving_date": _day(-1)}).status_code == 422
    calved = _ok(client.post(path, headers=h, json={"outcome": "Live Birth", "calving_date": _day(3), "calf_sex": "Female"}))
    assert calved["calving"]["gestation_days"] == 277 and calved["calving"]["date_basis"] == "recorded"
    assert client.post(path, headers=h, json={"outcome": "Abortion", "recorded_as": "aborted"}).status_code == 409
    other = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": _recipient(client, h), "decision": "Inseminated", "insemination_date": _day(200)}))
    undated = _ok(client.post(f"/inseminations/{other['cycle_id']}/calving", headers=h,
                              json={"outcome": "Abortion", "recorded_as": "Abort 150 days"}))
    assert (undated["calving"]["calving_date"], undated["calving"]["date_basis"]) == (None, "not_recorded")
    assert undated["calving"]["gestation_days"] is None  # never estimated
    # A cow pregnant from an insemination is held until its calving or loss is recorded (FR4.35), which now can be.
    cow = _recipient(client, h)
    held = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": cow, "decision": "Inseminated", "insemination_date": _day(100)}))
    _ok(client.post(f"/inseminations/{held['cycle_id']}/checks", headers=h, json={"check_date": _day(60), "result": "Pregnant"}))
    refused = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(1), "recipient_id": cow})
    assert refused.status_code == 409 and "calving or a loss" in refused.json()["detail"]
    _ok(client.post(f"/inseminations/{held['cycle_id']}/calving", headers=h, json={"outcome": "Abortion", "calving_date": _day(5)}))
    freed = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(1), "recipient_id": cow})
    assert freed.status_code == 201, freed.text
    not_done = _ok(client.post("/inseminations/", headers=h, json={
        "recipient_id": _recipient(client, h), "decision": "Not inseminated", "decision_reason": "small follicle"}))
    assert client.post(f"/inseminations/{not_done['cycle_id']}/calving", headers=h,
                       json={"outcome": "Live Birth", "calving_date": _day(1)}).status_code == 409


# ══ Rates, quality control and AI records (4e) ══════════════════════════════════════════════════════════════════════

def _transfers_with_every_outcome(db_session, org, month_ago=40):
    """Two pregnant, one open, one recheck, one awaiting, one lost to follow-up."""
    from app.models.et_transfer import ETTransfer
    when = TODAY - timedelta(days=month_ago)
    rows = [ETTransfer(organization_id=org, et_number=next_et_number(), et_date=when, pc1_result=result)
            for result in ("Pregnant", "Pregnant", "Open", "Recheck", None)]
    rows.append(ETTransfer(organization_id=org, et_number=next_et_number(), et_date=when,
                           follow_up_lost_on=when + timedelta(days=10), follow_up_lost_reason="Sold"))
    db_session.add_all(rows)
    db_session.commit()
    return rows, when


def test_fr7_23_fr4_20_the_rate_is_named_and_what_it_leaves_out_is_counted_apart(client, auth_headers, db_session,
                                                                                 admin_org_id):
    from app.services import outcome_counts
    rows, when = _transfers_with_every_outcome(db_session, admin_org_id)
    counts = outcome_counts.first_check(rows)
    assert {k: counts[k] for k in ("pregnant", "open", "with_result", "recheck", "awaiting", "lost_to_follow_up")} == {
        "pregnant": 2, "open": 1, "with_result": 3, "recheck": 1, "awaiting": 1, "lost_to_follow_up": 1}
    assert (counts["rate"], counts["rate_name"]) == (round(2 / 3, 4), "PC1 pregnancy rate")
    assert outcome_counts.first_check([])["rate"] is None  # nothing to count: no rate, never 0 (FR7.21)
    kpis = _ok(client.get("/analytics/kpis", headers=auth_headers), 200)
    assert kpis["rate_name"] == "PC1 pregnancy rate"
    assert kpis["recheck"] >= 1 and kpis["awaiting"] >= 1 and kpis["lost_to_follow_up"] >= 1
    assert kpis["with_outcome"] == kpis["pregnant"] + kpis["open"]  # none of the three is in the denominator
    dash = _ok(client.get("/dashboard/kpis", headers=auth_headers,
                          params={"date_from": when.isoformat(), "date_to": when.isoformat()}), 200)
    cards = dash["kpis"] if isinstance(dash, dict) else dash
    card = next(k for k in cards if "pregnancy_rate" in (k.get("key"), k.get("id"), k.get("metric")))
    assert card["label"] == "PC1 pregnancy rate", card
    for part in ("1 recheck", "1 awaiting a result", "1 lost to follow-up"):
        assert part in card["detail"], card["detail"]


def test_fr8_13_a_group_with_too_few_cases_is_listed_never_flagged(client, auth_headers, db_session, admin_org_id):
    from app.models.et_transfer import ETTransfer
    from app.models.technician import Technician
    from ml.qc.config import MIN_GROUP_CASES
    assert MIN_GROUP_CASES == 10  # SRS Appendix F
    few = Technician(organization_id=admin_org_id, name=f"Few cases {next_et_number()}")
    many = Technician(organization_id=admin_org_id, name=f"Many cases {next_et_number()}")
    db_session.add_all([few, many])
    db_session.flush()
    when = TODAY - timedelta(days=70)
    db_session.add_all([ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=when,
                                   technician_id=tech.technician_id, pc1_result=("Pregnant", "Open")[i % 2])
                        for tech, n in ((few, 3), (many, 12)) for i in range(n)])
    db_session.commit()
    summary = _ok(client.get("/qc/summary", headers=auth_headers), 200)
    listed = {g["name"]: g["cases"] for g in summary["too_few_cases"]["technicians"]}
    assert summary["too_few_cases"]["minimum"] == 10
    assert listed.get(few.name) == 3 and many.name not in listed  # SRS AT-50
    assert summary["technicians_analyzed"] == 1  # the many, assessed; the few are not (Phase 7f: no unadjusted list)
    alerts = _ok(client.get("/qc/anomalies", headers=auth_headers), 200)["alerts"]
    assert not [a for a in alerts if few.name in str(a)]  # never flagged


STUB = {"model_name": "stub", "model_version": "v-test", "probability": 0.42, "probability_percent": 42.0,
        "confidence_lower": None, "confidence_upper": None, "risk_band": "Moderate", "feature_schema_version": "v1",
        "uncertainty_level": "high", "is_ood": False, "ood_reasons": [], "similar_cases": [],
        "shap_values": {"contributions": [], "base_value": 0}}
INPUTS = {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "protocol_name": "CIDR"}
SHA = "ab" * 32


def _stub_model(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr("ml.predict.get_predictor",
                        lambda: SimpleNamespace(predict=lambda features: dict(STUB), model_sha256=SHA))


def test_aig_5_each_estimate_keeps_the_model_file_hash_and_its_inputs(client, auth_headers, db_session, monkeypatch):
    from app.models.prediction import Prediction
    _stub_model(monkeypatch)
    made = _ok(client.post("/predict/pregnancy", headers=auth_headers, json=INPUTS), 200)
    assert (made["model_version"], made["model_sha256"]) == ("v-test", SHA)
    db_session.expire_all()
    stored = db_session.get(Prediction, made["prediction_id"])
    assert (stored.model_sha256, stored.model_version) == (SHA, "v-test")
    assert {k: stored.feature_snapshot[k] for k in INPUTS} == INPUTS  # the inputs that produced it
    listed = _ok(client.get("/predict/history", headers=auth_headers), 200)
    assert any(p["prediction_id"] == made["prediction_id"] and p["model_sha256"] == SHA for p in listed["predictions"])


def test_aig_5_the_predictor_hashes_the_model_file_it_loaded(tmp_path):
    import hashlib

    import ml.predict
    model = tmp_path / "logistic_model.joblib"
    model.write_bytes(b"model bytes")
    path, digest = ml.predict.model_file_of(tmp_path, {"best_model": "logistic"})
    assert path == model and digest == hashlib.sha256(b"model bytes").hexdigest()  # what the predictor loads and records


def test_fr5_20_fr5_21_monitoring_counts_only_the_estimate_used_before_the_transfer(client, auth_headers, monkeypatch):
    _stub_model(monkeypatch)
    h = auth_headers
    before = _ok(client.get("/predict/monitoring", headers=h), 200)
    today = _ok(_transfer(client, h, et_date=_day(0)))
    ask = {**INPUTS, "transfer_id": today["transfer_id"]}
    used = _ok(client.post("/predict/pregnancy", headers=h, json=ask), 200)
    exploratory = _ok(client.post("/predict/pregnancy", headers=h, json=ask), 200)
    marked = _ok(client.patch(f"/predict/{used['prediction_id']}/selection", headers=h, json={"selected": True}), 200)
    assert marked["state"] == "Used" and exploratory["prediction_id"] != used["prediction_id"]
    _ok(client.post(f"/vet/transfers/{today['transfer_id']}/pregnancy-checks", headers=h,
                    params={"confirm_early_check": True},  # a check on the transfer's day, confirmed (DEC-206)
                    json={"check_date": _day(0), "result": "Pregnant"}))
    late = _ok(client.post("/predict/pregnancy", headers=h, json=ask), 200)
    assert late["is_retrospective"] is True  # made after the outcome was recorded (FR5.20)
    assert client.patch(f"/predict/{late['prediction_id']}/selection", headers=h,
                        json={"selected": True}).status_code in (409, 422)
    now = _ok(client.get("/predict/monitoring", headers=h), 200)
    assert now["predictions_used"] == before["predictions_used"] + 1  # not the exploratory one, not the late one


def test_fr5_6_the_new_transfer_form_fills_the_estimate_before_it_is_saved(client, auth_headers, db_session, admin_org_id):
    from app.models.protocol import Protocol
    from app.models.technician import Technician
    h = auth_headers
    embryo = _ok(client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 2,
                                                           "status": "Transferable", "fresh_or_frozen": "Fresh"}))
    protocol = Protocol(organization_id=admin_org_id, name=f"CIDR {next_et_number()}")
    tech = Technician(organization_id=admin_org_id, name=f"ET tech {next_et_number()}")
    db_session.add_all([protocol, tech])
    db_session.commit()
    before = client.get("/predict/history", headers=h).json()["total"]
    filled = _ok(client.post("/predict/form-inputs", headers=h, json={
        "embryo_id": embryo["embryo_id"], "protocol_id": protocol.protocol_id, "technician_id": tech.technician_id,
        "cl_measure_mm": 18.5, "bc_score": 3.25, "heat_day": 7, "et_date": _day(0)}), 200)
    i = filled["inputs"]
    assert (i["embryo_stage"], i["embryo_grade"], i["fresh_or_frozen"]) == (7, 2, "Fresh")  # from the embryo chosen
    assert (i["protocol_name"], i["technician_name"]) == (protocol.name, tech.name)
    assert (i["cl_measure_mm"], i["bc_score"], i["heat_day"]) == (18.5, 3.25, 7)  # as typed, BCS in quarter points
    assert filled["transfer_id"] is None and filled["refusal"] is None
    assert client.get("/predict/history", headers=h).json()["total"] == before  # nothing stored
    sparse = _ok(client.post("/predict/form-inputs", headers=h, json={"cl_measure_mm": 18}), 200)
    assert sparse["refusal"] and len(sparse["missing_key_inputs"]) > 2  # the same rule as a saved transfer (FR5.22)
    assert client.post("/predict/form-inputs", headers=h, json={"embryo_id": 999999}).status_code == 422
    assert client.post("/predict/form-inputs", headers=h, json={"recipient_tag": "x"}).status_code == 422  # SEC-14


def test_fr5_3_the_configured_model_is_served_and_a_missing_one_is_said_plainly(client, auth_headers, monkeypatch):
    import ml.predict
    monkeypatch.delenv(ml.predict.MODEL_SETTING, raising=False)
    monkeypatch.setattr(ml.predict, "_registry_says", None)  # no registry here (FR5.23 is tested in Phase 7g)
    assert ml.predict.configured_version() is None  # unset: the latest complete artifact
    monkeypatch.setenv(ml.predict.MODEL_SETTING, "v20261018_023917")
    assert ml.predict.configured_version() == "v20261018_023917"
    asked = []

    class Fake:
        def __init__(self, version=None):
            asked.append(version)
            self.version = version
    monkeypatch.setattr(ml.predict, "PregnancyPredictor", Fake)
    monkeypatch.setattr(ml.predict, "_predictor", None)
    assert ml.predict.get_predictor().version == "v20261018_023917" and asked == ["v20261018_023917"]
    for bad in ("../secrets", "v1/../../x", "model"):
        monkeypatch.setenv(ml.predict.MODEL_SETTING, bad)
        with pytest.raises(FileNotFoundError):
            ml.predict.configured_version()
    monkeypatch.undo()
    monkeypatch.setenv(ml.predict.MODEL_SETTING, "v19990101_000000")  # named, not installed
    monkeypatch.setattr(ml.predict, "_predictor", None)
    refused = client.post("/predict/pregnancy", headers=auth_headers, json=INPUTS)
    assert refused.status_code == 503 and refused.json()["detail"] == "Prediction is not available: no trained model is installed"
    assert "artifacts" not in refused.text and "\\" not in refused.text  # no server path (SEC-18)


def test_rel_3_a_service_that_is_down_answers_plainly_and_the_rest_keeps_working(client, auth_headers, monkeypatch):
    import requests

    import ml.predict
    from app.services import literature_rag, qc_data
    h = auth_headers
    monkeypatch.setenv(ml.predict.MODEL_SETTING, "v19990101_000000")
    monkeypatch.setattr(ml.predict, "_predictor", None)
    assert client.post("/predict/pregnancy", headers=h, json=INPUTS).status_code == 503

    def broken(*args, **kwargs):
        raise RuntimeError(r"could not open C:\server\private\qc.db")
    monkeypatch.setattr(qc_data, "run_organization_qc", broken)
    qc = client.get("/qc/summary", headers=h)
    assert qc.status_code == 503 and "private" not in qc.text and qc.json()["detail"].startswith("Quality control could not")
    monkeypatch.setenv("LITERATURE_RAG_ENABLED", "true")

    def offline(*args, **kwargs):
        raise requests.ConnectionError("connection refused by 127.0.0.1:11434")
    monkeypatch.setattr(literature_rag, "generate", offline)
    paper = {"title": "Corpus luteum size and pregnancy after embryo transfer", "authors": "A. Author", "year": 2020,
             "source_url": "https://example.org/paper", "source_kind": "peer_reviewed", "rights": "Licensed for testing",
             "content": "Pregnancy rates after embryo transfer were higher in recipients with a corpus luteum of at "
                        "least 18 mm than in recipients with a smaller corpus luteum, in a study of 400 transfers."}
    assert client.post("/literature/documents", headers=h, json=paper).status_code == 201
    asked = _ok(client.post("/literature/query", headers=h,
                            json={"question": "Does corpus luteum size relate to pregnancy rates after embryo transfer?"}), 200)
    assert "Generation unavailable" in (asked.get("fallback_reason") or "") and asked["citations"]  # the passages instead
    assert "11434" not in str(asked)
    # Everything else keeps working while the three are down.
    for path in ("/transfers/", "/dashboard/kpis", "/embryos/", "/inseminations/"):
        assert client.get(path, headers=h).status_code == 200, path


def test_fr5_16_only_resolved_outcomes_are_trained_on(tmp_path):
    import pandas as pd

    from ml.config import TARGET_COL
    from ml.features import build_feature_matrix, training_labels
    rows = pd.DataFrame({
        "pc1_result": ["Pregnant", "Open", "Non Pregnant", "Recheck", "Recheck", None, "Open", "Pregnant", "Open"],
        "pc2_result": [None, None, None, "Pregnant", None, None, None, None, None],
        "follow_up_lost_on": [None, None, None, None, None, None, "2026-01-02", None, None],
        "provenance": [None, None, None, None, None, None, None, "synthetic_demo", None],
        "record_type": ["transfer"] * 8 + ["insemination"],
    })
    labels = training_labels(rows).tolist()
    assert labels[:4] == [1, 0, 0, 1]  # Non Pregnant is Open; a Recheck confirmed by the second check counts
    assert all(pd.isna(x) for x in labels[4:])  # unconfirmed Recheck, awaiting, lost, synthetic, insemination
    with pytest.raises(ValueError, match="disagrees"):
        training_labels(pd.DataFrame({"pc1_result": ["Open"], "target_pregnant": ["1.0"]}))
    real = build_feature_matrix()  # the dataset the model is trained on
    assert len(real) == 476 and real[TARGET_COL].value_counts().to_dict() == {0: 340, 1: 136}


def test_fr6_4_the_low_confidence_line_is_a_setting_and_an_unmeasured_figure_is_not_shown(tmp_path, monkeypatch):
    import ml.grading.option_a as option_a
    from tests.regression.test_grader_option_a import _bundle, _measured
    assert option_a.low_confidence_line(0.6, "") == 0.6  # not set: the model's own line
    assert option_a.low_confidence_line(0.6, "0.75") == 0.75
    for unusable in ("0.5", "0.3", "1.5", "high"):  # with two answers the own probability is never below 0.5
        assert option_a.low_confidence_line(0.6, unusable) == 0.6, unusable
    monkeypatch.delenv(option_a.LINE_SETTING, raising=False)
    (tmp_path / "own").mkdir()
    own = _bundle(tmp_path / "own")
    assert own.evaluation()["low_confidence_correct"] is not None  # measured at the model's own line
    monkeypatch.setenv(option_a.LINE_SETTING, "0.9")
    (tmp_path / "set").mkdir()
    set_line = _bundle(tmp_path / "set")
    monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(0.4))  # an answer that is not sure
    answer = set_line.predict(b"image")
    assert answer["probability"] < 0.9 and answer["low_confidence"] is True
    shown = set_line.evaluation()
    assert (shown["low_confidence_below"], shown["low_confidence_measured_below"]) == (0.9, 0.6)
    assert shown["low_confidence_correct"] is None and shown["low_confidence_n"] is None  # never carried over


# ══ Reports, audit, security, design and CI (4f) ════════════════════════════════════════════════════════════════════

REPO = Path(__file__).resolve().parents[3]


def _events(db_session, **where):
    from app.models.audit_event import AuditEvent
    db_session.expire_all()
    query = db_session.query(AuditEvent)
    for key, value in where.items():
        query = query.filter(getattr(AuditEvent, key) == value)
    return query.order_by(AuditEvent.audit_id).all()


def _login_body(client, username="admin", password="ovulite2026"):
    response = client.post("/auth/login", data={"username": username, "password": password},
                           headers={"X-Ovulite-Refresh-Token": "body"})
    assert response.status_code == 200, response.text
    return response.json()


def test_sec_15_no_password_or_token_reaches_a_log(client, auth_headers, admin_org_id, caplog):
    import logging

    from app.services.log_safety import loggable_path
    assert loggable_path("/auth/invitations/abc.DEF-123_xyz/accept") == "/auth/invitations/[token]/accept"
    assert loggable_path("/transfers/1209") == "/transfers/1209" and loggable_path("/x/" + "a1" * 16) == "/x/[token]"
    caplog.set_level(logging.DEBUG)
    for name in ("app.main", "app.api.auth", "app.middleware.error_handler"):
        logging.getLogger(name).addHandler(caplog.handler)  # loggers that do not pass records up are read too
    try:
        tokens = _login_body(client)
        refreshed = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert refreshed.status_code == 200, refreshed.text
        invite = client.post(f"/organizations/{admin_org_id}/invitations", headers=auth_headers,
                             json={"email": f"sec15.{next_et_number()}@example.org", "role": "veterinarian"})
        token = invite.json()["invite_token"]
        assert client.get(f"/auth/invitations/{token}").status_code == 200
        joined = client.post(f"/auth/invitations/{token}/accept",
                             json={"username": f"sec15_{next_et_number()}", "password": "Field-Vet-Strong-2026"})
        assert joined.status_code == 201, joined.text
    finally:
        for name in ("app.main", "app.api.auth", "app.middleware.error_handler"):
            logging.getLogger(name).removeHandler(caplog.handler)
    # The test client's own requests are logged by httpx on the test's side; the server never runs that client.
    logged = "\n".join(record.getMessage() for record in caplog.records if not record.name.startswith(("httpx", "httpcore")))
    assert "/auth/invitations/[token]" in logged  # the requests are logged, without the token
    for secret in ("ovulite2026", "Field-Vet-Strong-2026", tokens["access_token"], tokens["refresh_token"],
                   refreshed.json()["access_token"], token):
        assert secret not in logged


def test_sec_15_the_browser_console_logs_nothing_of_a_sign_in():
    import re
    source = REPO / "frontend" / "src"
    chatty = [str(p.relative_to(source)) for p in source.rglob("*.ts*")
              if re.search(r"console\.(log|info|debug)\(", p.read_text(encoding="utf-8"))]
    assert chatty == []
    auth_files = [p for p in source.rglob("*.ts*") if re.search(r"auth|login|sign|session", p.name, re.I)
                  or p.name == "api.ts"]
    assert auth_files and not [p.name for p in auth_files if "console." in p.read_text(encoding="utf-8")]


def test_fr10_3_the_trail_keeps_values_and_each_listed_activity(client, auth_headers, db_session, admin_org_id):
    from app.models.client import Client
    h = auth_headers
    # An update keeps each changed field's value before and after, who, their role and the request.
    t = _ok(_transfer(client, h, et_date=_day(30)))
    _ok(client.put(f"/transfers/{t['transfer_id']}", headers=h, params={"version": t["version"]},
                   json={"transfer_difficulty": "Easy", "notes": "first note"}), 200)
    update = [e for e in _events(db_session, target_type="et_transfer", target_id=str(t["transfer_id"]),
                                 event_type="record.updated") if "notes" in (e.detail or {}).get("changed_fields", [])][-1]
    assert (update.detail["before"]["notes"], update.detail["after"]["notes"]) == (None, "first note")
    assert update.detail["after"]["transfer_difficulty"] == "Easy"
    assert update.actor_label == "admin" and update.actor_role and update.request_id and update.occurred_at
    # A password set by an administrator: its hash is never written, only that it changed.
    staff = _ok(client.post("/admin/users", headers=h, json={"username": f"aud_{next_et_number()}", "role": "embryologist",
                                                             "password": "Lab-Strong-Pass-2026", "email": f"a{next_et_number()}@ex.org"}))
    assert client.post(f"/admin/users/{staff['user_id']}/password", headers=h,
                       json={"new_password": "Lab-Other-Pass-2026"}).status_code == 204
    reset = [e for e in _events(db_session, target_type="user", target_id=str(staff["user_id"]), event_type="record.updated")
             if "password_hash" in (e.detail or {}).get("changed_fields", [])][-1]
    assert reset.detail["before"]["password_hash"] == reset.detail["after"]["password_hash"] == "[redacted]"
    # A token refresh, a sign-up request, an export (by the server and made on a screen) and a quality-control run.
    tokens = _login_body(client)
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 200
    assert _events(db_session, event_type="auth.token.refresh")
    name = f"signup_{next_et_number()}"
    assert client.post("/auth/register", json={"username": name, "password": "Prospect-Pass-2026", "email": f"{name}@ex.org",
                                               "full_name": "A prospect", "signup_reason": "To see the results"}).status_code == 201
    assert [e for e in _events(db_session, event_type="auth.signup.requested") if e.actor_label == name]
    assert client.get("/reports/export/transfers", headers=h).status_code == 200
    assert client.post("/reports/export-note", headers=h, json={"dataset": "transfers-table", "rows": 3,
                                                                "filters": "none"}).status_code == 201
    exports = _events(db_session, event_type="export.produced")
    assert {e.detail.get("made_on", "server") for e in exports} >= {"server", "screen"}
    assert any(e.detail["dataset"] == "transfers" and e.detail["format"] == "csv" for e in exports)
    assert client.post("/qc/run", headers=h).status_code == 200 and _events(db_session, event_type="pipeline.run")
    # Records not audited before: a client report kept, an insemination's calving.
    client_row = Client(organization_id=admin_org_id, name=f"Audit client {next_et_number()}")
    db_session.add(client_row)
    db_session.commit()
    assert client.get(f"/reports/client/{client_row.client_id}", headers=h,
                      params={"format": "csv", "delivery": "json"}).status_code == 200
    assert _events(db_session, target_type="client_report", event_type="record.created")
    cycle = _ok(client.post("/inseminations/", headers=h, json={"recipient_id": _recipient(client, h),
                                                                "decision": "Inseminated", "insemination_date": _day(200)}))
    _ok(client.post(f"/inseminations/{cycle['cycle_id']}/calving", headers=h,
                    json={"outcome": "Abortion", "recorded_as": "aborted"}))
    assert _events(db_session, target_type="insemination_calving", event_type="record.created")


def test_rel_8_an_account_saved_over_a_newer_change_is_refused_and_a_sign_in_changes_nothing(client, auth_headers):
    h = auth_headers
    name = f"rel8_{next_et_number()}"
    made = _ok(client.post("/admin/users", headers=h, json={"username": name, "role": "veterinarian",
                                                            "password": "Vet-Strong-Pass-2026", "email": f"{name}@ex.org"}))
    assert made["version"] == 1
    _login_body(client, name, "Vet-Strong-Pass-2026")  # a sign-in writes last_login: not a change to the account
    read = next(u for u in client.get("/admin/users", headers=h, params={"search": name}).json()["items"]
                if u["username"] == name)
    assert read["version"] == 1
    first = client.put(f"/admin/users/{made['user_id']}", headers=h, params={"version": 1}, json={"full_name": "First"})
    assert first.status_code == 200 and first.json()["version"] == 2
    stale = client.put(f"/admin/users/{made['user_id']}", headers=h, params={"version": 1}, json={"role": "embryologist"})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "changed_since_read"
    assert "Changed by admin" in stale.json()["detail"]["message"]
    assert client.put(f"/admin/users/{made['user_id']}", headers=h, params={"version": 2},
                      json={"role": "embryologist"}).status_code == 200


def test_fr10_2_a_dataset_exports_as_csv_pdf_or_json_and_never_to_a_viewer(client, auth_headers, db_session, admin_org_id):
    import base64
    import json as jsonlib
    h = auth_headers
    _ok(_transfer(client, h, et_date=_day(10)))
    pdf = client.get("/reports/export/transfers", headers=h, params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    as_json = client.get("/reports/export/embryos", headers=h, params={"format": "json"})
    body = jsonlib.loads(as_json.content)
    assert body["dataset"] == "embryos" and any(line.startswith("Rows: ") for line in body["description"])
    assert len(body["rows"]) == int(next(line for line in body["description"] if line.startswith("Rows: "))[6:])
    wrapped = client.get("/reports/export/opu-sessions", headers=h, params={"format": "pdf", "delivery": "json"}).json()
    assert base64.b64decode(wrapped["content_base64"]).startswith(b"%PDF") and wrapped["filename"].endswith(".pdf")
    assert isinstance(wrapped["rows"], int)
    assert client.get("/reports/export/transfers", headers=h, params={"format": "xlsx"}).status_code == 422
    name = f"viewer_{next_et_number()}"
    _ok(client.post("/admin/users", headers=h, json={"username": name, "role": "viewer", "password": "Viewer-Pass-2026",
                                                     "email": f"{name}@ex.org"}))
    viewer = {"Authorization": f"Bearer {_login_body(client, name, 'Viewer-Pass-2026')['access_token']}"}
    refused = client.get("/reports/export/transfers", headers=viewer, params={"format": "pdf"})
    assert refused.status_code == 403  # BR10.2: viewers export nothing


def test_port_1_the_backend_image_migrates_before_it_starts():
    for image in ("Dockerfile", "Dockerfile.demo"):
        text = (REPO / "backend" / image).read_text(encoding="utf-8")
        cmd = [line for line in text.splitlines() if line.startswith("CMD")][-1]
        assert "alembic upgrade head &&" in cmd and "uvicorn app.main:app" in cmd, image


def test_maint_4_the_developer_guide_is_current_and_indexed():
    guide = (REPO / "docs" / "DEVELOPING.md").read_text(encoding="utf-8")
    for part in ("## 2. Adding a feature", "## 3. Fixing a defect", "## 4. Proving it works", "test_role_access.py"):
        assert part in guide
    assert "[DEVELOPING.md](DEVELOPING.md)" in (REPO / "docs" / "README.md").read_text(encoding="utf-8")
