"""Regression: recipients prepared for an order (owner, 12 December 2026; DEC-184, P1 phase 4).

* **An evaluation for an order.** A recipient's evaluation may name an order line (migration 067): one of an open order,
  for embryo transfer, and a recipient of the breed the order asks for (hers unrecorded is not refused).
* **A plan for an order.** A planned transfer of an order's embryo is the order's, and takes only a recipient of its
  breed, as the transfer does.
* **The order's recipients.** The order's answer lists each recipient prepared for it, with her latest evaluation for it
  and her plan.
* **Matching from the order.** Matching opens on the order: its embryos, its recipient breed, the recipients evaluated
  for it; the pool may be narrowed to them.
"""
from datetime import date, timedelta

from ..et_numbers import next_et_number
from .test_dec_182 import _embryo, _put
from .test_order_progress import _client, _order

TODAY = date.today()


def _recipient(client, h, breed=None):
    body = {"tag_id": f"PR-{next_et_number()}", **({"breed": breed} if breed else {})}
    answer = client.post("/recipients/", headers=h, json=body)
    assert answer.status_code == 201, answer.text
    return answer.json()["recipient_id"]


def _evaluate(client, h, recipient_id, line_id=None, expected=201, **fields):
    body = {"evaluation_date": TODAY.isoformat(), "cl_present": True, "cl_diameter_mm": 18, "body_condition_score": 3.25,
            "eligibility": "Acceptable", **({"order_line_id": line_id} if line_id else {}), **fields}
    answer = client.post(f"/vet/recipients/{recipient_id}/evaluations", headers=h, json=body)
    assert answer.status_code == expected, answer.text
    return answer.json()


def _plan(client, h, recipient_id, embryo_id, expected=201):
    answer = client.post("/vet/planned-transfers", headers=h, json={
        "recipient_id": recipient_id, "embryo_id": embryo_id, "planned_date": (TODAY + timedelta(days=3)).isoformat()})
    assert answer.status_code == expected, answer.text
    return answer.json()


def test_an_evaluation_names_the_order_it_prepares_her_for(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, purpose="Embryo transfer", recipient_breed="Cholistani",
                   new_breeds=["Cholistani"])
    line = order["lines"][0]["line_id"]
    cow, other, unknown = _recipient(client, h, "Cholistani"), _recipient(client, h, "Nili-Ravi"), _recipient(client, h)

    assert "asks for Cholistani recipients" in _evaluate(client, h, other, line, 422)["detail"]
    seen = _evaluate(client, h, cow, line)
    assert (seen["order_line_id"], seen["order_code"]) == (line, order["code"])
    assert _evaluate(client, h, unknown, line)["order_code"] == order["code"]  # her breed is not recorded: not refused
    listed = client.get(f"/vet/recipients/{cow}/evaluations", headers=h).json()
    assert listed[0]["order_code"] == order["code"]
    assert "does not identify an order line" in _evaluate(client, h, cow, 2_000_000, 422)["detail"]

    # An evaluation without an order may be given one later, under the same rules.
    plain = _evaluate(client, h, other)
    assert plain["order_code"] is None
    changed = client.patch(f"/vet/evaluations/{plain['evaluation_id']}", headers=h, params={"version": plain["version"]},
                           json={"order_line_id": line})
    assert changed.status_code == 422 and "asks for Cholistani" in changed.json()["detail"]

    # An insemination order takes no recipient; an ended order takes none.
    insemination = _order(client, h, farm.client_id, purpose="Insemination")
    assert "takes no recipient" in _evaluate(client, h, cow, insemination["lines"][0]["line_id"], 422)["detail"]
    ended = _order(client, h, farm.client_id, purpose="Embryo transfer")
    _put(client, h, ended["order_id"], status="Cancelled", cancel_reason="The client changed plans")
    assert "is Cancelled" in _evaluate(client, h, cow, ended["lines"][0]["line_id"], 409)["detail"]


def test_the_order_lists_its_recipients_and_matching_opens_on_it(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, purpose="Embryo transfer", recipient_breed="Cholistani",
                   new_breeds=["Cholistani"], storage_months=12)
    oid, line = order["order_id"], order["lines"][0]["line_id"]
    frozen = {"status": "Frozen", "fresh_or_frozen": "Frozen", "freezing_date": TODAY - timedelta(days=5)}
    first, second = _embryo(db_session, admin_org_id, line, **frozen), _embryo(db_session, admin_org_id, line, **frozen)
    elsewhere = _embryo(db_session, admin_org_id, None, **frozen)
    cow, other, unknown = _recipient(client, h, "Cholistani"), _recipient(client, h, "Nili-Ravi"), _recipient(client, h)
    _evaluate(client, h, cow, line)
    _evaluate(client, h, unknown, line)
    _evaluate(client, h, other)  # evaluated, but not for this order

    # A plan of the order's embryo takes a recipient of its breed, and says whose order it is.
    assert "asks for Cholistani recipients" in _plan(client, h, other, first.embryo_id, 422)["detail"]
    plan = _plan(client, h, cow, first.embryo_id)
    assert plan["order_code"] == order["code"]
    assert _plan(client, h, other, elsewhere.embryo_id)["order_code"] is None  # no order, no breed asked

    detail = client.get(f"/orders/{oid}", headers=h).json()
    rows = {r["recipient_id"]: r for r in detail["recipients"]}
    assert set(rows) == {cow, unknown}
    assert rows[cow]["evaluation"]["eligibility"] == "Acceptable" and rows[cow]["evaluation"]["cl_mm"] == 18
    assert (rows[cow]["plan"]["embryo_id"], rows[cow]["plan"]["status"]) == (first.embryo_id, "Planned")
    assert rows[unknown]["plan"] is None

    # Matching opens on the order: its embryos (a reserved one is not offered), its breed, its evaluated recipients.
    opened = client.get(f"/matching/order/{oid}", headers=h).json()
    assert (opened["code"], opened["recipient_breed"]) == (order["code"], "Cholistani")
    assert opened["recipient_ids"] == sorted([cow, unknown])
    offered = [e["embryo_id"] for e in client.get("/matching/embryos", headers=h, params={"order_id": oid}).json()]
    assert offered == [second.embryo_id]
    pool = client.get("/matching/candidates", headers=h, params={
        "embryo_id": second.embryo_id, "on_date": (TODAY + timedelta(days=3)).isoformat(),
        "recipient_ids": opened["recipient_ids"]}).json()
    assert [r["recipient_id"] for r in pool["eligible"]] == [unknown]
    assert [r["recipient_id"] for r in pool["left_out"]] == [cow]  # her transfer is already planned
    assert client.get("/matching/order/2000000", headers=h).status_code == 404


def test_the_order_offers_the_embryos_matching_offers():
    from app.services import matching, order_recipients
    assert order_recipients.USABLE == matching.USABLE
