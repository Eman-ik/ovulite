"""Regression: the order's spine (owner, 10 December 2026; migration 061, DEC-172, phase 2 of the order-driven flow).

An order is numbered by the server (CO-<year>-<nn>, the programme's own convention), names who supplies the donors, the
semen and the recipients, registers the client's animals on the client's farm, makes its lines from them, keeps the
breeds it asks for on the breed list (a breed the client brings is added from the order), stores its embryos for 0
(not frozen) or 6 to 36 months, and the laboratory's OPU sessions and IVF batches can serve one of its lines, their
embryos following.
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder
from app.models.controlled_list import ControlledListItem
from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.laboratory import Laboratory
from app.models.recipient import Recipient

from ..et_numbers import next_et_number

TODAY = date.today()


def _day(n):
    return (TODAY - timedelta(days=n)).isoformat()


def _ok(response, code=201):
    assert response.status_code == code, response.text
    return response.json()


def _client(client, h, name=None):
    return _ok(client.post("/clients/", headers=h, json={"name": name or f"Spine client {next_et_number()}"}))


def _order(client, h, client_id=None, expected=201, **fields):
    made = client.post("/orders/", headers=h, json={"client_id": client_id or _client(client, h)["client_id"],
                                                    "pregnancies_ordered": 1, **fields})  # DEC-182: at least one
    assert made.status_code == expected, made.text
    return made.json()


def _breed(db_session, org_id, name):
    db_session.add(ControlledListItem(organization_id=org_id, list_name="breed", name=name))
    db_session.flush()


def test_a_new_order_is_numbered_in_the_programmes_convention(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    # An order typed before (CO-2026-04) and an imported one (ORD-...) keep their codes; new ones count on.
    db_session.add_all([ClientOrder(organization_id=admin_org_id, client_id=_client(client, h)["client_id"], code=code,
                                    status="New") for code in ("CO-2025-04", "ORD-SPINE")])
    db_session.flush()
    first = _order(client, h, order_date="2025-08-01")
    second = _order(client, h, order_date="2025-09-01")
    other_year = _order(client, h, order_date="2024-02-01")
    assert (first["code"], second["code"], other_year["code"]) == ("CO-2025-05", "CO-2025-06", "CO-2024-01")
    assert _order(client, h)["code"].startswith(f"CO-{TODAY.year}-")  # no date: this year's
    # The code is the server's: a request cannot set or change it.
    assert client.post("/orders/", headers=h, json={"client_id": first["client_id"], "code": "CO-1"}).status_code == 422
    assert client.put(f"/orders/{first['order_id']}", headers=h, json={"code": "CO-1"}).status_code == 422


def test_the_client_s_animals_are_registered_on_its_farm_and_make_the_lines(client, auth_headers, db_session,
                                                                            admin_org_id):
    h = auth_headers
    _breed(db_session, admin_org_id, "Holstein Friesian")
    _breed(db_session, admin_org_id, "Sahiwal")
    c = _client(client, h)
    farm = f"Spine farm {next_et_number()}"
    tag = f"SP-{next_et_number()}"
    # A donor already registered on that farm is found, not made twice.
    known = Donor(organization_id=admin_org_id, tag_id=tag, farm_location=farm)
    db_session.add(known)
    db_session.flush()
    order = _order(client, h, c["client_id"], order_date=_day(1), pregnancies_ordered=6, purpose="Embryo transfer",
                   donor_supplied_by="Client", semen_supplied_by="Client", recipients_supplied_by="Programme",
                   client_farm=farm, client_donors=[tag, f"{tag}-2"], client_sires=["Spine Bull"],
                   donor_breed="holstein friesian", recipient_breed="Sahiwal")
    assert (order["status"], order["storage_months"]) == ("New", 6)  # lines made with it leave it New
    assert (order["donor_breed"], order["recipient_breed"]) == ("Holstein Friesian", "Sahiwal")  # the list's spelling
    lines = order["lines"]
    assert [line["line_number"] for line in lines] == [1, 2]
    assert [line["donor_tag"] for line in lines] == [tag, f"{tag}-2"]
    assert {line["sire_name"] for line in lines} == {"Spine Bull"} and {line["purpose"] for line in lines} == {"Embryo transfer"}
    assert {line["quantity"] for line in lines} == {None}  # several lines: the number ordered is the order's
    assert lines[0]["donor_id"] == known.donor_id
    made = db_session.query(Donor).filter(Donor.tag_id == f"{tag}-2").one()
    site = db_session.query(Laboratory).filter(Laboratory.name == farm).one()
    assert (made.farm_id, made.breed, site.client_id, site.is_farm) == (site.laboratory_id, "Holstein Friesian",
                                                                        c["client_id"], True)

    # The client brings the recipients: registered on its only farm, with the order's breed. One line, with the number.
    cows = _order(client, h, c["client_id"], pregnancies_ordered=3, recipients_supplied_by="Client",
                  client_recipients=["SPR-1", "SPR-2"], recipient_breed="Sahiwal")
    assert [(line["donor_id"], line["quantity"]) for line in cows["lines"]] == [(None, 3)]
    assert {(r.farm_id, r.breed) for r in db_session.query(Recipient).filter(Recipient.tag_id.in_(["SPR-1", "SPR-2"]))} \
        == {(site.laboratory_id, "Sahiwal")}


def test_what_the_order_cannot_set_up_is_refused(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    c, other = _client(client, h), _client(client, h)
    # The client's animals are named only when the client supplies them.
    _order(client, h, c["client_id"], 422, donor_supplied_by="Programme", client_donors=["X1"])
    # A client with no farm registered must name one; another client's farm is not this one's.
    assert "Name the farm" in _order(client, h, c["client_id"], 422, donor_supplied_by="Client",
                                     client_donors=["X1"])["detail"]
    theirs = f"Their farm {next_et_number()}"
    _order(client, h, other["client_id"], donor_supplied_by="Client", client_donors=["X2"], client_farm=theirs)
    assert "another client's farm" in _order(client, h, c["client_id"], 409, donor_supplied_by="Client",
                                             client_donors=["X3"], client_farm=theirs)["detail"]
    # A deactivated animal is not given new work.
    gone = Donor(organization_id=admin_org_id, tag_id="GONE-1", farm_location=theirs, active=False)
    db_session.add(gone)
    db_session.flush()
    assert "deactivated" in _order(client, h, other["client_id"], 409, donor_supplied_by="Client",
                                   client_donors=["GONE-1"], client_farm=theirs)["detail"]
    # A breed not on the list is refused, and the list's own page adds no breed.
    assert "+ New breed" in _order(client, h, c["client_id"], 422, donor_breed="Unlisted breed")["detail"]
    assert client.post("/lists/breed", headers=h, json={"name": "Unlisted breed"}).status_code == 422
    # Storage is 0 or 6 to 36 months.
    for months in (1, 5, 37):
        _order(client, h, c["client_id"], 422, storage_months=months)
    assert _order(client, h, c["client_id"], storage_months=0)["storage_months"] == 0


def test_a_breed_the_client_brings_is_added_from_its_order(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    order = _order(client, h, new_breeds=["Achai"], sire_breed="achai")
    assert order["sire_breed"] == "Achai"
    item = db_session.query(ControlledListItem).filter(ControlledListItem.list_name == "breed",
                                                       ControlledListItem.name == "Achai").one()
    assert item.added_for_order_id == order["order_id"]
    listed = _ok(client.get("/lists/breed", headers=h), 200)
    assert any(entry["name"] == "Achai" and entry["added_for_order_id"] == order["order_id"] for entry in listed)
    # An edit can add one too, and set it.
    changed = client.put(f"/orders/{order['order_id']}", headers=h, params={"version": order["version"]},
                         json={"new_breeds": ["Lohani"], "donor_breed": "Lohani"})
    assert changed.status_code == 200 and changed.json()["donor_breed"] == "Lohani"


def test_the_laboratory_s_work_serves_an_order_line_and_its_embryos_follow(client, auth_headers):
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    line = order["lines"][0]["line_id"]
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"SPD-{next_et_number()}"}))
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(10),
                                                             "oocytes_recovered": 20, "order_line_id": line}))
    assert opu["order_label"] == f"{order['code']}, line 1"
    assert _ok(client.get(f"/orders/{order['order_id']}", headers=h), 200)["status"] == "In progress"
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h,
                          json={"ivm_date": _day(10), "oocytes_in": 20, "mature_oocytes_out": 18}))
    ivf = _ok(client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                            "ivf_date": _day(9), "oocytes_used": 18, "cleaved_embryos": 10,
                                                            "blastocysts": 4}))
    assert ivf["order_line_id"] == line  # the session's line, since it named none
    embryos = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos", headers=h,
                              json={"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}]}))
    assert (embryos[0]["order_line_id"], embryos[0]["owner_client_id"]) == (line, order["client_id"])


def test_an_order_line_takes_only_fitting_laboratory_work(client, auth_headers):
    h = auth_headers
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"SPX-{next_et_number()}"}))

    def opu(line_id):
        return client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(5),
                                                              "order_line_id": line_id})

    insemination = _order(client, h, purpose="Insemination")
    assert opu(insemination["lines"][0]["line_id"]).status_code == 422
    cancelled = _order(client, h)
    _ok(client.put(f"/orders/{cancelled['order_id']}", headers=h, params={"version": cancelled["version"]},
                   json={"status": "Cancelled", "cancel_reason": "The client withdrew"}), 200)
    refused = opu(cancelled["lines"][0]["line_id"])
    assert refused.status_code == 409 and "Cancelled" in refused.text
    assert opu(999999).status_code == 422


def test_the_open_lines_are_what_the_laboratory_can_serve(client, auth_headers):
    h = auth_headers
    et = _order(client, h, purpose="Embryo transfer")
    ai = _order(client, h, purpose="Insemination")
    lines = {line["line_id"]: line for line in _ok(client.get("/orders/open-lines", headers=h), 200)}
    assert lines[et["lines"][0]["line_id"]]["label"] == f"{et['code']}, line 1"
    assert ai["lines"][0]["line_id"] not in lines


# ── Starting an order (DEC-173) ─────────────────────────────────────────────────────────────────────────────────────

def _start(client, h, order, expected=200, **body):
    started = client.post(f"/orders/{order['order_id']}/start", headers=h, params={"version": order["version"]}, json=body)
    assert started.status_code == expected, started.text
    return started.json()


def test_an_order_is_started_with_its_first_work_planned_and_that_work_is_on_the_worklist(
        client, auth_headers, db_session, admin_org_id):
    from .two_organizations import add_user, headers, login

    h = auth_headers
    vet = add_user(db_session, admin_org_id, "order_start_vet", "veterinarian")
    lab = add_user(db_session, admin_org_id, "order_start_lab", "embryologist")
    order = _order(client, h, order_date=_day(3), purpose="Embryo transfer")
    # A New order is not moved to In progress by hand: it is started with its plan.
    assert client.put(f"/orders/{order['order_id']}", headers=h, params={"version": order["version"]},
                      json={"status": "In progress"}).status_code == 422
    assert "before the order's date" in _start(client, h, order, 422, planned_start_on=_day(5))["detail"]
    assert "does not name" in _start(client, h, order, 422, planned_start_on=_day(-2),
                                     assigned_to_id=999999)["detail"]
    started = _start(client, h, order, planned_start_on=_day(1), assigned_to_id=vet.user_id)
    assert (started["status"], started["planned_start_on"], started["assigned_to_name"], started["first_work"]) == (
        "In progress", _day(1), vet.full_name or vet.username, "OPU")
    assert started["started_at"] is not None
    assert _start(client, h, started, 409, planned_start_on=_day(0))["detail"].startswith("Only a New order")

    def listed(user_headers):
        items = _ok(client.get("/vet/worklist", headers=user_headers), 200)["orders_to_start"]
        return next((i for i in items if i["order_id"] == order["order_id"]), None)

    mine = listed(headers(login(client, "order_start_vet")))
    assert (mine["kind"], mine["state"], mine["assigned_to_me"]) == ("OPU", "overdue", True)
    theirs = listed(headers(login(client, "order_start_lab")))
    assert theirs is not None and theirs["assigned_to_me"] is False  # the lab, who records the OPU, sees it too
    assert lab.user_id != vet.user_id

    # The plan can be moved; the first OPU that serves the order takes it off the list.
    moved = client.put(f"/orders/{order['order_id']}", headers=h, params={"version": started["version"]},
                       json={"planned_start_on": _day(-3)})
    assert moved.status_code == 200, moved.text
    assert listed(h)["state"] == "upcoming"
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"SPS-{next_et_number()}"}))
    _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(0),
                                                       "order_line_id": order["lines"][0]["line_id"]}))
    assert listed(h) is None


def test_an_insemination_order_waits_for_its_insemination(client, auth_headers):
    h = auth_headers
    order = _order(client, h, purpose="Insemination")
    started = _start(client, h, order, planned_start_on=_day(0))
    assert started["first_work"] == "Insemination"
    item = next(i for i in _ok(client.get("/vet/worklist", headers=h), 200)["orders_to_start"]
                if i["order_id"] == order["order_id"])
    assert (item["kind"], item["state"], item["assigned_to_id"]) == ("Insemination", "today", None)
    # A plan is set by starting the order, not by an edit of a New one.
    other = _order(client, h)
    assert client.put(f"/orders/{other['order_id']}", headers=h, params={"version": other["version"]},
                      json={"planned_start_on": _day(0)}).status_code == 422


def test_an_order_rings_the_bell_of_the_one_it_is_for_and_the_administrators_once_overdue(
        client, auth_headers, db_session, admin_org_id):
    """The owner, 10 December: the bell rings for the person chosen (everyone who does the work when no one is chosen);
    an overdue one rings the administrators' too; the researcher's never. The first OPU that serves it silences it."""
    from .two_organizations import add_user, headers, login

    h = auth_headers
    vet = add_user(db_session, admin_org_id, "bell_order_vet", "veterinarian")
    add_user(db_session, admin_org_id, "bell_order_lab", "embryologist")
    add_user(db_session, admin_org_id, "bell_order_researcher", "researcher")
    order = _order(client, h, order_date=_day(3), purpose="Embryo transfer")
    started = _start(client, h, order, planned_start_on=_day(-2), assigned_to_id=vet.user_id)
    anyone = _start(client, h, _order(client, h, purpose="Embryo transfer"), planned_start_on=_day(-1))

    def bell(user_headers):
        answer = client.get("/notifications/orders", headers=user_headers)
        assert answer.status_code == 200, answer.text
        return {a["order_id"]: a for a in answer.json()["alerts"]}

    vet_h = headers(login(client, "bell_order_vet"))
    lab_h = headers(login(client, "bell_order_lab"))
    mine = bell(vet_h)[order["order_id"]]
    assert (mine["why"], mine["state"], mine["title"], mine["key"]) == (
        "for you", "upcoming", "OPU to start", f"start:{order['order_id']}:{order['lines'][0]['line_id']}")
    assert mine["link"].startswith("/opu/new?line=")  # DEC-178: the OPU's own form, filled from the order
    assert order["order_id"] not in bell(lab_h)  # chosen for the vet: on the lab's worklist, not in its bell
    assert order["order_id"] not in bell(h)  # nor in the administrator's, while it is not overdue
    for who in (vet_h, h):
        assert bell(who)[anyone["order_id"]]["why"] == "for anyone on the team"
    assert anyone["order_id"] not in bell(lab_h)  # DEC-178: the OPU is the vet's; the lab's bell waits for its session
    assert client.get("/notifications/orders", headers=headers(login(client, "bell_order_researcher"))).status_code == 403

    # Its day passes with no OPU: the administrator's bell rings too, naming whose it is.
    moved = client.put(f"/orders/{order['order_id']}", headers=h, params={"version": started["version"]},
                       json={"planned_start_on": _day(1)})
    assert moved.status_code == 200, moved.text
    late = bell(h)[order["order_id"]]
    assert (late["state"], late["why"]) == ("overdue", f"for {vet.full_name or vet.username}, overdue")
    assert bell(vet_h)[order["order_id"]]["why"] == "for you"
    assert order["order_id"] not in bell(lab_h)

    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"SPB-{next_et_number()}"}))
    _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(0),
                                                       "order_line_id": order["lines"][0]["line_id"]}))
    # The OPU to start is done; the vet hears next of the recipients to prepare (DEC-202), the administrator of nothing.
    assert bell(vet_h)[order["order_id"]]["key"].startswith("recipients:") and order["order_id"] not in bell(h)


# ── The hand-offs (DEC-174) ─────────────────────────────────────────────────────────────────────────────────────────

def test_an_order_is_handed_from_the_opu_to_the_laboratory_and_on_to_the_veterinarians(
        client, auth_headers, db_session, admin_org_id):
    """The owner, 10 December: after the OPU the laboratory is told to record the IVF, then the embryos; once embryos
    are ready the veterinarians are told to transfer them. Each step comes from the records and goes when it is done."""
    from .two_organizations import add_user, headers, login

    h = auth_headers
    _breed(db_session, admin_org_id, "Cholistani")
    _breed(db_session, admin_org_id, "Nili-Ravi")
    vet = add_user(db_session, admin_org_id, "handoff_vet", "veterinarian")
    add_user(db_session, admin_org_id, "handoff_lab", "embryologist")
    vet_h, lab_h = headers(login(client, "handoff_vet")), headers(login(client, "handoff_lab"))
    order = _order(client, h, order_date=_day(12), purpose="Embryo transfer", recipient_breed="Cholistani",
                   pregnancies_ordered=2)  # both embryos are needed: none is the laboratory's to freeze (DEC-202)
    started = _start(client, h, order, planned_start_on=_day(10), assigned_to_id=vet.user_id)
    line = order["lines"][0]["line_id"]

    # The recipients to prepare meanwhile (DEC-202) are the veterinarians' own step beside these: test_dec_202.py.
    def worklist(user_headers):
        return [s for s in _ok(client.get("/vet/worklist", headers=user_headers), 200)["order_steps"]
                if s["order_id"] == order["order_id"] and s["step"] != "recipients"]

    def bell(user_headers):
        return [a for a in _ok(client.get("/notifications/orders", headers=user_headers), 200)["alerts"]
                if a["order_id"] == order["order_id"] and not a["key"].startswith("recipients:")]

    # The OPU is recorded: the laboratory records the IVF next (overdue: the OPU was ten days ago).
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"HOD-{next_et_number()}"}))
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(10),
                                                             "oocytes_recovered": 12, "order_line_id": line}))
    [ivf_step] = worklist(lab_h)
    assert (ivf_step["step"], ivf_step["team"], ivf_step["state"], ivf_step["for_me"], ivf_step["link"]) == (
        "ivf", "Laboratory", "overdue", True, f"/lab/oocytes?opu={opu['opu_id']}")  # DEC-178: the IVM form, this session
    assert worklist(vet_h) == []  # the laboratory's step is not on the veterinarians' list
    assert [(a["key"], a["why"]) for a in bell(lab_h)] == [(f"ivf:{opu['opu_id']}", "for the laboratory")]
    assert bell(vet_h) == []  # the OPU was the vet's, and is done
    assert [a["why"] for a in bell(h)] == ["for the laboratory, overdue"]  # overdue: the administrators' too

    # The IVF is recorded: the embryos are due on day 7.
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h,
                          json={"ivm_date": _day(10), "oocytes_in": 12, "mature_oocytes_out": 12}))
    assert worklist(lab_h)[0]["step"] == "ivf"  # the IVM alone: the IVF is still to record
    ivf = _ok(client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                            "ivf_date": _day(9), "oocytes_used": 12, "cleaved_embryos": 6,
                                                            "blastocysts": 2}))
    [step] = worklist(lab_h)
    assert (step["step"], step["due_on"], step["state"]) == ("embryos", _day(2), "due")
    assert bell(h) == []  # not overdue: no administrator's bell

    # The embryos are recorded: the veterinarians transfer them, the order's vet alone told.
    embryos = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos", headers=h,
                              json={"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"},
                                                {"stage": 7, "grade": 2, "status": "Transferable"}]}))
    assert worklist(lab_h) == []
    [step] = worklist(vet_h)
    assert (step["step"], step["team"], step["count"], step["for_me"]) == ("transfer", "Veterinarians", 2, True)
    assert step["link"] == f"/transfers/new?embryo={embryos[0]['embryo_id']}"
    assert [a["why"] for a in bell(vet_h)] == ["for you"]
    assert bell(lab_h) == []

    # The transfer: a recipient of another recorded breed is refused; the order's breed takes it, and the transfer
    # serves the order's line and client.
    other = _ok(client.post("/recipients/", headers=h, json={"tag_id": f"HOR-{next_et_number()}", "breed": "Nili-Ravi"}))
    cow = _ok(client.post("/recipients/", headers=h, json={"tag_id": f"HOC-{next_et_number()}", "breed": "Cholistani"}))
    refused = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(2),
                                                          "recipient_id": other["recipient_id"],
                                                          "embryo_id": embryos[0]["embryo_id"]})
    assert refused.status_code == 422 and "asks for Cholistani recipients" in refused.json()["detail"]
    done = _ok(client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(2),
                                                           "recipient_id": cow["recipient_id"],
                                                           "embryo_id": embryos[0]["embryo_id"]}))
    saved = db_session.get(ETTransfer, done["transfer_id"])
    db_session.refresh(saved)
    assert (saved.order_line_id, saved.client_id) == (line, order["client_id"])
    [step] = worklist(vet_h)
    assert step["count"] == 1  # one embryo left to transfer
    assert started["status"] == "In progress"


def test_the_open_lines_carry_what_the_forms_fill_in(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    _breed(db_session, admin_org_id, "Dhanni")
    farm = f"Fill farm {next_et_number()}"
    order = _order(client, h, purpose="Embryo transfer", donor_supplied_by="Client", semen_supplied_by="Client",
                   client_farm=farm, client_donors=[f"FD-{next_et_number()}"], client_sires=["Fill Bull"],
                   sire_breed="Dhanni", recipient_breed="Dhanni")
    [line] = [x for x in _ok(client.get("/orders/open-lines", headers=h), 200) if x["order_id"] == order["order_id"]]
    assert (line["donor_id"], line["sire_id"]) == (order["lines"][0]["donor_id"], order["lines"][0]["sire_id"])
    assert (line["sire_breed"], line["recipient_breed"]) == ("Dhanni", "Dhanni")
