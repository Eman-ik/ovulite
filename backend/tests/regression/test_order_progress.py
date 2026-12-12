"""Regression: client orders through the API, their progress computed from the records (SRS FR2.53 to FR2.58,
§3.12.9; migration 034, DEC-107 step 6, DEC-108).

Orders and their lines existed only as imported history (migration 025): nothing could record or change an order,
link a transfer to the line it serves, or say how far an order had got. Now administrators do all three; staff read the
progress and pairings, not the terms; progress counts only what the linked records say, under the order's own
definition of a delivered pregnancy, and the sheets' figures stay beside it.
"""
from datetime import date, timedelta

from app.models import ETTransfer
from app.models.calving_record import CalvingRecord
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.pregnancy_check import PregnancyCheck
from app.models.record_correction import RecordCorrection
from app.services.order_progress import Course, classify

from ..et_numbers import next_et_number
from .two_organizations import add_organization, add_user, headers, login

DAY0 = date(2025, 6, 1)


def _client(db_session, org_id, name="Order Farm"):
    client_row = Client(name=name, organization_id=org_id)
    db_session.add(client_row)
    db_session.flush()
    return client_row


def _transfer(db_session, org_id, *results, calving=None, lost_follow_up=False, client_id=None, **fields):
    """A transfer on DAY0 with checks (days after, result) as recorded rows."""
    transfer = ETTransfer(organization_id=org_id, et_number=next_et_number(), et_date=DAY0, client_id=client_id,
                          follow_up_lost_on=DAY0 + timedelta(days=90) if lost_follow_up else None,
                          follow_up_lost_reason="Sold" if lost_follow_up else None, **fields)
    db_session.add(transfer)
    db_session.flush()
    for days, result in results:
        db_session.add(PregnancyCheck(organization_id=org_id, transfer_id=transfer.transfer_id, result=result,
                                      check_date=DAY0 + timedelta(days=days), days_post_transfer=days))
    if calving:
        db_session.add(CalvingRecord(organization_id=org_id, transfer_id=transfer.transfer_id, outcome=calving,
                                     calving_date=None, date_basis="not_recorded", recorded_as=calving))
    db_session.flush()
    return transfer


def _order(client, h, client_id, **fields):
    # A new order says how many pregnancies (DEC-182); a test that does not care orders one.
    response = client.post("/orders/", json={"client_id": client_id, "pregnancies_ordered": 1, **fields}, headers=h)
    assert response.status_code == 201, response.text
    return response.json()


def _line(client, h, order_id, **fields):
    response = client.post(f"/orders/{order_id}/lines", json=fields, headers=h)
    assert response.status_code == 201, response.text
    return response.json()


def _link(client, h, line_id, transfer_id, expected=200):
    response = client.post(f"/orders/lines/{line_id}/transfers", json={"transfer_id": transfer_id}, headers=h)
    assert response.status_code == expected, response.text
    return response.json()


def test_fr2_53_fr2_58_administrators_record_orders_and_staff_read_them_without_the_terms(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, order_date="2026-03-02", pregnancies_ordered=2,
                   terms_recorded="2 pregnancies of 3 months at 150,000 each", recipients_supplied_by="Programme",
                   delivered_basis="Second check")
    assert (order["status"], order["client_name"]) == ("New", "Order Farm")
    assert order["code"] == "CO-2026-01"  # the server's code, in the year of the order (DEC-172)
    assert order["progress"]["definition"] == "Pregnant at the second check"

    add_user(db_session, admin_org_id, "orders_vet", "veterinarian")
    add_user(db_session, admin_org_id, "orders_viewer", "viewer")
    vet = headers(login(client, "orders_vet"))
    seen = client.get(f"/orders/{order['order_id']}", headers=vet).json()
    assert seen["terms_recorded"] is None and seen["pregnancies_ordered"] == 2  # terms for administrators only
    assert client.get("/orders/", headers=vet).json()["items"][0]["terms_recorded"] is None
    assert client.get(f"/orders/{order['order_id']}", headers=auth_headers).json()["terms_recorded"].endswith("each")
    assert client.post("/orders/", json={"client_id": farm.client_id}, headers=vet).status_code == 403
    assert client.get("/orders/", headers=headers(login(client, "orders_viewer"))).status_code == 403

    # What counts as delivered must be countable; an unknown field is refused, not dropped.
    refused = client.post("/orders/", json={"client_id": farm.client_id, "pregnancies_ordered": 1,
                                             "delivered_basis": "Days after"},
                          headers=auth_headers)
    assert refused.status_code == 422 and "days after" in refused.text.lower()
    assert client.post("/orders/", json={"client_id": farm.client_id, "price": 5}, headers=auth_headers).status_code == 422
    assert client.post("/orders/", json={"client_id": farm.client_id, "code": "ORD-T1"},
                       headers=auth_headers).status_code == 422  # the code is the server's (DEC-172)


def test_fr2_56_progress_counts_only_what_the_linked_records_say_under_the_definition(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=4, delivered_basis="Second check")
    line_id = _line(client, auth_headers, order["order_id"], purpose="Embryo transfer")["lines"][0]["line_id"]
    records = {
        "delivered": _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")),
        "awaiting": _transfer(db_session, admin_org_id, (30, "Pregnant")),
        "failed": _transfer(db_session, admin_org_id, (30, "Open")),
        "lost": _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Open")),
        "follow-up": _transfer(db_session, admin_org_id, lost_follow_up=True),
        "delivered, then aborted": _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"),
                                             calving="Abortion"),
        # An older record keeps its checks on the transfer.
        "older": _transfer(db_session, admin_org_id, pc1_date=DAY0 + timedelta(days=28), pc1_result="Pregnant",
                           pc2_date=DAY0 + timedelta(days=70), pc2_result="Pregnant"),
    }
    for transfer in records.values():
        body = _link(client, auth_headers, line_id, transfer.transfer_id)
    p = body["progress"]
    assert (p["linked"], p["delivered"], p["delivered_then_lost"], p["awaiting"], p["failed"], p["lost"],
            p["lost_to_follow_up"]) == (7, 3, 1, 1, 1, 1, 1)
    assert (p["pregnant_at_first_check"], p["pregnant_at_second_check"], p["still_to_deliver"]) == (5, 3, 1)
    states = {r["record_id"]: r["state"] for r in body["lines"][0]["records"]}
    assert states[records["lost"].transfer_id] == "lost" and states[records["older"].transfer_id] == "delivered"
    assert body["status"] == "In progress"  # the first line started it (§3.12.9)

    # Under "first check" the pregnancy later found open was delivered, and is counted as lost after delivery.
    changed = client.put(f"/orders/{order['order_id']}?version={body['version']}",
                         json={"delivered_basis": "First check"}, headers=auth_headers)
    assert changed.status_code == 200, changed.text
    p = changed.json()["progress"]
    assert (p["delivered"], p["delivered_then_lost"], p["still_to_deliver"]) == (5, 2, 0)

    # With no definition nothing is counted as delivered, and the answer says why.
    cleared = client.put(f"/orders/{order['order_id']}?version={changed.json()['version']}",
                         json={"delivered_basis": None}, headers=auth_headers).json()
    assert cleared["progress"]["delivered"] is None and cleared["progress"]["still_to_deliver"] is None
    assert "not recorded" in cleared["progress"]["definition_missing"]
    # The three still pregnant are "pregnant", not awaiting a check; the aborted one is lost.
    assert (cleared["progress"]["pregnant"], cleared["progress"]["awaiting"], cleared["progress"]["lost"]) == (3, 0, 2)


def test_fr2_56_each_course_takes_one_state():
    def state(results, basis="Second check", days=None, **flags):
        return classify(Course("transfer", 1, "ET 1", DAY0, results=list(results), **flags), basis, days)

    assert state([(28, "Pregnant"), (95, "Pregnant")], "Days after", 83)["state"] == "delivered"
    assert state([(28, "Pregnant"), (60, "Pregnant")], "Days after", 83)["state"] == "awaiting"
    # Never delivered past an Open result: the records disagree, and that is for the vet team, not a count.
    assert state([(28, "Open"), (60, "Pregnant")], "Second check")["state"] == "awaiting"
    assert state([(28, "Open"), (95, "Pregnant")], "Days after", 83)["state"] == "awaiting"
    assert state([], "First check", live_birth=True)["state"] == "delivered"
    assert state([(30, "Pregnant")], loss_recorded=True)["state"] == "lost"
    assert state([(30, "Pregnant")], lost_to_follow_up=True)["detail"] == "Lost to follow-up after a pregnant result"
    assert state([(30, "Lost")])["state"] == "failed"
    done = state([(30, "Pregnant"), (60, "Pregnant"), (90, "Lost")])
    assert (done["state"], done["delivered_then_lost"]) == ("delivered", True)
    # No definition: never delivered, and a pregnancy is not "awaiting a check" either; a live birth is not "no result".
    assert state([(30, "Pregnant"), (60, "Pregnant")], None)["state"] == "pregnant"
    assert state([], None, live_birth=True)["detail"].startswith("Live birth recorded; not counted as delivered")
    assert state([], None)["state"] == "awaiting"
    assert state([(34, "Pregnant")], "First check")["detail"] == "Pregnant at a check 34 days after the transfer"


def test_fr2_55_a_record_serves_one_line_of_its_own_client_and_its_kind(client, auth_headers, db_session,
                                                                        admin_org_id):
    farm, other_farm = _client(db_session, admin_org_id), _client(db_session, admin_org_id, "Another Farm")
    first = _order(client, auth_headers, farm.client_id)
    second = _order(client, auth_headers, farm.client_id)
    for made in (first, second):  # as the imported orders: no definition
        db_session.get(ClientOrder, made["order_id"]).delivered_basis = None
    db_session.flush()
    # Each order is made with a line of its own (DEC-172); the lines added here come after it.
    et_line = _line(client, auth_headers, first["order_id"], purpose="Embryo transfer")["lines"][-1]["line_id"]
    ai_line = _line(client, auth_headers, second["order_id"], purpose="Insemination")["lines"][-1]["line_id"]
    open_line = _line(client, auth_headers, second["order_id"])["lines"][-1]["line_id"]
    transfer = _transfer(db_session, admin_org_id, (30, "Pregnant"), client_id=farm.client_id)

    _link(client, auth_headers, et_line, transfer.transfer_id)
    again = _link(client, auth_headers, open_line, transfer.transfer_id, expected=409)
    assert "counts toward order" in again["detail"] and "one line only" in again["detail"]
    assert _link(client, auth_headers, ai_line, transfer.transfer_id, expected=422)
    stranger = _transfer(db_session, admin_org_id, client_id=other_farm.client_id)
    assert "another client" in _link(client, auth_headers, open_line, stranger.transfer_id, expected=409)["detail"]

    cycle = InseminationCycle(organization_id=admin_org_id, animal_tag="AI-77", decision="Inseminated",
                              insemination_date=DAY0)
    db_session.add(cycle)
    db_session.flush()
    db_session.add(InseminationCheck(organization_id=admin_org_id, cycle_id=cycle.cycle_id,
                                     check_date=DAY0 + timedelta(days=35), result="Pregnant"))
    db_session.flush()
    assert client.post(f"/orders/lines/{et_line}/inseminations", json={"cycle_id": cycle.cycle_id},
                       headers=auth_headers).status_code == 422
    served = client.post(f"/orders/lines/{ai_line}/inseminations", json={"cycle_id": cycle.cycle_id},
                         headers=auth_headers).json()
    record = next(line for line in served["lines"] if line["line_id"] == ai_line)["records"][0]
    assert (record["kind"], record["state"], record["detail"]) == (
        "insemination", "pregnant", "Pregnant at a check 35 days after the insemination; not counted as delivered: "
                                    "the order records no definition")

    # Another organization's transfer is not found; an unlinked one leaves the line.
    other_org = add_organization(db_session, "orders-elsewhere")
    elsewhere = _transfer(db_session, other_org.organization_id)
    assert _link(client, auth_headers, et_line, elsewhere.transfer_id, expected=404)
    gone = client.delete(f"/orders/lines/{et_line}/transfers/{transfer.transfer_id}", headers=auth_headers).json()
    assert gone["progress"]["linked"] == 0 and db_session.get(ETTransfer, transfer.transfer_id).order_line_id is None


def test_3_12_9_an_order_completes_only_on_its_delivered_pregnancies_and_reopens_as_a_correction(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    oid = order["order_id"]

    def put(body, version, reason=None, expected=200):
        url = f"/orders/{oid}?version={version}" + (f"&reason={reason}" if reason else "")
        response = client.put(url, json=body, headers=auth_headers)
        assert response.status_code == expected, response.text
        return response.json()

    assert "New to Completed" in put({"status": "Completed"}, 1, expected=409)["detail"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    version = _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id, (30, "Pregnant")).transfer_id)[
        "version"]
    version = put({"delivered_basis": None}, version)["version"]  # a new order's PC2 (DEC-175), cleared
    assert "not recorded" in put({"status": "Completed"}, version, expected=409)["detail"]
    order = put({"delivered_basis": "Second check"}, version)
    assert "0 delivered of 1" in put({"status": "Completed"}, order["version"], expected=409)["detail"]
    order = put({"delivered_basis": "First check", "status": "Completed"}, order["version"])
    assert order["status"] == "Completed" and order["progress"]["still_to_deliver"] == 0

    # Completed: nothing is linked until it is reopened, and reopening is a correction with its reason.
    assert "Reopen it first" in _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id).transfer_id,
                                      expected=409)["detail"]
    assert put({"status": "In progress"}, order["version"], expected=422)["detail"]["code"] == \
        "correction_reason_required"
    order = put({"status": "In progress"}, order["version"], reason="the pregnancy was lost; one is replaced")
    kept = db_session.query(RecordCorrection).filter(RecordCorrection.record_type == "client_order",
                                                     RecordCorrection.record_id == oid).one()
    assert (kept.field, kept.old_value, kept.new_value) == ("status", "Completed", "In progress")

    # A stale save is refused; cancelling needs a reason and is final.
    assert put({"notes": "late"}, 1, expected=409)["detail"]["code"] == "changed_since_read"
    assert put({"status": "Cancelled"}, order["version"], expected=422)
    order = put({"status": "Cancelled", "cancel_reason": "The client withdrew"}, order["version"])
    assert (order["status"], order["cancel_reason"]) == ("Cancelled", "The client withdrew")
    assert put({"status": "In progress"}, order["version"], expected=409)


def test_fr2_57_the_sheets_figures_stay_apart_and_each_difference_is_listed(client, auth_headers, db_session,
                                                                            admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = ClientOrder(organization_id=admin_org_id, client_id=farm.client_id, status="In progress",
                        pregnancies_ordered=2, delivered_basis="First check", reported_first_check=2,
                        reported_remaining=0, source_reference="sheet")
    db_session.add(order)
    db_session.flush()
    line = ClientOrderLine(organization_id=admin_org_id, order_id=order.order_id, line_number=1, reported_pregnancies=2,
                           reported_pending=1, reported_embryos_in_stock=1, source_reference="sheet row 4")
    db_session.add(line)
    db_session.flush()
    transfer = _transfer(db_session, admin_org_id, (30, "Pregnant"))
    transfer.order_line_id = line.line_id
    today = date.today()
    db_session.add_all([
        Embryo(organization_id=admin_org_id, status="Frozen", fresh_or_frozen="Frozen", owner_client_id=farm.client_id,
               order_line_id=line.line_id, storage_end_date=today - timedelta(days=1), freezing_date=date(2024, 1, 5)),
        Embryo(organization_id=admin_org_id, status="Thawed", fresh_or_frozen="Frozen", owner_client_id=farm.client_id),
    ])
    db_session.flush()

    body = client.get(f"/orders/{order.order_id}", headers=auth_headers).json()
    p = body["progress"]
    assert (p["delivered"], p["still_to_deliver"]) == (1, 1)  # the sheet's "remaining 0" is not added to it
    found = {(d["where"], d["figure"]): (d["reported"], d["computed"]) for d in p["differences"]}
    assert found == {("Order", "pregnant at the first check"): (2, 1), ("Order", "remaining"): (0, 1),
                     ("Line 1", "pregnancies"): (2, 1), ("Line 1", "pending"): (1, 0)}
    stored = p["embryos_in_storage"]
    assert len(stored) == 1 and stored[0]["past_storage_end"] is True  # the thawed one is not in storage
    assert body["lines"][0]["embryos_in_storage"] == 1

    # A line from the order sheets is their record, and is not deleted.
    refused = client.delete(f"/orders/lines/{line.line_id}", headers=auth_headers)
    assert refused.status_code == 409 and "order sheets" in refused.json()["detail"]
    added = _line(client, auth_headers, order.order_id, quantity=1)
    new_line = next(x for x in added["lines"] if x["line_id"] != line.line_id)
    assert new_line["line_number"] == 2
    assert client.delete(f"/orders/lines/{new_line['line_id']}", headers=auth_headers).json()["line_count"] == 1
