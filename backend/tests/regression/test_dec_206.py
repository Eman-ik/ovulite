"""Regression: the review's remaining items (28 December 2026, DEC-206).

Each test names its item of the end-to-end review: #9 a check dated very early is asked about, #11 an OPU session or IVF
batch that does not fit its order line, or the same OPU twice, #12 pregnancies confirmed beyond the number ordered and a
handover no longer confirmed, #13 a message from a registered client linked to it, #15 the laboratory told when an order ends mid-work, #16 one pooled OPU serving two orders, #18 old overdue treatment steps folded and closed together, ...
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.donor import Donor
from app.models.insemination import InseminationCycle
from app.models.protocol import Protocol
from app.models.protocol_step import ProtocolStep
from app.models.recipient import Recipient
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.models.pregnancy_check import PregnancyCheck
from app.models.public_inquiry import PublicInquiry
from app.models.sire import Sire

from ..et_numbers import next_et_number
from app.services import order_handoffs, order_start

from .test_order_deliveries import _hand_over
from .test_order_progress import DAY0, _client, _line as _order_line, _link, _order, _transfer


def _day(n):
    return (DAY0 + timedelta(days=n)).isoformat()


# ── #9: a check dated very early is saved only when the person confirms it ──────────────────────────────────────────
def test_9_a_first_check_days_after_the_transfer_is_asked_about(client, auth_headers, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id)
    path = f"/vet/transfers/{t.transfer_id}/pregnancy-checks"
    early = client.post(path, headers=auth_headers, json={"check_date": _day(3), "result": "Pregnant"})
    assert early.status_code == 409 and early.json()["detail"]["code"] == "early_check"
    assert "3 days after the transfer" in early.json()["detail"]["message"]
    assert client.get(path, headers=auth_headers).json() == []  # nothing was saved
    sure = client.post(path, headers=auth_headers, params={"confirm_early_check": True},
                       json={"check_date": _day(3), "result": "Pregnant"})
    assert sure.status_code == 201, sure.text
    usual = _transfer(db_session, admin_org_id)
    assert client.post(f"/vet/transfers/{usual.transfer_id}/pregnancy-checks", headers=auth_headers,
                       json={"check_date": _day(25), "result": "Open"}).status_code == 201  # day 25 is not early


def test_9_a_second_check_of_a_pregnancy_before_day_55_is_asked_about_and_a_recheck_is_not(
        client, auth_headers, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id, (30, "Pregnant"))
    path = f"/vet/transfers/{t.transfer_id}/pregnancy-checks"
    early = client.post(path, headers=auth_headers, json={"check_date": _day(40), "result": "Pregnant"})
    assert early.status_code == 409 and "second check" in early.json()["detail"]["message"]
    assert client.post(path, headers=auth_headers, json={"check_date": _day(60), "result": "Pregnant"}).status_code == 201
    # After an unresolved first check, the next check is the first check still: day 40 is not early for it.
    unresolved = _transfer(db_session, admin_org_id, (30, "Recheck"))
    assert client.post(f"/vet/transfers/{unresolved.transfer_id}/pregnancy-checks", headers=auth_headers,
                       json={"check_date": _day(40), "result": "Pregnant"}).status_code == 201
    # A check moved early is asked about too; one whose date stays is not.
    check = client.get(path, headers=auth_headers).json()[0]
    moved = client.patch(f"/vet/pregnancy-checks/{check['check_id']}", headers=auth_headers,
                         params={"version": check["version"], "reason": "the register says so"}, json={"check_date": _day(4)})
    assert moved.status_code == 409 and moved.json()["detail"]["code"] == "early_check"


def test_9_the_results_page_names_the_early_rows_and_saves_them_when_confirmed(
        client, auth_headers, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id)
    ok = _transfer(db_session, admin_org_id)
    change = {"transfer_id": t.transfer_id, "version": t.version, "pc1_result": "Open", "pc1_date": _day(3)}
    fine = {"transfer_id": ok.transfer_id, "version": ok.version, "pc1_result": "Open", "pc1_date": _day(30)}
    first = client.post("/vet/results", headers=auth_headers, json={"changes": [change, fine]})
    assert first.status_code == 200, first.text
    assert first.json()["saved"] == [ok.transfer_id]
    [refused] = first.json()["refused"]
    assert refused["transfer_id"] == t.transfer_id and refused["code"] == "early_check"
    again = client.post("/vet/results", headers=auth_headers, json={"changes": [{**change, "confirm_early": True}]})
    assert again.json()["saved"] == [t.transfer_id], again.text


def test_9_the_transfer_form_asks_about_an_early_first_check_once(client, auth_headers, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id)
    path = f"/transfers/{t.transfer_id}"
    body = {"pc1_date": _day(2), "pc1_result": "Open"}
    early = client.put(path, headers=auth_headers, params={"version": t.version}, json=body)
    assert early.status_code == 409 and early.json()["detail"]["code"] == "early_check"
    saved = client.put(path, headers=auth_headers, params={"version": t.version, "confirm_early_check": True}, json=body)
    assert saved.status_code == 200, saved.text
    # An edit that leaves the dates as they are is not asked again.
    note = client.put(path, headers=auth_headers, params={"version": saved.json()["version"]}, json={"notes": "seen"})
    assert note.status_code == 200, note.text


# ── #11: an OPU session or IVF batch that does not fit its order line, or the same OPU twice, is asked about ─────────
def _line(db_session, org, **line):
    order = ClientOrder(organization_id=org, client_id=_client(db_session, org).client_id, code=f"CO-T-{next_et_number()}",
                        status="In progress", pregnancies_ordered=2, donor_breed="Sahiwal",
                        sire_breed="Sahiwal")
    db_session.add(order)
    db_session.flush()
    row = ClientOrderLine(organization_id=org, order_id=order.order_id, line_number=1, purpose="Embryo transfer", **line)
    db_session.add(row)
    db_session.flush()
    return row


def _animal(db_session, org, kind, breed):
    made = (Donor(organization_id=org, tag_id=f"D-{next_et_number()}", breed=breed) if kind == "donor" else
            Sire(organization_id=org, name=f"Bull {next_et_number()}", breed=breed))
    db_session.add(made)
    db_session.flush()
    return made


def test_11_an_opu_session_for_another_donor_or_breed_is_asked_about(client, auth_headers, db_session, admin_org_id):
    ordered = _animal(db_session, admin_org_id, "donor", "Sahiwal")
    other = _animal(db_session, admin_org_id, "donor", "Holstein")
    line = _line(db_session, admin_org_id, donor_id=ordered.donor_id)
    body = {"donor_id": other.donor_id, "opu_date": _day(10), "order_line_id": line.line_id}
    asked = client.post("/opu-sessions/", headers=auth_headers, json=body)
    assert asked.status_code == 409 and asked.json()["detail"]["code"] == "lab_mismatch"
    said = asked.json()["detail"]["message"]
    assert f"for donor {ordered.tag_id}" in said and f"Donor {other.tag_id} is Holstein" in said
    assert client.post("/opu-sessions/", headers=auth_headers, params={"confirm_mismatch": True}, json=body).status_code == 201
    # The donor the line names, of the breed asked for: nothing to ask.
    assert client.post("/opu-sessions/", headers=auth_headers, json={**body, "donor_id": ordered.donor_id}).status_code == 201


def test_11_the_same_opu_twice_is_asked_about(client, auth_headers, db_session, admin_org_id):
    donor = _animal(db_session, admin_org_id, "donor", None)
    body = {"donor_id": donor.donor_id, "opu_date": _day(12)}
    first = client.post("/opu-sessions/", headers=auth_headers, json=body)
    assert first.status_code == 201, first.text
    twice = client.post("/opu-sessions/", headers=auth_headers, json=body)
    assert twice.status_code == 409 and "is this the same OPU?" in twice.json()["detail"]["message"]
    # Editing the first session leaves it alone: it is not its own twin.
    edited = client.put(f"/opu-sessions/{first.json()['opu_id']}", headers=auth_headers,
                        params={"version": first.json()["version"]}, json={"notes": "checked"})
    assert edited.status_code == 200, edited.text


def test_11_an_ivf_batch_with_another_sire_or_breed_is_asked_about(client, auth_headers, db_session, admin_org_id):
    donor = _animal(db_session, admin_org_id, "donor", "Sahiwal")
    ordered = _animal(db_session, admin_org_id, "sire", "Sahiwal")
    other = _animal(db_session, admin_org_id, "sire", "Holstein")
    line = _line(db_session, admin_org_id, donor_id=donor.donor_id, sire_id=ordered.sire_id)
    opu = client.post("/opu-sessions/", headers=auth_headers, json={"donor_id": donor.donor_id, "opu_date": _day(14),
                                                                    "order_line_id": line.line_id, "oocytes_recovered": 10})
    assert opu.status_code == 201, opu.text
    ivm = client.post(f"/lab/opu-sessions/{opu.json()['opu_id']}/ivm-batches", headers=auth_headers,
                      json={"ivm_date": _day(14), "oocytes_in": 10, "mature_oocytes_out": 8})
    assert ivm.status_code == 201, ivm.text
    body = {"opu_id": opu.json()["opu_id"], "ivm_batch_id": ivm.json()["ivm_batch_id"], "ivf_date": _day(15),
            "sire_id": other.sire_id, "oocytes_used": 8}
    asked = client.post("/ivf-batches/", headers=auth_headers, json=body)
    assert asked.status_code == 409 and asked.json()["detail"]["code"] == "lab_mismatch", asked.text
    assert f"for sire {ordered.name}" in asked.json()["detail"]["message"]
    assert "is Holstein" in asked.json()["detail"]["message"]
    fits = client.post("/ivf-batches/", headers=auth_headers, json={**body, "sire_id": ordered.sire_id})
    assert fits.status_code == 201, fits.text


# ── #12: confirmed beyond the number ordered, and a handover whose check was corrected since ─────────────────────────
def test_12_extras_are_counted_and_a_handover_no_longer_confirmed_is_named(
        client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, pregnancies_ordered=1)
    oid = order["order_id"]
    line_id = _order_line(client, auth_headers, oid)["lines"][0]["line_id"]
    made = [_transfer(db_session, admin_org_id, (30, "Pregnant"), (60, "Pregnant")) for _ in range(3)]
    for t in made:
        detail = _link(client, auth_headers, line_id, t.transfer_id)
    p = detail["progress"]
    assert (p["delivered"], p["beyond_order"], p["handed_not_confirmed"]) == (3, 2, [])

    handed = made[0]
    _hand_over(client, auth_headers, oid, [handed.transfer_id])
    # The second check is corrected after the handover: the pregnancy is no longer confirmed.
    pc2 = (db_session.query(PregnancyCheck).filter(PregnancyCheck.transfer_id == handed.transfer_id)
           .order_by(PregnancyCheck.check_date.desc()).first())
    pc2.result = "Open"
    db_session.flush()
    p = client.get(f"/orders/{oid}", headers=auth_headers).json()["progress"]
    assert p["handed_not_confirmed"] == [f"ET {handed.et_number}"] and p["beyond_order"] == 1
    steps = [s for s in order_handoffs.steps(db_session, admin_org_id, date.today()) if s["order_id"] == oid]
    unconfirmed = next(s for s in steps if s["key"] == f"unconfirmed:{oid}")
    assert unconfirmed["team"] == "Administrators" and f"ET {handed.et_number}" in unconfirmed["detail"]
    assert not any(s["key"] == f"complete:{oid}" for s in steps)


# ── #13: a message from a client already registered is linked to that client, no second client made ─────────────────
def test_13_a_lead_is_linked_to_its_client_and_no_client_is_made(client, auth_headers, db_session, admin_org_id):
    known = _client(db_session, admin_org_id, name="Returning farm")
    known.contact_phone = "+92 300 1234567"
    lead = PublicInquiry(organization_id=admin_org_id, name="Returning", email="r@example.com", phone="03001234567",
                         message="Ten more pregnancies, please", farm="Returning farm")
    declined = PublicInquiry(organization_id=admin_org_id, name="No", email="n@example.com", phone="1", message="Hi",
                             status="Declined", decline_reason="outside our area")
    db_session.add_all([lead, declined])
    db_session.flush()
    listed = next(q for q in client.get("/consultations/inquiries", headers=auth_headers).json()
                  if q["inquiry_id"] == lead.inquiry_id)
    assert listed["may_be_client"] and listed["client_matches"] == [known.client_id]
    before = client.get("/clients/", headers=auth_headers).json()["total"]
    path = f"/consultations/inquiries/{lead.inquiry_id}/link-client"
    linked = client.post(path, headers=auth_headers, json={"client_id": known.client_id})
    assert linked.status_code == 200, linked.text
    assert (linked.json()["code"], linked.json()["lead"]["status"], linked.json()["lead"]["client_id"]) == (
        known.code, "Client", known.client_id)
    assert client.get("/clients/", headers=auth_headers).json()["total"] == before  # no second client
    assert client.post(path, headers=auth_headers, json={"client_id": known.client_id}).status_code == 409  # once
    assert client.post(f"/consultations/inquiries/{declined.inquiry_id}/link-client", headers=auth_headers,
                       json={"client_id": known.client_id}).status_code == 409
    other = PublicInquiry(organization_id=admin_org_id, name="X", email="x@example.com", phone="2", message="Hi")
    db_session.add(other)
    db_session.flush()
    assert client.post(f"/consultations/inquiries/{other.inquiry_id}/link-client", headers=auth_headers,
                       json={"client_id": 999999}).status_code == 422


# ── #15: an order cancelled while the laboratory works on it: the work goes on without it, and the laboratory is told ─
def test_15_the_laboratory_is_told_and_its_work_goes_on_without_the_cancelled_order(
        client, auth_headers, db_session, admin_org_id):
    recent = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
    farm = _client(db_session, admin_org_id)
    oid = _order(client, auth_headers, farm.client_id, storage_months=6)["order_id"]
    line_id = _order_line(client, auth_headers, oid)["lines"][0]["line_id"]
    donor = _animal(db_session, admin_org_id, "donor", None)
    opu = client.post("/opu-sessions/", headers=auth_headers, json={"donor_id": donor.donor_id, "opu_date": recent(3),
                                                                    "oocytes_recovered": 12, "order_line_id": line_id})
    assert opu.status_code == 201, opu.text
    version = client.get(f"/orders/{oid}", headers=auth_headers).json()["version"]
    cancelled = client.put(f"/orders/{oid}", headers=auth_headers, params={"version": version},
                           json={"status": "Cancelled", "cancel_reason": "The client withdrew"})
    assert cancelled.status_code == 200, cancelled.text

    told = next(s for s in order_handoffs.steps(db_session, admin_org_id, date.today()) if s["key"] == f"ended:{oid}")
    assert told["team"] == "Laboratory" and "has no IVF batch yet" in told["detail"]
    assert told["link"] == f"/opu/{opu.json()['opu_id']}"

    # The IVF batch is saved, with no order: never refused for the cancelled one.
    ivm = client.post(f"/lab/opu-sessions/{opu.json()['opu_id']}/ivm-batches", headers=auth_headers,
                      json={"ivm_date": recent(3), "oocytes_in": 12, "mature_oocytes_out": 10})
    assert ivm.status_code == 201, ivm.text
    ivf = client.post("/ivf-batches/", headers=auth_headers, json={
        "opu_id": opu.json()["opu_id"], "ivm_batch_id": ivm.json()["ivm_batch_id"], "ivf_date": recent(2),
        "oocytes_used": 10})
    assert ivf.status_code == 201, ivf.text
    assert ivf.json()["order_line_id"] is None
    told = next(s for s in order_handoffs.steps(db_session, admin_org_id, date.today()) if s["key"] == f"ended:{oid}")
    assert "has no embryos recorded yet" in told["detail"]  # the batch is the work under way now
    made = client.post(f"/lab/ivf-batches/{ivf.json()['ivf_batch_id']}/embryos", headers=auth_headers,
                       json={"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}]})
    assert made.status_code == 201, made.text
    assert made.json()[0]["order_line_id"] is None
    assert not any(s["key"] == f"ended:{oid}" for s in order_handoffs.steps(db_session, admin_org_id, date.today()))


# ── #16: one pooled OPU serves two clients' orders, each donor its own order's line ──────────────────────────────────
def test_16_a_pooled_opu_serves_both_orders(client, auth_headers, db_session, admin_org_id):
    first_cow = _animal(db_session, admin_org_id, "donor", "Sahiwal")
    second_cow = _animal(db_session, admin_org_id, "donor", "Sahiwal")
    first = _line(db_session, admin_org_id, donor_id=first_cow.donor_id)
    second = _line(db_session, admin_org_id, donor_id=second_cow.donor_id)
    assert order_start.unstarted(db_session, admin_org_id, [second]) == [second]  # its OPU is asked for
    body = {"donor_ids": [first_cow.donor_id, second_cow.donor_id], "opu_date": _day(20), "oocytes_recovered": 20,
            "order_line_id": first.line_id,
            "donor_order_lines": [{"donor_id": second_cow.donor_id, "order_line_id": second.line_id}]}
    stray = client.post("/opu-sessions/", headers=auth_headers, json={
        **body, "donor_order_lines": [{"donor_id": 999999, "order_line_id": second.line_id}]})
    assert stray.status_code == 422 and "not among the session's donors" in stray.json()["detail"]
    made = client.post("/opu-sessions/", headers=auth_headers, json=body)
    assert made.status_code == 201, made.text
    donors = {d["donor_id"]: d for d in made.json()["donors"]}
    assert donors[first_cow.donor_id]["order_line_id"] is None  # the session's own line
    assert donors[second_cow.donor_id]["order_line_id"] == second.line_id
    assert donors[second_cow.donor_id]["order_label"].startswith(second.order.code)
    assert order_start.unstarted(db_session, admin_org_id, [second]) == []  # no longer "OPU overdue"
    opu_id = made.json()["opu_id"]

    keys = {s["key"] for s in order_handoffs.steps(db_session, admin_org_id, date.today())}
    assert {f"ivf:{opu_id}", f"ivf:{opu_id}:{second.line_id}"} <= keys  # each order's IVF is asked for
    ivm = client.post(f"/lab/opu-sessions/{opu_id}/ivm-batches", headers=auth_headers,
                      json={"ivm_date": _day(20), "oocytes_in": 20, "mature_oocytes_out": 16})
    ivf = client.post("/ivf-batches/", headers=auth_headers, json={
        "opu_id": opu_id, "ivm_batch_id": ivm.json()["ivm_batch_id"], "ivf_date": _day(21), "oocytes_used": 8,
        "order_line_id": second.line_id})
    assert ivf.status_code == 201, ivf.text
    keys = {s["key"] for s in order_handoffs.steps(db_session, admin_org_id, date.today())}
    assert f"ivf:{opu_id}:{second.line_id}" not in keys and f"ivf:{opu_id}" in keys

    # An edit that leaves the donors keeps each one's line.
    edited = client.put(f"/opu-sessions/{opu_id}", headers=auth_headers, params={"version": made.json()["version"]},
                        json={"notes": "pooled for two clients"})
    assert edited.status_code == 200, edited.text
    assert {d["donor_id"]: d["order_line_id"] for d in edited.json()["donors"]}[second_cow.donor_id] == second.line_id


# ── #18: old overdue treatment steps are folded below today's work, and closed together with one reason ─────────────
def test_18_old_steps_are_folded_and_closed_together(client, auth_headers, db_session, admin_org_id):
    org, today = admin_org_id, date.today()
    protocol = Protocol(organization_id=org, name="Old protocol")
    old_cow, new_cow = Recipient(organization_id=org, tag_id="OLD-1"), Recipient(organization_id=org, tag_id="NEW-1")
    db_session.add_all([protocol, old_cow, new_cow])
    db_session.flush()
    db_session.add_all([
        ProtocolStep(organization_id=org, protocol_id=protocol.protocol_id, day_offset=0, step_name="CIDR in"),
        ProtocolStep(organization_id=org, protocol_id=protocol.protocol_id, day_offset=9, step_name="Transfer",
                     is_transfer_day=True)])
    old = SynchronizationEnrollment(organization_id=org, recipient_id=old_cow.recipient_id,
                                    protocol_id=protocol.protocol_id, start_date=today - timedelta(days=60), status="Active")
    new = SynchronizationEnrollment(organization_id=org, recipient_id=new_cow.recipient_id,
                                    protocol_id=protocol.protocol_id, start_date=today - timedelta(days=1), status="Active")
    cycle = InseminationCycle(organization_id=org, animal_tag="OLD-AI", decision="Not recorded",
                              protocol_id=protocol.protocol_id, protocol_start_date=today - timedelta(days=60))
    db_session.add_all([old, new, cycle])
    db_session.flush()

    body = client.get("/vet/worklist", headers=auth_headers).json()
    steps = body["treatments"]
    assert [s["old"] for s in steps if s["recipient_tag"] == "OLD-1"] == [True, True]
    assert not any(s["old"] for s in steps if s["recipient_tag"] == "NEW-1")
    first_old = next(i for i, s in enumerate(steps) if s["old"])
    assert all(s["old"] for s in steps[first_old:])  # today's work first, the old after it
    assert body["windows"]["old_after_days"] == 14
    assert all(s["old"] for s in body["insemination_steps"] if s["animal_tag"] == "OLD-AI")

    closed = client.post("/vet/worklist/close-old", headers=auth_headers, json={
        "reason": "Imported cycles, never followed up", "enrollment_ids": [old.enrollment_id, 999999],
        "cycle_ids": [cycle.cycle_id]})
    assert closed.status_code == 200, closed.text
    answer = closed.json()
    assert (answer["closed_enrollments"], answer["closed_cycles"]) == (1, 1)
    assert [r["id"] for r in answer["refused"]] == [999999]
    db_session.expire_all()
    assert (old.status, old.outcome, old.outcome_reason) == ("Completed", "Not transferred",
                                                             "Imported cycles, never followed up")
    assert (cycle.decision, cycle.decision_reason) == ("Protocol stopped", "Imported cycles, never followed up")
    body = client.get("/vet/worklist", headers=auth_headers).json()
    assert not any(s["recipient_tag"] == "OLD-1" for s in body["treatments"])
    assert client.post("/vet/worklist/close-old", headers=auth_headers,
                       json={"reason": "x", "cycle_ids": [cycle.cycle_id]}).status_code == 422  # a reason is given
