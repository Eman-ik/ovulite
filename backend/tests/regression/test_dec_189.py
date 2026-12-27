"""Where each line of an order stands, step by step, with when and who (the review's item 14, DEC-189)."""
from __future__ import annotations

from datetime import date

from app.models.embryo_observation import EmbryoObservation
from app.models.et_transfer import ETTransfer

from ..et_numbers import next_et_number
from .test_order_spine import _day, _ok, _order


def _steps(client, h, order_id):
    body = _ok(client.get(f"/orders/{order_id}/steps", headers=h), 200)
    return {s["key"]: s for s in body["lines"][0]["steps"]}


def test_a_line_shows_each_step_done_now_or_waiting_with_when_and_who(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    oid, line = order["order_id"], order["lines"][0]["line_id"]
    steps = _steps(client, h, oid)
    assert list(steps) == ["order", "opu", "ivf", "embryos", "transfer", "first_check", "second_check", "handover"]
    assert steps["order"]["state"] == "done" and steps["order"]["detail"] == order["code"]
    assert (steps["opu"]["state"], steps["ivf"]["state"]) == ("now", "waiting")

    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STP-{next_et_number()}"}))
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(10),
                                                             "oocytes_recovered": 20, "order_line_id": line}))
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h,
                          json={"ivm_date": _day(10), "oocytes_in": 20, "mature_oocytes_out": 18}))
    steps = _steps(client, h, oid)
    assert steps["opu"]["state"] == "done" and steps["opu"]["on"] == _day(10)
    assert steps["opu"]["who"] and steps["opu"]["detail"] == "1 session, 20 oocytes recovered"
    assert (steps["ivf"]["state"], steps["ivf"]["detail"]) == ("now", "IVM recorded; IVF to record")

    ivf = _ok(client.post("/ivf-batches/", headers=h, json={"opu_id": opu["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                            "ivf_date": _day(9), "oocytes_used": 18, "cleaved_embryos": 10,
                                                            "blastocysts": 4}))
    embryo = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos", headers=h,
                             json={"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}]}))[0]
    steps = _steps(client, h, oid)
    assert [steps[k]["state"] for k in ("ivf", "embryos", "transfer")] == ["done", "done", "now"]
    assert steps["embryos"]["detail"] == "1 embryo, day not recorded"
    assert steps["embryos"]["on"] is None  # a fresh embryo has no day of its own; the day it was typed in is not one
    # Its first look gives the step its day (DEC-192).
    db_session.add(EmbryoObservation(organization_id=admin_org_id, embryo_id=embryo["embryo_id"],
                                     observation_date=date.fromisoformat(_day(2)), day_number=7, stage=7, grade=1))
    db_session.flush()
    steps = _steps(client, h, oid)
    assert (steps["embryos"]["on"], steps["embryos"]["detail"]) == (_day(2), "1 embryo")

    # The transfer, then a first check: the second waits for it.
    transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=date.fromisoformat(_day(2)),
                          embryo_id=embryo["embryo_id"], order_line_id=line, pc1_result="Pregnant", pc1_date=date.fromisoformat(_day(0)))
    db_session.add(transfer)
    db_session.flush()
    steps = _steps(client, h, oid)
    assert steps["transfer"]["state"] == "done"
    assert (steps["first_check"]["state"], steps["first_check"]["detail"]) == ("done", "1 of 1 checked, 1 pregnant")
    assert steps["first_check"]["on"] == _day(0)  # the check's own day
    assert steps["second_check"]["state"] == "now" and steps["handover"]["state"] == "waiting"

    # Not pregnant at the first check: this line has nothing to confirm, but the order still needs its pregnancy, so the
    # steps stay open and say how many the order has (DEC-204); before, they ended here.
    transfer.pc1_result = "Open"
    db_session.flush()
    steps = _steps(client, h, oid)
    assert (steps["second_check"]["state"], steps["handover"]["state"]) == ("now", "waiting")
    assert steps["second_check"]["detail"] == "The order: 0 of 1 confirmed"


def test_an_opu_with_no_usable_oocyte_ends_the_ivf_step(client, auth_headers):
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STQ-{next_et_number()}"}))
    _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(3),
                                                       "oocytes_recovered": 0, "order_line_id": order["lines"][0]["line_id"]}))
    steps = _steps(client, h, order["order_id"])
    assert (steps["ivf"]["state"], steps["ivf"]["detail"]) == ("ended", "No usable oocyte from the OPU")
    assert steps["embryos"]["state"] == "now"


def test_a_blank_oocyte_count_is_not_called_0(client, auth_headers):
    # A count not recorded is not 0 (DEC-180): the OPU says so, and the IVF step is still to come.
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    donor = _ok(client.post("/donors/", headers=h, json={"tag_id": f"STB-{next_et_number()}"}))
    _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(3),
                                                       "order_line_id": order["lines"][0]["line_id"]}))
    steps = _steps(client, h, order["order_id"])
    assert steps["opu"]["detail"] == "1 session, oocytes not recorded"
    assert steps["ivf"]["state"] == "now"


def test_an_insemination_line_has_its_own_steps(client, auth_headers):
    order = _order(client, auth_headers, purpose="Insemination")
    steps = _steps(client, auth_headers, order["order_id"])
    assert list(steps) == ["order", "insemination", "first_check", "second_check", "handover"]
    assert steps["insemination"]["state"] == "now"
