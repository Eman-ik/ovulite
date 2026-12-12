"""Regression: an order ends cleanly (owner, 12 December 2026; DEC-182, P1 phase 2).

* **Closed, partly delivered.** An In progress order that will not reach its number is Closed with its reason, apart
  from Cancelled and Completed; refused while it is complete; reopened only as a correction; a closed order takes no
  new record.
* **Its embryos decided.** Cancelling or closing an order is refused until each of its embryos still in the programme
  (fresh, thawed, frozen, reserved) is kept in the bank (frozen, never thawed) or discarded; an open planned transfer
  is cancelled with it; the client report lists the discards.
* **Required fields.** A new order orders at least one pregnancy; an order with no line is not started.
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.planned_transfer import PlannedTransfer
from app.models.recipient import Recipient

from ..et_numbers import next_et_number
from .test_order_progress import _client, _line, _link, _order, _transfer

TODAY = date.today()


def _put(client, h, oid, expected=200, reason=None, **body):
    version = client.get(f"/orders/{oid}", headers=h).json()["version"]
    params = {"version": version, **({"reason": reason} if reason else {})}
    answer = client.put(f"/orders/{oid}", headers=h, params=params, json=body)
    assert answer.status_code == expected, answer.text
    return answer.json()


def _embryo(db_session, org, line_id, **fields):
    values = {"origin": "Brought in", "status": "Transferable", "fresh_or_frozen": "Fresh", **fields}
    embryo = Embryo(organization_id=org, order_line_id=line_id, **values)
    db_session.add(embryo)
    db_session.flush()
    return embryo


def test_an_order_short_of_its_number_is_closed_with_its_reason(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=3, delivered_basis="Second check")
    oid = order["order_id"]
    line = _line(client, h, oid)["lines"][0]["line_id"]
    _link(client, h, line, _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")).transfer_id)

    assert "reason" in _put(client, h, oid, 422, status="Closed")["detail"]
    assert "cannot be completed" in _put(client, h, oid, 409, status="Completed")["detail"]
    closed = _put(client, h, oid, status="Closed", close_reason="The client accepts one pregnancy of three")
    assert (closed["status"], closed["close_reason"]) == ("Closed", "The client accepts one pregnancy of three")
    assert closed["open_embryos"] == []

    # A closed order takes no new record; it is reopened only as a correction.
    late = _transfer(db_session, admin_org_id, (30, "Pregnant"))
    assert "Reopen it first" in _link(client, h, line, late.transfer_id, 409)["detail"]
    assert _put(client, h, oid, 422, status="In progress")["detail"]["code"] == "correction_reason_required"
    assert _put(client, h, oid, status="In progress", reason="Closed in error")["status"] == "In progress"

    # A complete order is completed, not closed.
    done = _order(client, h, farm.client_id, pregnancies_ordered=1, delivered_basis="Second check")
    done_line = _line(client, h, done["order_id"])["lines"][0]["line_id"]
    _link(client, h, done_line, _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")).transfer_id)
    assert "Mark it completed" in _put(client, h, done["order_id"], 409, status="Closed",
                                       close_reason="Ends here")["detail"]


def test_ending_an_order_decides_each_of_its_embryos(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=2, storage_months=12)
    oid = order["order_id"]
    line = order["lines"][0]["line_id"]
    fresh = _embryo(db_session, admin_org_id, line)
    frozen = _embryo(db_session, admin_org_id, line, status="Frozen", fresh_or_frozen="Frozen",
                     freezing_date=TODAY - timedelta(days=5))
    kept = _embryo(db_session, admin_org_id, line, status="Frozen", fresh_or_frozen="Frozen",
                   freezing_date=TODAY - timedelta(days=5))
    reserved = _embryo(db_session, admin_org_id, line, status="Assigned", fresh_or_frozen="Frozen",
                       freezing_date=TODAY - timedelta(days=5))
    cow = Recipient(organization_id=admin_org_id, tag_id=f"END-{next_et_number()}")
    db_session.add(cow)
    db_session.flush()
    plan = PlannedTransfer(organization_id=admin_org_id, recipient_id=cow.recipient_id, embryo_id=reserved.embryo_id,
                           planned_date=TODAY + timedelta(days=3))
    db_session.add(plan)
    db_session.commit()

    listed = {e["embryo_id"]: e for e in client.get(f"/orders/{oid}", headers=h).json()["open_embryos"]}
    assert set(listed) == {fresh.embryo_id, frozen.embryo_id, kept.embryo_id, reserved.embryo_id}
    assert listed[fresh.embryo_id]["fates"] == ["Discard"]
    assert listed[kept.embryo_id]["fates"] == ["Keep", "Discard"] and listed[reserved.embryo_id]["planned"]

    why = "The client stops the programme"
    # Every embryo is decided, and as it may be.
    assert "not decided" in _put(client, h, oid, 409, status="Cancelled", cancel_reason=why,
                                 embryo_fates=[{"embryo_id": fresh.embryo_id, "fate": "Discard"}])["detail"]
    fates = [{"embryo_id": fresh.embryo_id, "fate": "Keep"}, {"embryo_id": frozen.embryo_id, "fate": "Discard"},
             {"embryo_id": kept.embryo_id, "fate": "Keep"}, {"embryo_id": reserved.embryo_id, "fate": "Keep"}]
    assert "Freeze a fresh one first" in _put(client, h, oid, 422, status="Cancelled", cancel_reason=why,
                                              embryo_fates=fates)["detail"]
    assert "only when the order is cancelled or closed" in _put(client, h, oid, 422, notes="x",
                                                                embryo_fates=fates)["detail"]
    fates[0]["fate"] = "Discard"
    cancelled = _put(client, h, oid, status="Cancelled", cancel_reason=why, embryo_fates=fates)
    assert cancelled["status"] == "Cancelled" and cancelled["open_embryos"] == []

    db_session.expire_all()
    state = {e.embryo_id: (e.status, e.discarded_reason) for e in db_session.query(Embryo).filter(
        Embryo.embryo_id.in_([fresh.embryo_id, frozen.embryo_id, kept.embryo_id, reserved.embryo_id]))}
    code = order["code"]
    assert state[fresh.embryo_id] == ("Discarded", f"Order {code} cancelled: {why}")
    assert state[frozen.embryo_id] == ("Discarded", f"Order {code} cancelled: {why}")
    assert state[kept.embryo_id] == ("Frozen", None)
    assert state[reserved.embryo_id] == ("Frozen", None)  # its planned transfer cancelled, back to stock
    plan_row = db_session.get(PlannedTransfer, plan.planned_id)
    assert (plan_row.status, plan_row.embryo_fate) == ("Cancelled", "Returned to stock")

    from app.models.user import User
    from app.services import client_report

    admin = db_session.query(User).filter(User.organization_id == admin_org_id, User.role == "admin").first()
    report = client_report.build(db_session, admin, order_id=oid)
    assert {d["embryo"] for d in report["discarded"]} == {f"Embryo {fresh.code}", f"Embryo {frozen.code}"}  # named by its code (DEC-188)
    assert report["progress"][0]["status"] == "Cancelled"


def test_a_new_order_orders_a_pregnancy_and_an_order_starts_with_a_line(client, auth_headers, db_session,
                                                                         admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    for body in ({}, {"pregnancies_ordered": 0}):
        refused = client.post("/orders/", headers=h, json={"client_id": farm.client_id, **body})
        assert refused.status_code == 422 and refused.json()["detail"][0]["loc"][-1] == "pregnancies_ordered"
    order = _order(client, h, farm.client_id, pregnancies_ordered=2)
    assert _put(client, h, order["order_id"], 422, pregnancies_ordered=0)["detail"][0]["loc"][-1] == \
        "pregnancies_ordered"

    # An older order with no line (before every new order had one) is not started.
    db_session.query(ClientOrderLine).filter(ClientOrderLine.order_id == order["order_id"]).delete()
    db_session.commit()
    row = db_session.get(ClientOrder, order["order_id"])
    db_session.refresh(row)
    started = client.post(f"/orders/{order['order_id']}/start", headers=h, params={"version": row.version},
                          json={"planned_start_on": TODAY.isoformat()})
    assert started.status_code == 422 and "no line" in started.json()["detail"]
