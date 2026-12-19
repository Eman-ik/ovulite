"""Regression: an order's handovers and its history (owner, 10 December 2026; DEC-175, phase 4 part 1).

The programme commits to a pregnancy confirmed at the second check (PC2); a calving is welcome, not the promise. A new
order takes that definition unless another is given. The order's counts split what is still awaited (no result yet,
or pregnant with PC2 to come). An administrator hands over confirmed pregnancies only, each once; the order is
Completed when those handed over reach the number ordered, and a void with its reason opens it again. The order's
history is built from its records, with who recorded each. The PC1 and PC2 rows name the order they serve.
"""
from datetime import date, timedelta

from app.models.order_delivery import OrderDelivery
from app.models.record_correction import RecordCorrection

from .test_order_progress import DAY0, _client, _line, _link, _order, _transfer
from .two_organizations import add_user, headers, login


def _hand_over(client, h, order_id, transfer_ids, on=None, expected=201, **extra):
    body = {"transfer_ids": transfer_ids, "delivered_on": (on or DAY0 + timedelta(days=70)).isoformat(), **extra}
    response = client.post(f"/orders/{order_id}/deliveries", json=body, headers=h)
    assert response.status_code == expected, response.text
    return response.json()


def test_a_new_order_commits_to_a_pregnancy_confirmed_at_the_second_check(client, auth_headers, db_session,
                                                                          admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    assert (order["delivered_basis"], order["progress"]["definition"]) == ("Second check", "Pregnant at the second check")
    other = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1, delivered_basis="First check")
    assert other["delivered_basis"] == "First check"  # a basis given is kept


def test_the_counts_split_what_is_awaited_and_confirmed_pregnancies_are_handed_over_once(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=2)
    oid = order["order_id"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    confirmed = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    confirmed_then_lost = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"), (120, "Lost"))
    waiting_pc2 = _transfer(db_session, admin_org_id, (30, "Pregnant"))
    no_result = _transfer(db_session, admin_org_id)
    failed = _transfer(db_session, admin_org_id, (30, "Open"))
    for t in (confirmed, confirmed_then_lost, waiting_pc2, no_result, failed):
        detail = _link(client, auth_headers, line_id, t.transfer_id)
    p = detail["progress"]
    assert (p["delivered"], p["delivered_then_lost"], p["awaiting_confirmation"], p["awaiting_result"], p["failed"],
            p["handed_over"], p["still_to_deliver"]) == (2, 1, 1, 1, 1, 0, 0)

    # Only a confirmed pregnancy of this order, on a day not before it, and not twice.
    assert "not a confirmed pregnancy" in _hand_over(client, auth_headers, oid, [waiting_pc2.transfer_id],
                                                     expected=409)["detail"]
    elsewhere = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    assert "does not serve this order" in _hand_over(client, auth_headers, oid, [elsewhere.transfer_id],
                                                     expected=422)["detail"]
    assert "before ET" in _hand_over(client, auth_headers, oid, [confirmed.transfer_id], on=DAY0 - timedelta(days=1),
                                     expected=422)["detail"]
    assert _hand_over(client, auth_headers, oid, [], expected=422)
    assert _hand_over(client, auth_headers, oid, [confirmed.transfer_id], on=date.today() + timedelta(days=2),
                      expected=422)

    detail = _hand_over(client, auth_headers, oid, [confirmed.transfer_id], note="Handed over at the farm")
    assert (detail["status"], detail["progress"]["handed_over"]) == ("In progress", 1)  # a partial handover
    record = next(r for r in detail["lines"][0]["records"] if r["record_id"] == confirmed.transfer_id)
    assert record["delivery_id"] and record["handed_over_on"] == (DAY0 + timedelta(days=70)).isoformat()
    handover = detail["progress"]["deliveries"][0]
    assert (handover["label"], handover["note"], handover["kind"]) == (
        f"ET {confirmed.et_number}", "Handed over at the farm", "transfer")
    assert "was handed over on" in _hand_over(client, auth_headers, oid, [confirmed.transfer_id], expected=409)["detail"]

    # A pregnancy handed over stays with its order and its transfer is not voided under it.
    gone = client.delete(f"/orders/lines/{line_id}/transfers/{confirmed.transfer_id}", headers=auth_headers)
    assert gone.status_code == 409 and "void the handover first" in gone.json()["detail"]
    voided = client.delete(f"/transfers/{confirmed.transfer_id}?reason=entered%20twice", headers=auth_headers)
    assert voided.status_code == 409 and "void the handover first" in voided.json()["detail"]

    # Confirmed, then lost, is still the commitment met: handed over, and the order is Completed.
    detail = _hand_over(client, auth_headers, oid, [confirmed_then_lost.transfer_id])
    assert (detail["status"], detail["progress"]["handed_over"]) == ("Completed", 2)

    # A handover voided with its reason: the order is open again, as a correction with that reason.
    first = detail["progress"]["deliveries"][0]["delivery_id"]
    url = f"/orders/{oid}/deliveries/{first}/void"
    assert client.post(url, json={"reason": ""}, headers=auth_headers).status_code == 422
    reopened = client.post(url, json={"reason": "Recorded on the wrong order"}, headers=auth_headers)
    assert reopened.status_code == 200, reopened.text
    assert (reopened.json()["status"], reopened.json()["progress"]["handed_over"]) == ("In progress", 1)
    kept = db_session.query(RecordCorrection).filter(RecordCorrection.record_type == "client_order",
                                                     RecordCorrection.record_id == oid).one()
    assert (kept.field, kept.new_value, kept.reason) == ("status", "In progress", "Recorded on the wrong order")
    row = db_session.query(OrderDelivery).execution_options(include_voided=True).filter(
        OrderDelivery.delivery_id == first).one()
    assert row.voided_at is not None  # voided, never deleted
    assert client.post(url, json={"reason": "again"}, headers=auth_headers).status_code == 404
    # ...and it can be handed over again.
    assert _hand_over(client, auth_headers, oid, [confirmed.transfer_id])["status"] == "Completed"


def test_only_administrators_hand_over_and_an_order_without_a_definition_hands_over_nothing(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    oid = order["order_id"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    t = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    version = _link(client, auth_headers, line_id, t.transfer_id)["version"]

    add_user(db_session, admin_org_id, "handover_vet", "veterinarian")
    vet = headers(login(client, "handover_vet"))
    assert _hand_over(client, vet, oid, [t.transfer_id], expected=403)

    cleared = client.put(f"/orders/{oid}?version={version}", json={"delivered_basis": None}, headers=auth_headers)
    assert cleared.status_code == 200 and cleared.json()["delivered_basis"] is None, cleared.text
    assert "not recorded" in _hand_over(client, auth_headers, oid, [t.transfer_id], expected=409)["detail"]


def test_the_history_tells_the_order_from_its_records_with_who_recorded_them(client, auth_headers, db_session,
                                                                             admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    oid = order["order_id"]
    started = client.post(f"/orders/{oid}/start?version={order['version']}",
                          json={"planned_start_on": date.today().isoformat()}, headers=auth_headers)
    assert started.status_code == 200, started.text
    line_id = started.json()["lines"][0]["line_id"] if started.json()["lines"] else \
        _line(client, auth_headers, oid)["lines"][0]["line_id"]
    t = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    _link(client, auth_headers, line_id, t.transfer_id)
    _hand_over(client, auth_headers, oid, [t.transfer_id])

    add_user(db_session, admin_org_id, "history_vet", "veterinarian")
    vet = headers(login(client, "history_vet"))
    events = client.get(f"/orders/{oid}/history", headers=vet)
    assert events.status_code == 200, events.text
    events = events.json()["events"]
    whats = [e["what"] for e in events]
    label = f"ET {t.et_number}"
    assert whats.index(f"{label}: embryo transferred") < whats.index(f"{label}: Pregnant") < \
        whats.index(f"Handed over: {label}")
    assert [e["detail"] for e in events if e["what"] == f"{label}: Pregnant"] == ["First check", "Second check"]
    assert "Order recorded" in whats and "Order started" in whats
    assert next(e for e in events if e["what"] == "Order recorded")["who"]  # the audit trail names who
    assert next(e for e in events if e["what"] == f"Handed over: {label}")["who"]
    assert next(e for e in events if e["what"] == "Order Completed")["kind"] == "status"
    dated = [e["on"] for e in events if e["on"]]
    assert dated == sorted(dated)


def test_the_pregnancy_checks_name_the_order_they_serve(client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    line_id = _line(client, auth_headers, order["order_id"])["lines"][0]["line_id"]
    today = date.today()
    t = _transfer(db_session, admin_org_id)
    t.et_date = today - timedelta(days=30)
    db_session.flush()
    _link(client, auth_headers, line_id, t.transfer_id)

    rows = client.get("/vet/worklist", headers=auth_headers).json()["checks"]
    row = next(r for r in rows if r["transfer_id"] == t.transfer_id)
    assert (row["order_id"], row["order_code"]) == (order["order_id"], order["code"])
    alerts = client.get("/notifications/checks", headers=auth_headers).json()["alerts"]
    pc1 = next(a for a in alerts if t.transfer_id in a["transfer_ids"])
    assert order["code"] in pc1["orders"]
