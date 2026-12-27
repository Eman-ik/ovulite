"""Regression: possible reasons for a transfer that did not end in a pregnancy (27 December 2026, DEC-205).

What stands out on such a transfer is a rule it breaks (the transfer's own warnings), a group whose rate is clearly
worse than the programme's (its whole 95% interval on the wrong side, 20 results or more), or, for administrators only,
its technician's group, "worth reviewing". Never a cause; what is not recorded is named.
"""
from datetime import timedelta

from app.models.protocol import Protocol
from app.models.technician import Technician

from .test_order_progress import DAY0, _transfer
from .two_organizations import add_user, headers, login


def _protocol(db_session, org, name):
    p = Protocol(organization_id=org, name=name)
    db_session.add(p)
    db_session.flush()
    return p


def _many(db_session, org, pregnant, open_, **fields):
    """`pregnant` and `open_` transfers at the first check, all with `fields`; the open ones returned."""
    for _ in range(pregnant):
        _transfer(db_session, org, pc1_result="Pregnant", pc1_date=DAY0 + timedelta(days=30), **fields)
    return [_transfer(db_session, org, pc1_result="Open", pc1_date=DAY0 + timedelta(days=30), **fields)
            for _ in range(open_)]


def _vet(client, db_session, org):
    add_user(db_session, org, "dec205_vet", "veterinarian")
    return headers(login(client, "dec205_vet"))


def _reasons(client, h, transfer_id):
    answer = client.get(f"/possible-reasons/{transfer_id}", headers=h)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_group_clearly_lower_stands_out_and_one_like_the_programme_does_not(
        client, auth_headers, db_session, admin_org_id):
    slow = _protocol(db_session, admin_org_id, "Slow protocol")
    usual = _protocol(db_session, admin_org_id, "Usual protocol")
    slow_open = _many(db_session, admin_org_id, 4, 36, protocol_id=slow.protocol_id)
    usual_open = _many(db_session, admin_org_id, 36, 24, protocol_id=usual.protocol_id)

    body = _reasons(client, auth_headers, slow_open[0].transfer_id)
    assert body["kind"] == "open" and body["kind_text"] == "Not pregnant at the first check"
    assert body["base"]["rate"] == 40.0 and (body["base"]["k"], body["base"]["n"]) == (40, 100)
    [item] = body["items"]
    assert (item["type"], item["label"], item["value"]) == ("group", "Protocol", "Slow protocol")
    assert (item["group"]["k"], item["group"]["n"], item["group"]["rate"]) == (4, 40, 10.0)
    assert item["group"]["high"] < 40.0 and item["group"]["verdict"] == "worse"
    month = next(f for f in body["facts"] if f["key"] == "month")
    assert month["group"]["verdict"] == "no_clear_difference"  # every transfer is in it: it is the programme
    assert "body condition" in body["missing"] and "CL size" in body["missing"]

    quiet = _reasons(client, auth_headers, usual_open[0].transfer_id)
    assert quiet["items"] == [] and quiet["quiet"] == {"count": 24, "of": 60}


def test_a_group_under_twenty_results_is_never_compared(client, auth_headers, db_session, admin_org_id):
    rare = _protocol(db_session, admin_org_id, "Rare protocol")
    _many(db_session, admin_org_id, 40, 40)
    [first, *_] = _many(db_session, admin_org_id, 0, 5, protocol_id=rare.protocol_id)
    body = _reasons(client, auth_headers, first.transfer_id)
    assert body["items"] == []
    fact = next(f for f in body["facts"] if f["key"] == "protocol")
    assert (fact["group"]["n"], fact["group"]["verdict"]) == (5, "too_few")


def test_a_broken_rule_stands_out(client, auth_headers, db_session, admin_org_id):
    [t] = _many(db_session, admin_org_id, 0, 1, cl_side="Right", transfer_side="Left")
    [item] = _reasons(client, auth_headers, t.transfer_id)["items"]
    assert item["type"] == "rule" and "CL is on the right side" in item["value"] and "FR4.17" in item["value"]


def test_the_technician_is_worth_reviewing_for_administrators_only(client, auth_headers, db_session, admin_org_id):
    one = Technician(organization_id=admin_org_id, name="Technician One")
    other = Technician(organization_id=admin_org_id, name="Technician Two")
    db_session.add_all([one, other])
    db_session.flush()
    [t, *_] = _many(db_session, admin_org_id, 2, 28, technician_id=one.technician_id)
    _many(db_session, admin_org_id, 40, 30, technician_id=other.technician_id)

    [item] = _reasons(client, auth_headers, t.transfer_id)["items"]
    assert (item["type"], item["label"], item["value"]) == ("review", "ET technician", "Technician One")

    vet = _vet(client, db_session, admin_org_id)
    body = _reasons(client, vet, t.transfer_id)
    assert body["items"] == [] and all(f["key"] != "technician" for f in body["facts"])
    assert body["base"]["groups_compared"] < _reasons(client, auth_headers, t.transfer_id)["base"]["groups_compared"]
    listed = client.get("/possible-reasons/", headers=vet).json()
    assert all(g["key"] != "technician" for g in listed["worse"])
    refused = client.get("/possible-reasons/", params={"stands_out": "technician:Technician One"}, headers=vet)
    assert refused.status_code == 403
    mine = client.get("/possible-reasons/", params={"stands_out": "technician:Technician One"}, headers=auth_headers)
    assert mine.status_code == 200 and len(mine.json()["transfers"]) == 28


def test_a_pregnancy_lost_after_the_first_check(client, auth_headers, db_session, admin_org_id):
    lost = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Open"), pc1_result="Pregnant")
    calved = _transfer(db_session, admin_org_id, (30, "Pregnant"), calving="Live Birth", pc1_result="Pregnant")
    aborted = _transfer(db_session, admin_org_id, (30, "Pregnant"), calving="Abortion", pc1_result="Pregnant")
    # The workbook's PC2 alone is a question for the vet team, not a loss (pregnancy_course).
    imported = _transfer(db_session, admin_org_id, pc1_result="Pregnant", pc2_result="Open")

    body = _reasons(client, auth_headers, lost.transfer_id)
    assert (body["kind"], body["lost_as"]) == ("lost", "Lost between checks")
    assert (body["base"]["k"], body["base"]["n"]) == (2, 3)  # lost, aborted; calved followed too
    assert _reasons(client, auth_headers, aborted.transfer_id)["lost_as"] == "Abortion"
    assert _reasons(client, auth_headers, calved.transfer_id)["kind"] is None
    assert _reasons(client, auth_headers, imported.transfer_id)["kind"] is None

    listed = client.get("/possible-reasons/", params={"kind": "lost"}, headers=auth_headers).json()
    assert {t["transfer_id"] for t in listed["transfers"]} == {lost.transfer_id, aborted.transfer_id}


def test_lost_to_follow_up_and_awaiting_are_neither_kind(client, auth_headers, db_session, admin_org_id):
    gone = _transfer(db_session, admin_org_id, lost_follow_up=True, pc1_result="Open")
    waiting = _transfer(db_session, admin_org_id)
    assert _reasons(client, auth_headers, gone.transfer_id)["kind"] is None
    assert _reasons(client, auth_headers, waiting.transfer_id)["kind"] is None


def test_the_list_filters_by_what_stands_out_and_by_farm(client, auth_headers, db_session, admin_org_id):
    slow = _protocol(db_session, admin_org_id, "Slow protocol")
    _many(db_session, admin_org_id, 4, 36, protocol_id=slow.protocol_id, farm_location="North")
    _many(db_session, admin_org_id, 36, 24, farm_location="South")

    def listed(**params):
        answer = client.get("/possible-reasons/", params=params, headers=auth_headers)
        assert answer.status_code == 200, answer.text
        return answer.json()

    everything = listed()
    assert everything["total"] == 60 and everything["quiet"] == 24 and everything["farms"] == ["North", "South"]
    [worse] = [g for g in everything["worse"] if g["key"] == "protocol"]
    assert (worse["value"], worse["transfers"], worse["review"]) == ("Slow protocol", 36, False)
    assert len(listed(stands_out="protocol:Slow protocol")["transfers"]) == 36
    assert len(listed(stands_out="none")["transfers"]) == 24
    assert {t["farm"] for t in listed(farm="South")["transfers"]} == {"South"}
    assert client.get("/possible-reasons/", params={"kind": "other"}, headers=auth_headers).status_code == 422


def test_a_pregnant_transfer_has_no_reasons_and_an_unknown_one_is_not_found(
        client, auth_headers, db_session, admin_org_id):
    _many(db_session, admin_org_id, 1, 1)
    pregnant = _transfer(db_session, admin_org_id, pc1_result="Pregnant")
    assert _reasons(client, auth_headers, pregnant.transfer_id)["items"] == []
    assert client.get("/possible-reasons/999999", headers=auth_headers).status_code == 404
