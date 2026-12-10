"""Regression: the owner's changes of 10 December 2026, night (DEC-178).

The OPU is done at the farm: the veterinarian and the administrator record and correct the session, the laboratory
reads it. A new transfer's ET number is the next one, given by the server. A visitor with no animals yet has 0 of
them, and the Ask us form offers the breed list. An order's first work is planned for an active veterinarian or
administrator. A frozen embryo reserved by a planned transfer is not discarded under it.
"""
from datetime import date, timedelta

from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.planned_transfer import PlannedTransfer
from app.models.recipient import Recipient
from app.models.controlled_list import ControlledListItem
from app.models.public_inquiry import PublicInquiry

from ..et_numbers import next_et_number
from .test_order_progress import _client, _order
from .two_organizations import add_user, headers, login

TODAY = date.today()


def test_the_vet_records_and_corrects_the_opu_and_the_lab_reads_it(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "opu_vet", "veterinarian")
    add_user(db_session, admin_org_id, "opu_lab", "embryologist")
    vet, lab = headers(login(client, "opu_vet")), headers(login(client, "opu_lab"))
    donor = Donor(organization_id=admin_org_id, tag_id="D178")
    db_session.add(donor)
    db_session.flush()
    body = {"opu_date": (TODAY - timedelta(days=3)).isoformat(), "donor_id": donor.donor_id, "total_follicles": 12,
            "oocytes_recovered": 8}
    assert client.post("/opu-sessions/", json=body, headers=lab).status_code == 403
    made = client.post("/opu-sessions/", json=body, headers=vet)
    assert made.status_code == 201, made.text
    session = made.json()
    assert client.get(f"/opu-sessions/{session['opu_id']}", headers=lab).status_code == 200
    assert client.get("/opu-sessions/", headers=vet).status_code == 200
    # The day may change: the vet corrects it, with the reason a recorded date needs.
    moved = client.put(f"/opu-sessions/{session['opu_id']}", json={"opu_date": (TODAY - timedelta(days=2)).isoformat()},
                       headers=vet, params={"version": session["version"], "reason": "The OPU moved a day"})
    assert moved.status_code == 200, moved.text
    assert moved.json()["opu_date"] == (TODAY - timedelta(days=2)).isoformat()
    assert client.put(f"/opu-sessions/{session['opu_id']}", json={"total_follicles": 13}, headers=lab,
                      params={"version": moved.json()["version"]}).status_code == 403


def test_a_new_transfer_takes_the_next_et_number(client, auth_headers, db_session, admin_org_id):
    cows = [Recipient(organization_id=admin_org_id, tag_id=f"ET178-{i}") for i in range(3)]
    db_session.add_all(cows)
    db_session.flush()
    typed = next_et_number()
    first = client.post("/transfers/", json={"et_date": TODAY.isoformat(), "recipient_id": cows[0].recipient_id,
                                             "et_number": typed}, headers=auth_headers)
    assert first.status_code == 201, first.text
    given = client.post("/transfers/", json={"et_date": TODAY.isoformat(), "recipient_id": cows[1].recipient_id},
                        headers=auth_headers)
    assert given.status_code == 201, given.text
    last = max(n for (n,) in db_session.query(ETTransfer.et_number).filter(ETTransfer.organization_id == admin_org_id,
                                                                            ETTransfer.transfer_id != given.json()["transfer_id"])
               .execution_options(include_voided=True) if n is not None)
    assert given.json()["et_number"] == last + 1
    # A voided transfer's number is not given again.
    client.delete(f"/transfers/{given.json()['transfer_id']}", headers=auth_headers, params={"reason": "entered twice"})
    again = client.post("/transfers/", json={"et_date": TODAY.isoformat(), "recipient_id": cows[2].recipient_id},
                        headers=auth_headers)
    assert again.status_code == 201, again.text
    assert again.json()["et_number"] == given.json()["et_number"] + 1


def test_a_visitor_with_none_yet_has_0_animals_and_sees_the_breed_list(client, db_session, admin_org_id):
    db_session.add(ControlledListItem(organization_id=admin_org_id, list_name="breed", name="Cholistani", active=True))
    db_session.flush()
    assert "Cholistani" in client.get("/public/breeds").json()
    sent = client.post("/public/inquiries", json={"name": "Visitor 178", "email": "v178@example.com", "phone": "03001234567",
                                                  "farm": "Farm 178", "message": "We want to start", "animals": "None",
                                                  "animal_count": 7})
    assert sent.status_code in (200, 201), sent.text
    kept = db_session.query(PublicInquiry).filter(PublicInquiry.email == "v178@example.com").one()
    assert (kept.animals, kept.animal_count) == ("None", 0)


def test_the_first_work_is_planned_for_a_vet_or_an_administrator(client, auth_headers, db_session, admin_org_id):
    lab_user = add_user(db_session, admin_org_id, "plan_lab", "embryologist")
    vet_user = add_user(db_session, admin_org_id, "plan_vet", "veterinarian")
    order = _order(client, auth_headers, _client(db_session, admin_org_id).client_id, pregnancies_ordered=1)
    url = f"/orders/{order['order_id']}/start"
    refused = client.post(url, json={"planned_start_on": TODAY.isoformat(), "assigned_to_id": lab_user.user_id},
                          headers=auth_headers, params={"version": order["version"]})
    assert refused.status_code == 422 and "veterinarian or administrator" in refused.json()["detail"]
    started = client.post(url, json={"planned_start_on": TODAY.isoformat(), "assigned_to_id": vet_user.user_id},
                          headers=auth_headers, params={"version": order["version"]})
    assert started.status_code == 200, started.text


def test_a_reserved_frozen_embryo_is_not_discarded_under_its_plan(client, auth_headers, db_session, admin_org_id):
    cow = Recipient(organization_id=admin_org_id, tag_id="ET178-plan")
    frozen = Embryo(organization_id=admin_org_id, origin="Brought in", status="Frozen", fresh_or_frozen="Frozen",
                    freezing_date=TODAY - timedelta(days=100))
    loose = Embryo(organization_id=admin_org_id, origin="Brought in", status="Frozen", fresh_or_frozen="Frozen",
                   freezing_date=TODAY - timedelta(days=100))
    db_session.add_all([cow, frozen, loose])
    db_session.flush()
    db_session.add(PlannedTransfer(organization_id=admin_org_id, recipient_id=cow.recipient_id, embryo_id=frozen.embryo_id,
                                   planned_date=TODAY, status="Planned"))
    db_session.flush()
    url = "/lab/embryos/{}/status"
    refused = client.patch(url.format(frozen.embryo_id), json={"status": "Discarded", "discarded_reason": "straw cracked"},
                           headers=auth_headers)
    assert refused.status_code == 409 and "planned transfer" in refused.json()["detail"]
    assert client.patch(url.format(loose.embryo_id), json={"status": "Discarded"}, headers=auth_headers).status_code == 422
    done = client.patch(url.format(loose.embryo_id), json={"status": "Discarded", "discarded_reason": "straw cracked"},
                        headers=auth_headers)
    assert done.status_code == 200, done.text
    db_session.expire_all()
    kept = db_session.get(Embryo, loose.embryo_id)
    assert (kept.status, kept.discarded_reason, kept.storage_location_id) == ("Discarded", "straw cracked", None)


def test_an_order_with_no_work_yet_is_not_short(client, auth_headers, db_session, admin_org_id):
    """Found staging the demonstration: a started order whose OPU is still to come was called short."""
    from .test_order_progress import _line
    order = _order(client, auth_headers, _client(db_session, admin_org_id).client_id, pregnancies_ordered=2)
    _line(client, auth_headers, order["order_id"])
    detail = client.get(f"/orders/{order['order_id']}", headers=auth_headers).json()
    assert detail["status"] == "In progress" and (detail.get("follow_up") or {}).get("shortfall") is None
    steps = client.get("/vet/worklist", headers=auth_headers).json()["order_steps"]
    assert not [s for s in steps if s["order_id"] == order["order_id"] and s["step"] == "shortfall"]


def test_embryos_left_without_storage_are_not_offered_for_transfer(client, auth_headers, db_session, admin_org_id):
    """Found staging the demonstration: the leftovers were both 'to discard' and 'to transfer'."""
    from .test_order_follow_up import _leftover_order
    order, embryos = _leftover_order(client, auth_headers, db_session, admin_org_id)
    steps = [s for s in client.get("/vet/worklist", headers=auth_headers).json()["order_steps"]
             if s["order_id"] == order["order_id"]]
    assert {s["step"] for s in steps} >= {"discard", "tell"} and "transfer" not in {s["step"] for s in steps}


def test_a_visitor_may_want_up_to_three_breeds(client, db_session, admin_org_id):
    breeds = "Holstein Friesian, Cholistani, Red Brahman"
    sent = client.post("/public/inquiries", json={"name": "Visitor three", "email": "v3@example.com", "phone": "03001234568",
                                                  "farm": "Three Breeds Farm", "message": "Three breeds please", "breed": breeds})
    assert sent.status_code in (200, 201), sent.text
    assert db_session.query(PublicInquiry).filter(PublicInquiry.email == "v3@example.com").one().breed == breeds
