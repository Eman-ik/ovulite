"""Regression: an order's follow-up (owner, 10 December 2026; DEC-176, phase 4 part 2).

A shortfall (the running work cannot give the pregnancies ordered) asks the administrators how it is made up: the
order's frozen embryos (the veterinarians thaw and transfer them) or another OPU (the team records it). On an order
without storage, the fresh embryos left after the transfer are for the laboratory to discard in one step and for the
administrators to tell the client, with the message ready. An order's frozen embryos whose storage ends within 30 days
are the laboratory's, and the administrators' too once it has ended. The history and the client report say so.
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.services import client_report

from ..et_numbers import next_et_number
from .test_order_progress import _client, _line, _link, _order, _transfer
from .two_organizations import add_user, headers, login

TODAY = date.today()


def _steps(client, h, kind=None):
    rows = client.get("/vet/worklist", headers=h).json().get("order_steps", [])
    return [r for r in rows if kind is None or r["step"] == kind]


def _bell(client, h):
    return client.get("/notifications/orders", headers=h).json()["alerts"]


def _frozen(db_session, org, line_id, ends=None):
    embryo = Embryo(organization_id=org, origin="Brought in", status="Frozen", fresh_or_frozen="Frozen",
                    order_line_id=line_id, freezing_date=TODAY - timedelta(days=200), storage_end_date=ends)
    db_session.add(embryo)
    db_session.flush()
    return embryo


def _post(client, h, url, body=None, expected=200, **params):
    response = client.post(url, json=body, headers=h, params=params)
    assert response.status_code == expected, response.text
    return response.json()


def test_a_shortfall_asks_the_administrators_and_its_remedy_goes_to_the_team(client, auth_headers, db_session,
                                                                             admin_org_id):
    add_user(db_session, admin_org_id, "short_vet", "veterinarian")
    add_user(db_session, admin_org_id, "short_lab", "embryologist")
    vet, lab = headers(login(client, "short_vet")), headers(login(client, "short_lab"))
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=2)
    oid = order["order_id"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")).transfer_id)
    detail = _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id, (30, "Open")).transfer_id)
    sf = detail["follow_up"]["shortfall"]
    assert (sf["short"], sf["on_the_way"], sf["frozen"], sf["needs_choice"]) == (1, 1, 0, True)

    # The administrators are asked; the veterinarians are not.
    step = next(s for s in _steps(client, auth_headers, "shortfall") if s["order_id"] == oid)
    assert (step["title"], step["team"]) == ("Order short by 1", "Administrators")
    assert any(a["key"] == f"shortfall:{oid}" for a in _bell(client, auth_headers))
    assert not [s for s in _steps(client, vet, "shortfall") if s["order_id"] == oid]

    # Frozen embryos only when the order has some; only administrators choose.
    url = f"/orders/{oid}/shortfall"
    assert "no frozen embryos in the bank" in _post(client, auth_headers, url, {"plan": "Frozen embryos"}, 409,
                                                    version=detail["version"])["detail"]
    _post(client, vet, url, {"plan": "Frozen embryos"}, 403)
    frozen = _frozen(db_session, admin_org_id, line_id)
    detail = _post(client, auth_headers, url, {"plan": "Frozen embryos"}, version=detail["version"])
    assert detail["follow_up"]["shortfall"]["plan"] == "Frozen embryos"
    assert not [s for s in _steps(client, auth_headers, "shortfall") if s["order_id"] == oid]
    thaw = next(s for s in _steps(client, vet, "frozen") if s["order_id"] == oid)
    assert (thaw["title"], thaw["team"], thaw["link"]) == (
        "Thaw and transfer 1 frozen embryo", "Veterinarians", f"/embryos/bank?embryo={frozen.embryo_id}")
    assert any(a["key"] == f"frozen:{oid}" for a in _bell(client, vet))

    # Another OPU: a day is needed; the team is asked until an OPU serving the order is recorded on or after the choice.
    assert _post(client, auth_headers, url, {"plan": "Another OPU"}, 422, version=detail["version"])
    detail = _post(client, auth_headers, url, {"plan": "Another OPU", "opu_on": (TODAY + timedelta(days=3)).isoformat()},
                   version=detail["version"])
    opu = next(s for s in _steps(client, lab, "opu") if s["order_id"] == oid)
    assert (opu["team"], opu["title"]) == ("Team", "Another OPU to record")
    assert not [s for s in _steps(client, vet, "frozen") if s["order_id"] == oid]
    db_session.add(OPUSession(organization_id=admin_org_id, opu_date=TODAY, order_line_id=line_id))
    db_session.flush()
    assert not [s for s in _steps(client, lab, "opu") if s["order_id"] == oid]
    # The new OPU's work is in the laboratory: the shortfall waits for its embryos (the IVF step is the lab's now).
    assert client.get(f"/orders/{oid}", headers=auth_headers).json()["follow_up"]["shortfall"]["laboratory_busy"]
    assert not [s for s in _steps(client, auth_headers, "shortfall") if s["order_id"] == oid]
    assert [s for s in _steps(client, lab, "ivf") if s["order_id"] == oid]

    history = [e["what"] for e in client.get(f"/orders/{oid}/history", headers=auth_headers).json()["events"]]
    assert "Shortfall: the order's frozen embryos chosen" in history and "Shortfall: another OPU planned" in history


def test_the_clients_own_frozen_embryos_make_up_the_shortfall_too(client, auth_headers, db_session, admin_org_id):
    """The owner, 20 December (DEC-201): the order's page counted 2 embryos in storage and offered 0, because the
    client's embryos were held by no order."""
    add_user(db_session, admin_org_id, "own_vet", "veterinarian")
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=2)
    oid = order["order_id"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    other = _order(client, auth_headers, farm.client_id, pregnancies_ordered=5)
    other_line = _line(client, auth_headers, other["order_id"])["lines"][0]["line_id"]
    later, first = (_frozen(db_session, admin_org_id, None, ends=TODAY + timedelta(days=d)) for d in (300, 90))
    held = _frozen(db_session, admin_org_id, other_line)
    for embryo in (later, first, held):
        embryo.owner_client_id = farm.client_id
    db_session.flush()
    _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")).transfer_id)
    detail = _link(client, auth_headers, line_id, _transfer(db_session, admin_org_id, (30, "Open")).transfer_id)
    sf = detail["follow_up"]["shortfall"]
    assert (sf["short"], sf["frozen"], sf["client_frozen"]) == (1, 0, 2)  # not the one another order holds

    detail = _post(client, auth_headers, f"/orders/{oid}/shortfall", {"plan": "Frozen embryos"}, version=detail["version"])
    sf = detail["follow_up"]["shortfall"]
    assert (sf["plan"], sf["frozen"], sf["client_frozen"], sf["first_frozen_id"]) == (
        "Frozen embryos", 1, 1, first.embryo_id)  # only as many as it is short by, the first storage to end first
    db_session.expire_all()
    assert (first.order_line_id, later.order_line_id, held.order_line_id) == (line_id, None, other_line)
    vet = headers(login(client, "own_vet"))
    thaw = next(s for s in _steps(client, vet, "frozen") if s["order_id"] == oid)
    assert (thaw["title"], thaw["link"]) == ("Thaw and transfer 1 frozen embryo", f"/embryos/bank?embryo={first.embryo_id}")


def _leftover_order(client, h, db_session, org):
    """An order without storage: three fresh embryos of one IVF batch, one transferred two days ago."""
    farm = _client(db_session, org)
    db_session.get(type(farm), farm.client_id).contact_phone = "0300-1234567"
    order = _order(client, h, farm.client_id, pregnancies_ordered=1, storage_months=0)
    line_id = _line(client, h, order["order_id"])["lines"][0]["line_id"]
    opu = OPUSession(organization_id=org, opu_date=TODAY - timedelta(days=9), order_line_id=line_id)
    db_session.add(opu)
    db_session.flush()
    batch = IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=TODAY - timedelta(days=8), order_line_id=line_id)
    db_session.add(batch)
    db_session.flush()
    embryos = [Embryo(organization_id=org, origin="IVF", ivf_batch_id=batch.ivf_batch_id, status="Transferable",
                      fresh_or_frozen="Fresh", order_line_id=line_id) for _ in range(3)]
    db_session.add_all(embryos)
    db_session.flush()
    embryos[0].status = "Transferred"
    db_session.add(ETTransfer(organization_id=org, et_number=next_et_number(), et_date=TODAY - timedelta(days=2),
                              embryo_id=embryos[0].embryo_id, order_line_id=line_id, client_id=farm.client_id))
    db_session.flush()
    return order, embryos


def test_embryos_left_over_without_storage_are_discarded_and_the_client_told(client, auth_headers, db_session,
                                                                             admin_org_id):
    add_user(db_session, admin_org_id, "left_vet", "veterinarian")
    add_user(db_session, admin_org_id, "left_lab", "embryologist")
    vet, lab = headers(login(client, "left_vet")), headers(login(client, "left_lab"))
    order, embryos = _leftover_order(client, auth_headers, db_session, admin_org_id)
    oid = order["order_id"]
    left = [e.embryo_id for e in embryos[1:]]

    detail = client.get(f"/orders/{oid}", headers=auth_headers).json()
    leftover = detail["follow_up"]["leftover"]
    assert ([e["embryo_id"] for e in leftover["embryos"]], leftover["to_tell"]) == (left, 2)
    assert "we discard your remaining 2 embryos" in leftover["message"]
    assert leftover["client_phone"] == "0300-1234567"
    assert client.get(f"/orders/{oid}", headers=vet).json()["follow_up"]["leftover"]["client_phone"] is None

    # The laboratory is asked to discard them, the administrators to tell the client.
    assert next(s for s in _steps(client, lab, "discard") if s["order_id"] == oid)["title"] == "2 embryos to discard"
    assert next(s for s in _steps(client, auth_headers, "tell") if s["order_id"] == oid)["team"] == "Administrators"
    assert not [s for s in _steps(client, lab, "tell") if s["order_id"] == oid]

    # One step, by the laboratory (or an administrator), only the embryos the order showed.
    url = f"/orders/{oid}/leftover/discard"
    _post(client, vet, url, {"embryo_ids": left}, 403)
    assert "not one left over" in _post(client, lab, url, {"embryo_ids": [embryos[0].embryo_id]}, 409)["detail"]
    detail = _post(client, lab, url, {"embryo_ids": left})
    for e in embryos[1:]:
        db_session.refresh(e)
        assert (e.status, e.discarded_reason) == ("Discarded", f"Client: no storage, {order['code']}")
    assert detail["follow_up"]["leftover"]["embryos"] == [] and detail["follow_up"]["leftover"]["to_tell"] == 2
    assert not [s for s in _steps(client, lab, "discard") if s["order_id"] == oid]

    # Told: the administrators' step goes; telling again is refused.
    told = f"/orders/{oid}/leftover/told"
    words = {"way": "WhatsApp", "text": detail["follow_up"]["leftover"]["message"] + " Sorry for the short notice."}
    _post(client, lab, told, words, 403, version=detail["version"])
    _post(client, auth_headers, told, None, 422, version=detail["version"])  # how, and the words, are kept (DEC-187)
    _post(client, auth_headers, told, {"way": "Pigeon", "text": "Hello"}, 422, version=detail["version"])
    detail = _post(client, auth_headers, told, words, version=detail["version"])
    left = detail["follow_up"]["leftover"]
    assert (left["to_tell"], left["told_on"], left["told_way"], left["told_text"]) == (0, TODAY.isoformat(), "WhatsApp",
                                                                                       words["text"])
    assert not [s for s in _steps(client, auth_headers, "tell") if s["order_id"] == oid]
    assert _post(client, auth_headers, told, words, 409, version=detail["version"])
    vet_view = client.get(f"/orders/{oid}", headers=vet).json()["follow_up"]["leftover"]
    assert (vet_view["told_way"], vet_view["told_text"]) == ("WhatsApp", None)  # the words are the administrators'

    events = client.get(f"/orders/{oid}/history", headers=auth_headers).json()["events"]
    assert any(e["what"] == "2 embryos discarded" and e["detail"].startswith("Client: no storage") for e in events)
    said = next(e for e in events if e["what"] == "Client told: left-over embryos discarded")
    assert said["detail"] == f"WhatsApp: \u201c{words['text']}\u201d"
    vet_events = client.get(f"/orders/{oid}/history", headers=vet).json()["events"]
    assert next(e for e in vet_events if e["what"].startswith("Client told"))["detail"] == "WhatsApp"

    from app.models.user import User
    admin = db_session.query(User).filter_by(username="admin").first()
    report = client_report.build(db_session, admin, order_id=oid)
    assert len(report["discarded"]) == 2
    assert "Discarded without storage: Embryo" in client_report.as_csv(report)


def test_an_order_with_storage_keeps_its_embryos(client, auth_headers, db_session, admin_org_id):
    order, _ = _leftover_order(client, auth_headers, db_session, admin_org_id)
    db_session.get(ClientOrder, order["order_id"]).storage_months = 12
    db_session.flush()
    assert client.get(f"/orders/{order['order_id']}", headers=auth_headers).json()["follow_up"]["leftover"] is None
    assert not [s for s in _steps(client, auth_headers, "discard") if s["order_id"] == order["order_id"]]


def test_the_banks_storage_end_is_the_laboratorys_then_the_administrators(client, auth_headers, db_session,
                                                                          admin_org_id):
    add_user(db_session, admin_org_id, "bank_lab", "embryologist")
    lab = headers(login(client, "bank_lab"))
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    oid = order["order_id"]
    line_id = _line(client, auth_headers, oid)["lines"][0]["line_id"]
    embryo = _frozen(db_session, admin_org_id, line_id, ends=TODAY + timedelta(days=10))

    step = next(s for s in _steps(client, lab, "storage") if s["order_id"] == oid)
    assert (step["state"], step["team"], step["title"]) == ("due", "Laboratory", "Storage ends for 1 frozen embryo")
    assert any(a["order_id"] == oid and a["key"].startswith("storage:") for a in _bell(client, lab))
    assert not any(a["order_id"] == oid and a["key"].startswith("storage:") for a in _bell(client, auth_headers))

    embryo.storage_end_date = TODAY - timedelta(days=1)
    db_session.flush()
    overdue = next(a for a in _bell(client, auth_headers) if a["order_id"] == oid and a["key"].startswith("storage:"))
    assert overdue["state"] == "overdue" and overdue["title"] == "Storage ended for 1 frozen embryo"
    far = _frozen(db_session, admin_org_id, line_id, ends=TODAY + timedelta(days=200))
    assert all(far.embryo_id != int(s["link"].split("=")[1]) for s in _steps(client, lab, "storage"))

    # Another of the order's embryos ends in 10 days: its own step, never counted as ended with the first.
    _frozen(db_session, admin_org_id, line_id, ends=TODAY + timedelta(days=10))
    titles = sorted((s["title"], s["state"]) for s in _steps(client, lab, "storage") if s["order_id"] == oid)
    assert titles == [("Storage ended for 1 frozen embryo", "overdue"), ("Storage ends for 1 frozen embryo", "due")]


def test_the_client_report_lists_the_handovers(client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    line_id = _line(client, auth_headers, order["order_id"])["lines"][0]["line_id"]
    t = _transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant"))
    _link(client, auth_headers, line_id, t.transfer_id)
    _post(client, auth_headers, f"/orders/{order['order_id']}/deliveries",
          {"transfer_ids": [t.transfer_id], "delivered_on": TODAY.isoformat()}, 201)
    from app.models.user import User
    admin = db_session.query(User).filter_by(username="admin").first()
    report = client_report.build(db_session, admin, order_id=order["order_id"])
    assert [h["record"] for h in report["handovers"]] == [f"ET {t.et_number}"]
    assert f"Handed over: ET {t.et_number} of {order['code']} on {TODAY.isoformat()}" in client_report.as_csv(report)
    assert client_report.as_pdf(report)[:4] == b"%PDF"
