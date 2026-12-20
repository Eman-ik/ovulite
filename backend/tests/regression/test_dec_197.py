"""Regression: the bell tells each person only of work they can do, and an administrator only through the client's order
(the owner, 20 December 2026; DEC-197; SRS FR4.12, CI-9)."""
from datetime import date

from app.models import Client, ClientOrder, ClientOrderLine

from .test_vet_worklist import _transfer
from .two_organizations import add_user, headers, login


def _order(db, org, code, status="In progress"):
    client = Client(organization_id=org, name=f"Client of {code}")
    db.add(client)
    db.flush()
    order = ClientOrder(organization_id=org, client_id=client.client_id, code=code, status=status, pregnancies_ordered=2)
    db.add(order)
    db.flush()
    line = ClientOrderLine(organization_id=org, order_id=order.order_id, line_number=1)
    db.add(line)
    db.flush()
    return client, order, line


def _bell(client, h):
    answer = client.get("/notifications/orders", headers=h)
    assert answer.status_code == 200, answer.text
    return {a["key"]: a for a in answer.json()["alerts"]}


def test_dec197_an_administrator_hears_of_overdue_checks_through_the_order(client, auth_headers, db_session, admin_org_id):
    org = admin_org_id
    who, order, line = _order(db_session, org, "CO-T197-01")
    late = [_transfer(db_session, org, 70), _transfer(db_session, org, 75)]
    _, waiting, waiting_line = _order(db_session, org, "CO-T197-02")
    _, ended, ended_line = _order(db_session, org, "CO-T197-03", status="Completed")
    due, after = _transfer(db_session, org, 30), _transfer(db_session, org, 70)
    for transfer, its in ((late[0], line), (late[1], line), (due, waiting_line), (after, ended_line)):
        transfer.order_line_id = its.line_id
    _transfer(db_session, org, 70)  # serves no order: on the worklist and the home page, not in the bell
    db_session.flush()

    checks = {k: a for k, a in _bell(client, auth_headers).items() if k.startswith("check:")}
    assert list(checks) == [f"check:{order.order_id}"]  # not the one only due, not the ended order's
    item = checks[f"check:{order.order_id}"]
    assert item["client_id"] == who.client_id and item["client_name"] == who.name and item["code"] == "CO-T197-01"
    assert item["link"] == f"/orders/{order.order_id}" and item["state"] == "overdue"
    assert all(f"ET {t.et_number}" in item["detail"] for t in late)
    # DEC-200: the bell says how many days late; the 75-day-old transfer's check was on time until its 60th day.
    assert (date.fromisoformat(item["due_on"]) - date.today()).days == -15

    # The veterinarian has the checks themselves, in their own part of the bell; the laboratory has neither.
    for role in ("veterinarian", "embryologist"):
        user = add_user(db_session, org, f"bell197_{role}", role)
        assert not [k for k in _bell(client, headers(login(client, user.username))) if k.startswith("check:")], role


def test_dec197_the_embryologist_is_not_told_of_outcomes_they_cannot_record():
    from app.api.dashboard import _ALERT_PAGES, DASHBOARD_SCOPE

    assert DASHBOARD_SCOPE["embryologist"]["alerts"] == {"blastocyst_rate"}
    assert "embryologist" not in _ALERT_PAGES["predictions_pending_outcome"]
