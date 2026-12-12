"""Regression: the gaps a demonstration shows, P1 phase 1 (owner, 12 December 2026; DEC-181).

* An insemination order's start opens the insemination form, filled from its order line and day; the cycle recorded
  there serves the line (``order_line_id``), is the order's client's, and takes the order off the list to start. A line
  for embryo transfer, or another client, is refused.
* The confirmed pregnancies not handed to the client yet are the administrators' step, until the handover is recorded,
  for an order begun in this system (Start order, or its first line or record, which keeps ``started_at``); an order
  imported already In progress is not listed.
* A first pregnancy result needs no reason; changing a recorded one still does (in ``test_owner_feedback``).
The order made from a lead is the screen's (``OrdersPages.tsx``, ``fromLead``): it posts an ordinary order.
"""
from datetime import date, timedelta

from ..et_numbers import next_et_number
from .test_order_progress import _client, _line, _link, _order, _transfer
from .two_organizations import add_user, headers, login

TODAY = date.today()


def _cow(client, h):
    made = client.post("/recipients/", headers=h, json={"tag_id": f"AI-{next_et_number()}"})
    assert made.status_code == 201, made.text
    return made.json()["recipient_id"]


def _cycle(client, h, cow, expected=201, **fields):
    answer = client.post("/inseminations/", headers=h, json={"recipient_id": cow, "decision": "Inseminated",
                                                             "insemination_date": TODAY.isoformat(), **fields})
    assert answer.status_code == expected, answer.text
    return answer.json()


def test_an_insemination_order_starts_on_the_insemination_form_and_the_cycle_serves_its_line(
        client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, purpose="Insemination", pregnancies_ordered=1)
    oid = order["order_id"]
    line = order["lines"][0]["line_id"]
    started = client.post(f"/orders/{oid}/start", headers=h, params={"version": order["version"]},
                          json={"planned_start_on": TODAY.isoformat()})
    assert started.status_code == 200, started.text

    def to_start():
        return [r for r in client.get("/vet/worklist", headers=h).json()["orders_to_start"] if r["order_id"] == oid]

    row = to_start()[0]
    assert row["link"] == f"/insemination?new=1&order={oid}&line={line}&day={TODAY.isoformat()}"

    # Refused: another client's cycle, and a line for embryo transfer.
    other = _client(db_session, admin_org_id, name="Another Farm")
    assert "another client" in _cycle(client, h, _cow(client, h), 422, order_line_id=line,
                                      client_id=other.client_id)["detail"]
    et = _order(client, h, farm.client_id, purpose="Embryo transfer")
    assert "for embryo transfer" in _cycle(client, h, _cow(client, h), 422,
                                           order_line_id=et["lines"][0]["line_id"])["detail"]

    cycle = _cycle(client, h, _cow(client, h), order_line_id=line)
    assert cycle["client_id"] == farm.client_id
    assert to_start() == []
    detail = client.get(f"/orders/{oid}", headers=h).json()
    assert [r["record_id"] for r in detail["lines"][0]["records"]] == [cycle["cycle_id"]]


def test_confirmed_pregnancies_wait_for_their_handover_on_the_administrators_list(
        client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    add_user(db_session, admin_org_id, "handover_vet", "veterinarian")
    vet = headers(login(client, "handover_vet"))
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=2, delivered_basis="Second check")
    oid = order["order_id"]
    line = _line(client, h, oid)["lines"][0]["line_id"]
    confirmed = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    _link(client, h, line, confirmed.transfer_id)
    _link(client, h, line, _transfer(db_session, admin_org_id, (30, "Pregnant")).transfer_id)  # not confirmed yet

    def steps(who):
        return [r for r in client.get("/vet/worklist", headers=who).json()["order_steps"]
                if r["order_id"] == oid and r["step"] == "handover"]

    step = steps(h)[0]
    assert (step["title"], step["team"], step["count"], step["link"]) == (
        "1 confirmed pregnancy to hand over", "Administrators", 1, f"/orders/{oid}")
    assert not steps(vet)
    assert any(a["key"] == f"handover:{oid}" for a in client.get("/notifications/orders", headers=h).json()["alerts"])

    detail = client.get(f"/orders/{oid}", headers=h).json()
    handed = client.post(f"/orders/{oid}/deliveries", headers=h, params={"version": detail["version"]},
                         json={"transfer_ids": [confirmed.transfer_id],
                               "delivered_on": (TODAY - timedelta(days=1)).isoformat()})
    assert handed.status_code == 201, handed.text
    assert not steps(h)

    # Begun by its line: the start is kept, and the history still says it by the status change, with who.
    events = [e["what"] for e in client.get(f"/orders/{oid}/history", headers=h).json()["events"]]
    assert "Order In progress" in events and "Order started" not in events


def test_an_order_imported_in_progress_lists_no_handover(client, auth_headers, db_session, admin_org_id):
    from app.models.client_order import ClientOrder

    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=1, delivered_basis="Second check")
    oid = order["order_id"]
    line = _line(client, h, oid)["lines"][0]["line_id"]
    _link(client, h, line, _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")).transfer_id)
    row = db_session.get(ClientOrder, oid)
    assert row.started_at is not None and row.started_by_id is None
    row.started_at = None  # as the import leaves it: In progress from the sheets, never begun here
    db_session.commit()

    assert not [r for r in client.get("/vet/worklist", headers=h).json()["order_steps"]
                if r["order_id"] == oid and r["step"] == "handover"]
