"""Regression: Matching answers quickly with the same answer, the results page opens on the checks due, and the orders
list says what each order waits for (the end-to-end review of 20 December 2026, items 10, 14 and 19; DEC-203).
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.models.calving_record import CalvingRecord
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.insemination_calving import InseminationCalving
from app.models.pregnancy_check import PregnancyCheck
from app.models.recipient import Recipient
from app.services import matching, order_progress
from app.services.recipient_availability import recipient_availability, refusals_for

from ..et_numbers import next_et_number
from .test_dec_202 import _batch, _cow, _running, _staff, ago
from .test_matching import Model
from .test_order_progress import _client, _order

TODAY = date.today()


@pytest.fixture
def queries(db_session):
    """Counts the statements a block sends."""
    class Count:
        n = 0

        def __enter__(self):
            self.n = 0
            event.listen(db_session.get_bind(), "before_cursor_execute", self._one)
            return self

        def __exit__(self, *_):
            event.remove(db_session.get_bind(), "before_cursor_execute", self._one)

        def _one(self, *_args):
            self.n += 1
    return Count()


def _transfer(db, org, cow, days, **fields):
    t = ETTransfer(organization_id=org, recipient_id=cow.recipient_id, et_number=next_et_number(), et_date=ago(days), **fields)
    db.add(t)
    db.flush()
    return t


def _cycle(db, org, days, cow=None, tag=None, checks=(), **fields):
    c = InseminationCycle(organization_id=org, animal_tag=tag or cow.tag_id, recipient_id=cow.recipient_id if cow else None,
                          decision="Inseminated", insemination_date=ago(days), **fields)
    db.add(c)
    db.flush()
    db.add_all([InseminationCheck(organization_id=org, cycle_id=c.cycle_id, check_date=ago(d), result=r) for d, r in checks])
    db.flush()
    return c


def _herd(db, org):
    """One cow for each reason a recipient may or may not be given an embryo."""
    cows = {name: _cow(db, org) for name in (
        "free", "awaiting", "pregnant", "pregnant long ago", "open", "open by check", "lost by check", "calved", "not followed", "older then open",
        "died", "inseminated", "inseminated by tag", "insemination open", "insemination pregnant", "insemination calved", "both")}
    _transfer(db, org, cows["awaiting"], 10)
    _transfer(db, org, cows["pregnant"], 60, pc1_result="Pregnant", pc1_date=ago(30))
    _transfer(db, org, cows["pregnant long ago"], 400, pc1_result="Pregnant", pc1_date=ago(370))
    _transfer(db, org, cows["open"], 60, pc1_result="Open", pc1_date=ago(30))
    for name, result in (("open by check", "Open"), ("lost by check", "Lost")):
        t = _transfer(db, org, cows[name], 80, pc1_result="Pregnant")
        db.add_all([PregnancyCheck(organization_id=org, transfer_id=t.transfer_id, check_date=ago(d), result=r)
                    for d, r in ((50, "Pregnant"), (20, result))])
    calved = _transfer(db, org, cows["calved"], 290, pc1_result="Pregnant")
    db.add(CalvingRecord(organization_id=org, transfer_id=calved.transfer_id, outcome="Live Birth", calving_date=ago(5)))
    _transfer(db, org, cows["not followed"], 50, follow_up_lost_on=ago(5), follow_up_lost_reason="Sold")
    _transfer(db, org, cows["older then open"], 200, pc1_result="Pregnant")
    _transfer(db, org, cows["older then open"], 90, pc1_result="Open")
    cows["died"].status, cows["died"].status_date, cows["died"].status_reason = "Died", ago(3), "found dead"
    _cycle(db, org, 20, cows["inseminated"])
    _cycle(db, org, 20, tag=cows["inseminated by tag"].tag_id)
    _cycle(db, org, 50, cows["insemination open"], checks=((10, "Open"),))
    _cycle(db, org, 90, cows["insemination pregnant"], checks=((50, "Open"), (20, "Pregnant")))
    done = _cycle(db, org, 290, cows["insemination calved"], checks=((200, "Pregnant"),))
    db.add(InseminationCalving(organization_id=org, cycle_id=done.cycle_id, outcome="Live Birth", calving_date=ago(4)))
    # Her record's insemination was open; a later one, written with her tag only, holds her.
    _cycle(db, org, 90, cows["both"], checks=((50, "Open"),))
    _cycle(db, org, 15, tag=cows["both"].tag_id)
    db.flush()
    db.expire_all()
    return cows


def test_the_whole_herd_is_refused_exactly_as_each_cow_is(client, db_session, admin_org_id, queries):
    cows = _herd(db_session, admin_org_id)
    everyone = db_session.query(Recipient).filter(Recipient.organization_id == admin_org_id).all()
    for day in (TODAY, ago(25), ago(100), TODAY + timedelta(days=40)):
        one_by_one = {r.recipient_id: recipient_availability(db_session, r.recipient_id, admin_org_id, day)[0] for r in everyone}
        assert refusals_for(db_session, everyone, admin_org_id, day) == {i: why for i, why in one_by_one.items() if why}, day
    held = {name for name, cow in cows.items() if cow.recipient_id in refusals_for(db_session, everyone, admin_org_id, TODAY)}
    assert held == {"awaiting", "pregnant", "died", "inseminated", "inseminated by tag", "insemination pregnant", "both"}


def test_a_larger_herd_takes_no_more_queries(client, db_session, admin_org_id, queries):
    _herd(db_session, admin_org_id)
    with queries as few:
        matching.pool(db_session, admin_org_id, TODAY)
    before = few.n
    _herd(db_session, admin_org_id)
    with queries as more:
        matching.pool(db_session, admin_org_id, TODAY)
    assert more.n == before and before < 20, (before, more.n)


def test_only_the_shortlist_is_explained(client, auth_headers, db_session, admin_org_id, monkeypatch):
    asked = []

    class Counting(Model):
        def predict(self, features, explain=True):
            asked.append(explain)
            return super().predict(features, explain)
    monkeypatch.setattr(matching, "serving_model", Counting)
    embryo = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable",
                                                                  "fresh_or_frozen": "Fresh"}).json()["embryo_id"]
    ids = [_cow(db_session, admin_org_id).recipient_id for _ in range(5)]
    for n, i in enumerate(ids):
        body = {"evaluation_date": str(TODAY), "cl_diameter_mm": 15 + n, "cl_side": "Left", "body_condition_score": 3, "cl_present": True, "eligibility": "Acceptable"}
        assert client.post(f"/vet/recipients/{i}/evaluations", headers=auth_headers, json=body).status_code == 201
    made = client.post("/matching/recommendations", headers=auth_headers,
                       json={"embryo_id": embryo, "planned_for": str(TODAY), "recipient_ids": ids, "shortlist": 2})
    assert made.status_code == 201, made.text
    got = made.json()["ranked"]
    assert [r["evidence"]["evaluation"]["cl_mm"] for r in got] == [19, 18] and all(r["reasons"] for r in got)
    assert (asked.count(False), asked.count(True)) == (5, 2)


def test_the_results_page_marks_the_checks_the_worklist_lists(client, db_session, admin_org_id):
    vet, _ = _staff(client, db_session, admin_org_id, "veterinarian")
    made = {name: _transfer(db_session, admin_org_id, _cow(db_session, admin_org_id), days, **fields) for name, days, fields in (
        ("early", 10, {}), ("first", 30, {}), ("late", 70, {}), ("second", 70, {"pc1_result": "Pregnant", "pc1_date": ago(40)}),
        ("recheck", 60, {"pc1_result": "Recheck", "pc1_date": ago(30)}), ("open", 60, {"pc1_result": "Open", "pc1_date": ago(30)}))}
    rows = {r["transfer_id"]: r for r in client.get("/vet/results", headers=vet).json()}
    marked = {name: (rows[t.transfer_id]["due"], rows[t.transfer_id]["due_state"]) for name, t in made.items()}
    assert marked == {"early": (None, None), "first": ("first", "due"), "late": ("first", "overdue"), "second": ("second", "to schedule"),
                      "recheck": ("recheck", "overdue"), "open": (None, None)}
    listed = {c["transfer_id"]: c["kind"] for c in client.get("/vet/worklist", headers=vet).json()["checks"]}
    assert {i: r["due"] for i, r in rows.items() if r["due"]} == listed


def _next(client, h, order_id):
    rows = client.get("/orders/", headers=h, params={"page_size": 100}).json()["items"]
    return next(r for r in rows if r["order_id"] == order_id)["next_step"]


def test_the_orders_list_names_the_next_step_and_the_days_late(client, auth_headers, db_session, admin_org_id):
    h, db, org = auth_headers, db_session, admin_org_id
    # Made today: to start, by the administrators.
    fresh = _order(client, h, _client(db, org).client_id, pregnancies_ordered=1)["order_id"]
    assert (_next(client, h, fresh)["title"], _next(client, h, fresh)["who"]) == ("Order to start", "Administrators")
    # An IVF eleven days ago with no embryo recorded and no recipient evaluated: the older of the two steps comes first,
    # the other is counted.
    late, line = _running(client, h, db, org)
    _batch(db, org, line, 11)
    step = _next(client, h, late)
    assert (step["who"], step["state"], step["days_late"], step["due_on"]) == ("Veterinarians", "overdue", 11, str(ago(11)))
    assert step["title"] == "1 recipient to prepare" and step["others"] == 1
    # A transfer ten days ago: nothing is due yet, and its first check is named with the day it may be done from.
    waits, line = _running(client, h, db, org)
    _transfer(db, org, _cow(db, org), 10, order_line_id=line)
    assert _next(client, h, waits) == {"title": "First check (PC1) to come", "who": "Veterinarians", "state": "upcoming",
                                       "due_on": str(TODAY + timedelta(days=15)), "days_late": None, "others": 0}
    # One never checked for 70 days: ten days past the check's window.
    unchecked, line = _running(client, h, db, org)
    _transfer(db, org, _cow(db, org), 70, order_line_id=line)
    assert (_next(client, h, unchecked)["title"], _next(client, h, unchecked)["days_late"]) == ("First check (PC1) to record", 10)
    # An insemination order's check follows the inseminations' own days: due from 30, late after 45.
    cycle_order, line = _running(client, h, db, org)
    _cycle(db, org, 50, _cow(db, org), order_line_id=line)
    assert (_next(client, h, cycle_order)["title"], _next(client, h, cycle_order)["days_late"]) == ("Insemination's check to record", 5)


def test_the_orders_progress_is_the_same_read_together_or_alone(client, auth_headers, db_session, admin_org_id, queries):
    h, db, org = auth_headers, db_session, admin_org_id
    from app.models.client_order import ClientOrder
    ids = []
    for days, fields in ((70, {"pc1_result": "Pregnant", "pc1_date": ago(40)}), (70, {"pc1_result": "Open"}), (10, {})):
        order_id, line = _running(client, h, db, org)
        _batch(db, org, line, 8, statuses=("Frozen", "Transferable"))
        _transfer(db, org, _cow(db, org), days, order_line_id=line, **fields)
        ids.append(order_id)
    db.expire_all()
    orders = db.query(ClientOrder).filter(ClientOrder.order_id.in_(ids)).all()
    with queries as together:
        read = order_progress.progress_of(db, orders, org)
    assert read == {o.order_id: order_progress.progress(db, o, org) for o in orders}
    assert all(len(p["embryos_in_storage"]) == 1 and p["linked"] == 1 for p in read.values()) and together.n <= 8, together.n
