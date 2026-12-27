"""Regression: an order follows the number of pregnancies ordered, and lists its embryos (27 December 2026, DEC-204).

One pregnancy handed over made every stage of a ten-pregnancy order look finished, for the client's tracking page and
the order's own steps: a line's steps knew only its records. While an open order has fewer pregnancies confirmed than
ordered, its second check and handover stay under way and say how many of the number ordered; an order not started,
with no record, shows nothing under way (the review's item 20). The order's page lists every embryo of the order and
where it is now, and its history names the freezing and the thaw.
"""
from datetime import datetime, timedelta, timezone

from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw

from .test_order_deliveries import _hand_over
from .test_order_progress import DAY0, _client, _link, _order, _transfer


def _track(client, code):
    answer = client.post("/public/track", json={"tracking_code": code})
    assert answer.status_code == 200, answer.text
    [track] = answer.json()["tracks"]
    return answer.json(), {s["key"]: s for s in track["stages"]}


def _only_line(order):
    [line] = order["lines"]  # a new order makes its one line (DEC-172)
    return line["line_id"]


def _steps(client, h, order_id):
    answer = client.get(f"/orders/{order_id}/steps", headers=h)
    assert answer.status_code == 200, answer.text
    return [{s["key"]: s for s in line["steps"]} for line in answer.json()["lines"]]


def test_one_pregnancy_handed_over_does_not_finish_an_order_of_three(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=3)
    line_id = _only_line(order)
    confirmed = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    _link(client, h, line_id, confirmed.transfer_id)
    detail = _hand_over(client, h, order["order_id"], [confirmed.transfer_id])
    assert detail["status"] == "In progress"

    body, stages = _track(client, order["tracking_code"])
    assert body["pregnancies"]["ordered"] == 3 and body["pregnancies"]["confirmed"] == 1
    assert stages["transfer"]["state"] == "done" and stages["first_check"]["state"] == "done"
    assert (stages["second_check"]["state"], stages["second_check"]["progress"]) == ("now", "1 of 3")
    assert (stages["handover"]["state"], stages["handover"]["progress"]) == ("waiting", "1 of 3")
    assert stages["handover"]["completed_on"] is None

    [line] = _steps(client, h, order["order_id"])
    # This line has no laboratory record of its own, so its OPU is the step "now" on the staff's page; what matters is
    # that the checks and the handover are not finished.
    assert line["second_check"]["state"] == "waiting" and "the order: 1 of 3 confirmed" in line["second_check"]["detail"]
    assert line["handover"]["state"] == "waiting" and "the order: 1 of 3 handed over" in line["handover"]["detail"]


def test_a_line_whose_work_gave_no_pregnancy_does_not_end_an_order_still_short(client, auth_headers, db_session,
                                                                               admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=2)
    line_id = _only_line(order)
    _link(client, h, line_id, _transfer(db_session, admin_org_id, (30, "Open")).transfer_id)

    _, stages = _track(client, order["tracking_code"])
    assert stages["second_check"]["state"] == "now" and stages["second_check"]["note"] is None
    assert stages["handover"]["state"] == "waiting" and stages["handover"]["progress"] == "0 of 2"
    [line] = _steps(client, h, order["order_id"])
    assert line["second_check"]["detail"] == "The order: 0 of 2 confirmed"


def test_an_order_reaching_its_number_is_finished_as_before(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=1)
    line_id = _only_line(order)
    confirmed = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    _link(client, h, line_id, confirmed.transfer_id)
    assert _hand_over(client, h, order["order_id"], [confirmed.transfer_id])["status"] == "Completed"
    _, stages = _track(client, order["tracking_code"])
    assert stages["second_check"]["state"] == "done" and stages["handover"]["state"] == "done"
    assert stages["handover"]["progress"] == "1 of 1"


def test_an_order_not_started_shows_nothing_under_way(client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=2)
    body, stages = _track(client, order["tracking_code"])
    assert body["status"] == "Received"
    assert stages["order"]["state"] == "done"
    assert all(s["state"] == "waiting" for key, s in stages.items() if key != "order")


def test_the_order_lists_its_embryos_and_its_history_names_freezing_and_thaw(
        client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, pregnancies_ordered=2)
    line_id = _only_line(order)
    frozen = Embryo(organization_id=admin_org_id, order_line_id=line_id, status="Frozen", fresh_or_frozen="Frozen",
                    origin="Brought in", stage=7, grade=1, freezing_date=DAY0 - timedelta(days=20))
    thawed = Embryo(organization_id=admin_org_id, order_line_id=line_id, status="Thawed", fresh_or_frozen="Frozen",
                    origin="Brought in", stage=7, grade=1, freezing_date=DAY0 - timedelta(days=20))
    gone = Embryo(organization_id=admin_org_id, order_line_id=line_id, status="Discarded", origin="Brought in",
                  discarded_reason="Degenerated")
    elsewhere = Embryo(organization_id=admin_org_id, status="Frozen", fresh_or_frozen="Frozen", origin="Brought in")
    db_session.add_all([frozen, thawed, gone, elsewhere])
    db_session.flush()
    db_session.add(EmbryoThaw(organization_id=admin_org_id, embryo_id=thawed.embryo_id, survived=True,
                              thawed_at=datetime.combine(DAY0, datetime.min.time(), tzinfo=timezone.utc)
                              + timedelta(hours=12)))
    moved = _transfer(db_session, admin_org_id, embryo_id=thawed.embryo_id)
    _link(client, h, line_id, moved.transfer_id)

    detail = client.get(f"/orders/{order['order_id']}", headers=h).json()
    rows = {e["embryo_id"]: e for e in detail["embryos"]}
    assert set(rows) == {frozen.embryo_id, thawed.embryo_id, gone.embryo_id}  # not another order's or the bank's
    assert rows[frozen.embryo_id]["status"] == "Frozen" and rows[frozen.embryo_id]["code"] == frozen.code
    assert rows[thawed.embryo_id]["thawed_on"] == DAY0.isoformat() and rows[thawed.embryo_id]["thaw_survived"] is True
    assert rows[thawed.embryo_id]["transfer_label"] == f"ET {moved.et_number}"
    assert rows[gone.embryo_id]["discarded_reason"] == "Degenerated"

    events = client.get(f"/orders/{order['order_id']}/history", headers=h).json()["events"]
    whats = [e["what"] for e in events]
    assert "2 embryos frozen" in whats
    assert f"{thawed.code} thawed" in whats
