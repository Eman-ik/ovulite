"""Regression: nothing in an order's pipeline can get stuck (owner, 12 December 2026; DEC-180).

1. **Freezing.** A fresh embryo becomes Frozen only by its freezing (``POST /embryos/{id}/freeze``), which records the
   day, how and by whom and works out the storage end from its order; an order that stores none of its embryos refuses
   it. A raw status change to Frozen is refused, and a straw is given only to a frozen embryo.
2. **A round that ends in the laboratory.** An OPU recorded with no oocyte recovered or none viable, or matured with
   none mature, and an IVF batch recorded with none cleaved or no blastocyst, close their step; the shortfall can then
   be made up at once.
3. **Each donor's OPU.** An order with a line per donor asks for each donor's OPU until a session of that donor (a
   pooled one counts for each of its donors) serves it; the shortfall waits while one is still to come.
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder
from app.models.embryo import Embryo
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.services.embryo_bank import add_months

from ..et_numbers import next_et_number
from .test_order_progress import _client, _line, _order
from .two_organizations import add_user, headers, login

TODAY = date.today()


def _fresh(db_session, org, **fields):
    embryo = Embryo(organization_id=org, origin="Brought in", status="Transferable", fresh_or_frozen="Fresh", **fields)
    db_session.add(embryo)
    db_session.flush()
    return embryo


def _place(client, h):
    made = client.post("/storage-locations/", headers=h,
                       json={"tank": f"FRZ-{next_et_number()}", "canister": "A", "cane": "1", "position": "1"})
    assert made.status_code == 201, made.text
    return made.json()["location_id"]


def _freeze(client, h, embryo_id, expected=200, **body):
    answer = client.post(f"/embryos/{embryo_id}/freeze", headers=h,
                         json={"freezing_date": TODAY.isoformat(), **body})
    assert answer.status_code == expected, answer.text
    return answer.json()


def test_an_embryo_is_frozen_by_its_freezing_record_only(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "freeze_lab", "embryologist")
    add_user(db_session, admin_org_id, "freeze_vet", "veterinarian")
    lab, vet = headers(login(client, "freeze_lab")), headers(login(client, "freeze_vet"))
    embryo = _fresh(db_session, admin_org_id)
    place = _place(client, auth_headers)

    # No status alone, and no straw for a fresh embryo.
    raw = client.patch(f"/lab/embryos/{embryo.embryo_id}/status", headers=lab, json={"status": "Frozen"})
    assert raw.status_code == 409 and "freezing record" in raw.json()["detail"]
    straw = client.post(f"/embryos/{embryo.embryo_id}/moves", headers=lab,
                        json={"to_location_id": place, "moved_on": TODAY.isoformat()})
    assert straw.status_code == 409 and "freeze it first" in straw.json()["detail"]

    # The laboratory freezes; the veterinarian does not; a day in the future is refused.
    _freeze(client, vet, embryo.embryo_id, 403)
    _freeze(client, lab, embryo.embryo_id, 422, freezing_date=(TODAY + timedelta(days=1)).isoformat())
    record = _freeze(client, lab, embryo.embryo_id, freezing_method="Vitrification", straw_label="S-1")
    assert (record["status"], record["fresh_or_frozen"], record["freezing_date"], record["freezing_method"],
            record["straw_label"], record["location"]) == (
        "Frozen", "Frozen", TODAY.isoformat(), "Vitrification", "S-1", "location not recorded")
    assert "already frozen" in _freeze(client, lab, embryo.embryo_id, 409)["detail"]

    # Then it takes a straw.
    placed = client.post(f"/embryos/{embryo.embryo_id}/moves", headers=lab,
                         json={"to_location_id": place, "moved_on": TODAY.isoformat()})
    assert placed.status_code == 201, placed.text


def test_freezing_follows_the_order_storage(client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    none = _order(client, auth_headers, farm.client_id, storage_months=0)
    none_line = _line(client, auth_headers, none["order_id"])["lines"][0]["line_id"]
    kept = _order(client, auth_headers, farm.client_id, storage_months=12)
    kept_line = _line(client, auth_headers, kept["order_id"])["lines"][0]["line_id"]
    for o in (none, kept):  # DEC-192: an order's embryos are frozen while it is In progress
        db_session.get(ClientOrder, o["order_id"]).status = "In progress"
    db_session.flush()

    refused = _freeze(client, auth_headers, _fresh(db_session, admin_org_id, order_line_id=none_line).embryo_id, 409)
    assert "no storage (0 months)" in refused["detail"]
    day = TODAY - timedelta(days=2)
    frozen = _freeze(client, auth_headers, _fresh(db_session, admin_org_id, order_line_id=kept_line).embryo_id,
                     freezing_date=day.isoformat())
    assert frozen["storage_end_date"] == add_months(day, 12).isoformat() and frozen["owner"] == "Order Farm"

    thawed = _fresh(db_session, admin_org_id)
    thawed.status = "Thawed"
    db_session.flush()
    assert "cannot be frozen" in _freeze(client, auth_headers, thawed.embryo_id, 409)["detail"]


def _order_with_line(client, h, db_session, org, **fields):
    farm = _client(db_session, org)
    order = _order(client, h, farm.client_id, pregnancies_ordered=1, **fields)
    return order, _line(client, h, order["order_id"])["lines"][0]["line_id"]


def _steps(client, h, order_id, kind):
    return [r for r in client.get("/vet/worklist", headers=h).json()["order_steps"]
            if r["order_id"] == order_id and r["step"] == kind]


def test_a_round_that_gives_nothing_closes_its_step(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    order, line = _order_with_line(client, h, db_session, admin_org_id)
    oid = order["order_id"]
    db_session.get(ClientOrder, oid).status = "In progress"

    # An OPU with oocytes still waits for its IVF; one recorded with none recovered does not.
    waiting = OPUSession(organization_id=admin_org_id, opu_date=TODAY, order_line_id=line, oocytes_recovered=6)
    empty = OPUSession(organization_id=admin_org_id, opu_date=TODAY, order_line_id=line, oocytes_recovered=0)
    db_session.add_all([waiting, empty])
    db_session.flush()
    keys = {r["key"] for r in _steps(client, h, oid, "ivf")}
    assert keys == {f"ivf:{waiting.opu_id}"}
    assert "Record 0 mature oocytes" in _steps(client, h, oid, "ivf")[0]["detail"]

    # Matured with none mature: closed too. The shortfall no longer waits for the laboratory.
    db_session.add(IVMBatch(organization_id=admin_org_id, opu_id=waiting.opu_id, ivm_date=TODAY, oocytes_in=6,
                            mature_oocytes_out=0))
    db_session.flush()
    assert not _steps(client, h, oid, "ivf")
    sf = client.get(f"/orders/{oid}", headers=h).json()["follow_up"]["shortfall"]
    assert (sf["laboratory_busy"], sf["needs_choice"], sf["ended_rounds"]) == (False, True, 2)

    # An IVF batch with no blastocyst closes its embryos step; one not counted yet still waits.
    order2, line2 = _order_with_line(client, h, db_session, admin_org_id)
    db_session.get(ClientOrder, order2["order_id"]).status = "In progress"
    opu = OPUSession(organization_id=admin_org_id, opu_date=TODAY - timedelta(days=8), order_line_id=line2,
                     oocytes_recovered=8)
    db_session.add(opu)
    db_session.flush()
    none = IVFBatch(organization_id=admin_org_id, opu_id=opu.opu_id, ivf_date=TODAY - timedelta(days=7),
                    order_line_id=line2, oocytes_used=4, cleaved_embryos=3, blastocysts=0)
    counting = IVFBatch(organization_id=admin_org_id, opu_id=opu.opu_id, ivf_date=TODAY - timedelta(days=7),
                        order_line_id=line2, oocytes_used=4)
    db_session.add_all([none, counting])
    db_session.flush()
    assert {r["key"] for r in _steps(client, h, order2["order_id"], "embryos")} == {f"embryos:{counting.ivf_batch_id}"}
    counting.cleaved_embryos = 0
    db_session.flush()
    assert not _steps(client, h, order2["order_id"], "embryos")
    sf = client.get(f"/orders/{order2['order_id']}", headers=h).json()["follow_up"]["shortfall"]
    assert sf["needs_choice"] and sf["ended_rounds"] == 2


def test_each_donor_line_is_its_own_first_opu(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    add_user(db_session, admin_org_id, "donor_lines_vet", "veterinarian")
    vet = headers(login(client, "donor_lines_vet"))
    farm = _client(db_session, admin_org_id)
    tags = [f"DL-{next_et_number()}" for _ in range(3)]
    order = _order(client, h, farm.client_id, pregnancies_ordered=2, purpose="Embryo transfer", donor_supplied_by="Client",
                   client_farm=f"Lines farm {next_et_number()}", client_donors=tags)
    oid = order["order_id"]
    detail = client.get(f"/orders/{oid}", headers=h).json()
    assert detail["status"] == "New"
    donors = [{"donor_id": line["donor_id"], "tag_id": line["donor_tag"]} for line in detail["lines"]]
    lines = {line["donor_id"]: line["line_id"] for line in detail["lines"]}
    started = client.post(f"/orders/{oid}/start", headers=h, params={"version": detail["version"]},
                          json={"planned_start_on": TODAY.isoformat()})
    assert started.status_code == 200, started.text

    def to_start():
        rows = client.get("/vet/worklist", headers=h).json()["orders_to_start"]
        return {r["line_id"]: r for r in rows if r["order_id"] == oid}

    rows = to_start()
    assert set(rows) == set(lines.values())
    first = rows[lines[donors[0]["donor_id"]]]
    assert first["donors"] == [donors[0]["tag_id"]] and first["link"].startswith(f"/opu/new?line={first['line_id']}&")
    bell = {a["key"] for a in client.get("/notifications/orders", headers=vet).json()["alerts"]}
    assert {f"start:{oid}:{line}" for line in lines.values()} <= bell

    # The first donor's OPU serves its line only; the order is not short while the others are still to come.
    db_session.add(OPUSession(organization_id=admin_org_id, opu_date=TODAY, donor_id=donors[0]["donor_id"],
                              order_line_id=lines[donors[0]["donor_id"]], oocytes_recovered=0))
    db_session.flush()
    assert set(to_start()) == {lines[donors[1]["donor_id"]], lines[donors[2]["donor_id"]]}
    assert client.get(f"/orders/{oid}", headers=h).json()["follow_up"]["shortfall"] is None

    # A pooled session of the other two, written on one line, serves both.
    pooled = OPUSession(organization_id=admin_org_id, opu_date=TODAY, order_line_id=lines[donors[1]["donor_id"]],
                        oocytes_recovered=0)
    db_session.add(pooled)
    db_session.flush()
    db_session.add_all([OPUSessionDonor(organization_id=admin_org_id, opu_id=pooled.opu_id, donor_id=donors[1]["donor_id"], position=1),
                        OPUSessionDonor(organization_id=admin_org_id, opu_id=pooled.opu_id, donor_id=donors[2]["donor_id"], position=2)])
    db_session.flush()
    assert to_start() == {}
    # Every round gave nothing: the administrators are asked how the order is made up.
    sf = client.get(f"/orders/{oid}", headers=h).json()["follow_up"]["shortfall"]
    assert sf["needs_choice"] and sf["short"] == 2
