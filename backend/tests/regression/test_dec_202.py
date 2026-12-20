"""Regression: an order that leaves its usual route still tells the person who can act (the end-to-end review of 20
December 2026, its High items; DEC-202; SRS FR2.56, FR4.12, FR4.13, CI-9).

1. An embryo planned for a recipient is on its way: the order is not short by it, and the plan is the veterinarians' step.
2. An insemination order that falls short asks for another insemination, never an OPU.
3. Embryos left In Culture are the laboratory's to assess from day 7.
4. Fresh embryos beyond what the order needs are the laboratory's to freeze by day 9, not the veterinarians' to transfer.
5. A fresh embryo past day 9 is transferred only when the person confirms it.
6. Recipients are asked for while the embryos are still being made.
7. An order not started, and a message not answered, are named again.
8. Work of a person whose account was closed is the team's.
"""
from datetime import date, datetime, timedelta, timezone

from app.models.client_order import ClientOrder
from app.models.embryo import Embryo
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.recipient import Recipient

from ..et_numbers import next_et_number
from .test_order_follow_up import _bell, _post
from .test_order_progress import _client, _line, _order
from .two_organizations import add_user, headers, login

TODAY = date.today()


def ago(days):
    return TODAY - timedelta(days=days)


def _running(client, h, db, org, **fields):
    """An order begun in the system, with one line: (order id, line id)."""
    farm = _client(db, org)
    order = _order(client, h, farm.client_id, **{"pregnancies_ordered": 1, "storage_months": 6, **fields})
    line = _line(client, h, order["order_id"])["lines"][0]["line_id"]
    record = db.get(ClientOrder, order["order_id"])
    record.status, record.started_at = "In progress", datetime.now(timezone.utc).replace(tzinfo=None)
    db.flush()
    return order["order_id"], line


def _batch(db, org, line, ivf_days_ago, statuses=()):
    opu = OPUSession(organization_id=org, opu_date=ago(ivf_days_ago + 1), order_line_id=line, oocytes_recovered=9)
    db.add(opu)
    db.flush()
    batch = IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=ago(ivf_days_ago), order_line_id=line, oocytes_used=8)
    db.add(batch)
    db.flush()
    embryos = [Embryo(organization_id=org, origin="IVF", ivf_batch_id=batch.ivf_batch_id, opu_id=opu.opu_id, status=s,
                      fresh_or_frozen="Fresh", order_line_id=line) for s in statuses]
    db.add_all(embryos)
    db.flush()
    return batch, embryos


def _cow(db, org, **fields):
    cow = Recipient(organization_id=org, tag_id=f"R202-{next_et_number()}", **fields)
    db.add(cow)
    db.flush()
    return cow


def _steps(client, h, order_id, kind=None):
    rows = client.get("/vet/worklist", headers=h).json()["order_steps"]
    return [r for r in rows if r["order_id"] == order_id and kind in (None, r["step"])]


def _shortfall(client, h, order_id):
    return client.get(f"/orders/{order_id}", headers=h).json()["follow_up"]["shortfall"]


def _staff(client, db, org, role):
    user = add_user(db, org, f"w202_{role}_{next_et_number()}", role)
    return headers(login(client, user.username)), user


def test_1_a_planned_embryo_is_on_its_way_and_the_veterinarians_step(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    vet, _ = _staff(client, db_session, org, "veterinarian")
    oid, line = _running(client, h, db_session, org)
    _, (embryo,) = _batch(db_session, org, line, 7, ["Transferable"])
    cow = _cow(db_session, org)
    planned_on = TODAY + timedelta(days=1)
    plan = _post(client, vet, "/vet/planned-transfers", {"embryo_id": embryo.embryo_id, "recipient_id": cow.recipient_id,
                                                         "planned_date": planned_on.isoformat()}, 201)
    assert _shortfall(client, h, oid) is None and not _steps(client, h, oid, "shortfall")  # it asked for another OPU
    (step,) = _steps(client, vet, oid, "planned")
    assert (step["team"], step["due_on"], step["state"], step["link"]) == (
        "Veterinarians", planned_on.isoformat(), "upcoming",
        f"/transfers/new?embryo={embryo.embryo_id}&recipient={cow.recipient_id}")
    assert cow.tag_id in step["detail"] and any(a["key"] == step["key"] for a in _bell(client, vet))
    assert _post(client, h, f"/orders/{oid}/shortfall", {"plan": "Another OPU", "opu_on": planned_on.isoformat()}, 409)

    # The plan cancelled and its embryo discarded: now the order is short.
    _post(client, vet, f"/vet/planned-transfers/{plan['planned_id']}/cancel",
          {"reason": "Not well", "embryo_fate": "Discarded"})
    assert _shortfall(client, h, oid)["needs_choice"] and not _steps(client, vet, oid, "planned")


def test_2_an_insemination_order_asks_for_another_insemination_never_an_opu(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    vet, _ = _staff(client, db_session, org, "veterinarian")
    farm = _client(db_session, org)
    order = _order(client, h, farm.client_id, pregnancies_ordered=2, purpose="Insemination", order_date=ago(40).isoformat())
    oid = order["order_id"]
    line = client.get(f"/orders/{oid}", headers=h).json()["lines"][0]["line_id"]
    _post(client, h, f"/orders/{oid}/start", {"planned_start_on": ago(30).isoformat()}, version=order["version"])

    def inseminate(days):
        made = _post(client, vet, "/inseminations/", {"recipient_id": _cow(db_session, org).recipient_id, "decision": "Inseminated",
                                                      "insemination_date": ago(days).isoformat(), "order_line_id": line}, 201)
        return made["cycle_id"]

    first = inseminate(30)
    sf = _shortfall(client, h, oid)
    assert (sf["short"], sf["plan"], sf["needs_choice"]) == (1, "Another insemination", False)
    assert not _steps(client, h, oid, "shortfall")
    (step,) = _steps(client, vet, oid, "inseminate")
    assert (step["title"], step["team"], step["state"]) == ("Another cow to inseminate", "Veterinarians", "overdue")
    assert step["link"].startswith(f"/insemination?new=1&order={oid}&line={line}&day=")
    for body in ({"plan": "Another OPU", "opu_on": TODAY.isoformat()}, {"plan": "Frozen embryos"}):
        assert "for insemination" in _post(client, h, f"/orders/{oid}/shortfall", body, 409)["detail"]

    inseminate(29)
    assert _shortfall(client, h, oid) is None and not _steps(client, vet, oid, "inseminate")
    _post(client, vet, f"/inseminations/{first}/checks", {"check_date": TODAY.isoformat(), "result": "Open"}, 201)
    (step,) = _steps(client, vet, oid, "inseminate")  # one found not pregnant: asked for again, from that day
    assert (step["state"], step["due_on"]) == ("due", TODAY.isoformat())


def test_3_embryos_left_in_culture_are_the_laboratorys_to_assess(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    lab, _ = _staff(client, db_session, org, "embryologist")
    for days, state in ((4, "upcoming"), (7, "due"), (9, "due"), (10, "overdue"), (29, "overdue")):
        oid, line = _running(client, h, db_session, org)
        _, embryos = _batch(db_session, org, line, days, ["In Culture", "In Culture"])
        (step,) = _steps(client, lab, oid, "culture")
        assert (step["title"], step["team"], step["state"]) == ("2 embryos in culture to assess", "Laboratory", state), days
        assert step["link"] == f"/embryos/{embryos[0].embryo_id}"
    assert any(a["key"] == step["key"] for a in _bell(client, lab))
    assert any(a["key"] == step["key"] for a in _bell(client, h))  # overdue: the administrators hear too
    for e in embryos:
        answer = client.patch(f"/lab/embryos/{e.embryo_id}/status", headers=lab,
                              json={"status": "Discarded", "discarded_reason": "Degenerated"})
        assert answer.status_code == 200, answer.text
    assert not _steps(client, lab, oid, "culture") and _shortfall(client, h, oid)["needs_choice"]


def test_4_spare_fresh_embryos_are_frozen_in_time_and_not_asked_of_the_veterinarians(client, auth_headers, db_session,
                                                                                     admin_org_id):
    h, org = auth_headers, admin_org_id
    lab, _ = _staff(client, db_session, org, "embryologist")
    vet, _ = _staff(client, db_session, org, "veterinarian")
    oid, line = _running(client, h, db_session, org)
    _, embryos = _batch(db_session, org, line, 7, ["Transferable"] * 3)

    (spare,) = _steps(client, lab, oid, "freeze")
    assert (spare["title"], spare["team"], spare["state"]) == ("2 spare embryos to freeze", "Laboratory", "due")
    assert "3 ready" in spare["detail"] and "(day 9)" in spare["detail"]
    (move,) = _steps(client, vet, oid, "transfer")
    assert "needs 1 more" in move["detail"]

    # One is transferred: the veterinarians are asked for no more; the rest are frozen and the step is gone.
    _post(client, vet, "/transfers/", {"et_date": TODAY.isoformat(), "embryo_id": embryos[0].embryo_id,
                                       "recipient_id": _cow(db_session, org).recipient_id}, 201)
    assert not _steps(client, vet, oid, "transfer") and len(_steps(client, lab, oid, "freeze")) == 1
    for e in embryos[1:]:
        _post(client, lab, f"/embryos/{e.embryo_id}/freeze", {"freezing_date": TODAY.isoformat()})
    assert not _steps(client, lab, oid)

    # On day 9, the last day, it is overdue and the administrators hear; after it, an embryo can only be discarded.
    for days, title, state in ((9, "1 spare embryo to freeze", "overdue"), (12, "1 spare embryo to discard", "overdue")):
        oid, line = _running(client, h, db_session, org)
        _batch(db_session, org, line, days, ["Transferable"] * 2)
        (spare,) = _steps(client, lab, oid, "freeze")
        assert (spare["title"], spare["state"]) == (title, state)
        assert any(a["key"] == spare["key"] for a in _bell(client, h))
    # Two batches: the one still in time is frozen first, by its own day. A thawed embryo stays the veterinarians'.
    oid, line = _running(client, h, db_session, org)
    _batch(db_session, org, line, 12, ["Transferable"])
    _batch(db_session, org, line, 7, ["Transferable"])
    assert _steps(client, lab, oid, "freeze")[0]["title"] == "1 spare embryo to freeze"
    oid, line = _running(client, h, db_session, org)
    _, (done, thawed) = _batch(db_session, org, line, 7, ["Transferable", "Thawed"])
    _post(client, vet, "/transfers/", {"et_date": TODAY.isoformat(), "embryo_id": done.embryo_id,
                                       "recipient_id": _cow(db_session, org).recipient_id}, 201)
    assert _steps(client, vet, oid, "transfer")[0]["link"] == f"/transfers/new?embryo={thawed.embryo_id}"
    # An order without storage freezes nothing.
    oid, line = _running(client, h, db_session, org, storage_months=0)
    _batch(db_session, org, line, 7, ["Transferable"] * 2)
    assert not _steps(client, lab, oid, "freeze") and _steps(client, vet, oid, "transfer")


def test_5_a_fresh_embryo_past_day_9_is_transferred_only_when_confirmed(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    _, line = _running(client, h, db_session, org)
    _, (old, young) = _batch(db_session, org, line, 45, ["Transferable"] * 2)
    body = {"et_date": TODAY.isoformat(), "embryo_id": old.embryo_id, "recipient_id": _cow(db_session, org).recipient_id}
    asked = _post(client, h, "/transfers/", body, 409)["detail"]
    assert asked["code"] == "old_fresh_embryo" and "45 days old" in asked["message"]
    saved = _post(client, h, "/transfers/", body, 201, confirm_old_embryo=True)
    assert any("day 45 after its IVF" in w for w in saved["field_warnings"])
    # An edit that leaves the embryo and the day is not asked again; one that changes the day is.
    url = f"/transfers/{saved['transfer_id']}"
    assert client.put(url, headers=h, json={"notes": "Seen"}).status_code == 200
    moved = client.put(url, headers=h, params={"reason": "Wrong day"}, json={"et_date": ago(1).isoformat()})
    assert moved.status_code == 409 and moved.json()["detail"]["code"] == "old_fresh_embryo"
    # By day 9, nothing is asked; nor of an embryo that was frozen.
    body = {"embryo_id": young.embryo_id, "recipient_id": _cow(db_session, org).recipient_id}
    assert "field_warnings" in _post(client, h, "/transfers/", {**body, "et_date": ago(36).isoformat()}, 201)


def test_6_recipients_are_asked_for_while_the_embryos_are_being_made(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    vet, _ = _staff(client, db_session, org, "veterinarian")
    oid, line = _running(client, h, db_session, org, pregnancies_ordered=2)
    opu = OPUSession(organization_id=org, opu_date=TODAY, order_line_id=line, oocytes_recovered=9)
    db_session.add(opu)
    db_session.flush()
    (step,) = _steps(client, vet, oid, "recipients")  # from the OPU on, a week before the embryos
    assert (step["title"], step["team"], step["state"], step["link"]) == (
        "2 recipients to prepare", "Veterinarians", "due", f"/matching?order={oid}")

    def evaluate(eligibility):
        cow = _cow(db_session, org)
        _post(client, vet, f"/vet/recipients/{cow.recipient_id}/evaluations",
              {"evaluation_date": TODAY.isoformat(), "eligibility": eligibility, "order_line_id": line}, 201)

    evaluate("Acceptable")
    evaluate("Not Recommended")  # does not count
    assert _steps(client, vet, oid, "recipients")[0]["title"] == "1 recipient to prepare"
    evaluate("Excellent")
    assert not _steps(client, vet, oid, "recipients")

    # The day before the transfer is expected it is overdue; a round with no usable oocyte asks for none.
    late, line = _running(client, h, db_session, org)
    _batch(db_session, org, line, 6)
    assert _steps(client, vet, late, "recipients")[0]["state"] == "overdue"
    none, line = _running(client, h, db_session, org)
    db_session.add(OPUSession(organization_id=org, opu_date=TODAY, order_line_id=line, oocytes_recovered=0))
    db_session.flush()
    assert not _steps(client, vet, none, "recipients")
    # Ready embryos: the transfer itself is asked for.
    ready, line = _running(client, h, db_session, org)
    _batch(db_session, org, line, 7, ["Transferable"])
    assert [s["step"] for s in _steps(client, vet, ready)] == ["transfer"]


def test_7_an_order_not_started_and_a_message_not_answered_are_named_again(client, auth_headers, db_session, admin_org_id):
    from app.models.public_inquiry import PublicInquiry

    h, org = auth_headers, admin_org_id
    farm = _client(db_session, org)
    oid = _order(client, h, farm.client_id)["order_id"]
    assert not _steps(client, h, oid)  # made today
    record = db_session.get(ClientOrder, oid)
    record.created_at = datetime.combine(ago(5), datetime.min.time())
    db_session.flush()
    (step,) = _steps(client, h, oid)
    assert (step["step"], step["team"], step["state"], step["due_on"]) == (
        "not_started", "Administrators", "overdue", ago(4).isoformat())
    assert any(a["key"] == f"not_started:{oid}" for a in _bell(client, h))
    record.source_reference = "Orders sheet, row 4"  # an imported order is not named
    db_session.flush()
    assert not _steps(client, h, oid)

    def late(who=h):
        return client.get("/notifications/orders", headers=who).json()["late_messages"]

    assert late() is None
    old = datetime.now(timezone.utc) - timedelta(days=3)
    lead = PublicInquiry(organization_id=org, name="V", email="v@example.com", phone="+920000000", message="Hello",
                         farm="F", created_at=old)
    db_session.add(lead)
    db_session.flush()
    assert late() == {"count": 1, "days": 3}
    lead.status, lead.handled_at = "Contacted", old  # contacted three days ago: there is still time
    db_session.flush()
    assert late() is None
    lead.handled_at = old - timedelta(days=6)
    db_session.flush()
    assert late() == {"count": 1, "days": 9}
    assert late(_staff(client, db_session, org, "veterinarian")[0]) is None


def test_8_the_work_of_a_closed_account_is_the_teams(client, auth_headers, db_session, admin_org_id):
    h, org = auth_headers, admin_org_id
    vet, gone = _staff(client, db_session, org, "veterinarian")
    other, _ = _staff(client, db_session, org, "veterinarian")
    farm = _client(db_session, org)
    made = _order(client, h, farm.client_id, purpose="Embryo transfer")
    _post(client, h, f"/orders/{made['order_id']}/start", {"planned_start_on": (TODAY + timedelta(days=2)).isoformat(),
                                                           "assigned_to_id": gone.user_id}, version=made["version"])
    oid, line = _running(client, h, db_session, org)
    db_session.get(ClientOrder, oid).assigned_to_id = gone.user_id
    _batch(db_session, org, line, 7, ["Transferable"])

    def rung(who):
        return {a["order_id"]: a["why"] for a in _bell(client, who) if a["order_id"] in (oid, made["order_id"])}

    assert rung(vet) == {oid: "for you", made["order_id"]: "for you"} and rung(other) == {}
    closed = client.put(f"/admin/users/{gone.user_id}", headers=h, json={"active": False})
    assert closed.status_code == 200, closed.text
    assert rung(other) == {oid: "for the veterinarians", made["order_id"]: "for anyone on the team"}
