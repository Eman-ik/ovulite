"""Everything follows a new record (the Must gaps, step 20; asked for on 20 November: "if I add anything new, everything
should update accordingly, oocytes, IVM, everything").

One case is built through the API, record by record, as the lab and the veterinarian would: an OPU session with its
oocytes, their grading, an IVM batch, an IVF batch, fresh embryos, a transfer and its pregnancy check. After each, the
figures every screen draws from are read again and must have moved: the dashboard's laboratory figures, the batch's
rates, the processing page, the inventory, the donor's summary, the embryo's timeline, the worklist, the case history,
the analytics funnel and the public results. Nothing is cached past a change, and nothing is read from a file.
"""
from datetime import date, timedelta

from tests.et_numbers import next_et_number

# A fresh embryo goes into its recipient on day 7 after its IVF (FR4.13), so the chain's dates follow the transfer's.
ET_DAY = date.today() - timedelta(days=30)
IVF_DAY = (ET_DAY - timedelta(days=7)).isoformat()
OPU_DAY = (ET_DAY - timedelta(days=8)).isoformat()
WINDOW = {"date_from": (ET_DAY - timedelta(days=60)).isoformat(), "date_to": date.today().isoformat()}


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def _kpi(client, h, key):
    kpis = _ok(client.get("/dashboard/kpis", params=WINDOW, headers=h))["kpis"]
    return next((k["value"] for k in kpis if k["key"] == key), "absent")


def _transferred(client, h) -> int:
    """The analytics funnel's first stage; an organization with no transfer has no funnel yet (404)."""
    response = client.get("/analytics/funnel", headers=h)
    return 0 if response.status_code == 404 else _ok(response)["stages"][0]["count"]


def test_every_screen_follows_each_new_record(client, auth_headers):
    h = auth_headers
    donor = _ok(client.post("/donors/", json={"tag_id": "PROP-D1"}, headers=h), 201)["donor_id"]
    sire = _ok(client.post("/sires/", json={"name": "PROP-S1"}, headers=h), 201)["sire_id"]
    before_recovered = _kpi(client, h, "oocytes_recovered") or 0
    before_inventory = _ok(client.get("/lab/inventory", headers=h))["total"]
    before_public = _ok(client.get("/public/results"))
    before_funnel = _transferred(client, h)

    # 1. The OPU session and its oocytes
    opu = _ok(client.post("/opu-sessions/", json={"donor_id": donor, "opu_date": OPU_DAY, "oocytes_recovered": 20},
                          headers=h), 201)["opu_id"]
    assert _kpi(client, h, "oocytes_recovered") == before_recovered + 20
    summary = _ok(client.get(f"/lab/donors/{donor}/summary", headers=h))
    assert (summary["opu_sessions"], summary["oocytes_recovered_total"]) == (1, 20)

    # 2. Their grading
    graded = _ok(client.patch(f"/lab/opu-sessions/{opu}/oocyte-grades",
                              json={"grade_a_oocytes": 9, "grade_b_oocytes": 6, "grade_c_oocytes": 3,
                                    "degenerated_oocytes": 2}, headers=h))
    assert graded["graded_total"] == 20 and graded["ungraded"] == 0

    # 3. Maturation
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu}/ivm-batches",
                          json={"ivm_date": OPU_DAY, "oocytes_in": 15, "mature_oocytes_out": 12}, headers=h), 201)
    processing = _ok(client.get(f"/lab/opu-sessions/{opu}/processing", headers=h))
    assert [b["ivm_batch_id"] for b in processing["ivm_batches"]] == [ivm["ivm_batch_id"]]

    # 4. Fertilization and culture
    ivf = _ok(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": ivm["ivm_batch_id"], "sire_id": sire,
                                                 "ivf_date": IVF_DAY, "oocytes_used": 10, "mature_oocytes": 10,
                                                 "cleaved_embryos": 8, "blastocysts": 4}, headers=h), 201)
    assert (ivf["cleavage_rate"], ivf["blastocyst_rate"]) == (0.8, 0.4)
    assert _kpi(client, h, "cleavage_rate") not in (None, "absent")
    assert _kpi(client, h, "blastocyst_rate") not in (None, "absent")

    # 5. The embryos, by hand, with the batch's lineage
    embryos = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos", json={"embryos": [
        {"stage": 7, "grade": 1, "status": "Transferable"}, {"stage": 6, "grade": 2}]}, headers=h), 201)
    assert _ok(client.get("/lab/inventory", headers=h))["total"] == before_inventory + 2
    timeline = _ok(client.get(f"/lab/embryos/{embryos[0]['embryo_id']}/timeline", headers=h))
    assert (timeline["donor_tag"], timeline["sire_name"]) == ("PROP-D1", "PROP-S1")
    assert _ok(client.get(f"/lab/donors/{donor}/summary", headers=h))["embryos"] == 2

    # 6. The transfer
    recipient = _ok(client.post("/recipients/", json={"tag_id": "PROP-R1"}, headers=h), 201)["recipient_id"]
    transfer = _ok(client.post("/transfers/", json={"et_number": next_et_number(), "recipient_id": recipient,
                                                    "et_date": ET_DAY.isoformat(),
                                                    "embryo_id": embryos[0]["embryo_id"]}, headers=h), 201)
    tid = transfer["transfer_id"]
    assert _ok(client.get(f"/embryos/{embryos[0]['embryo_id']}", headers=h))["status"] == "Transferred"
    assert _ok(client.get("/public/results"))["transfers_total"] == before_public["transfers_total"] + 1
    assert _transferred(client, h) == before_funnel + 1
    assert [c["kind"] for c in _ok(client.get("/vet/worklist", headers=h))["checks"] if c["transfer_id"] == tid] == ["first"]
    kinds = [e["kind"] for e in _ok(client.get(f"/case-timeline/{tid}/timeline", headers=h))["events"]]
    assert {"opu", "ivm", "ivf", "transfer"} <= set(kinds), kinds
    assert _ok(client.get(f"/lab/donors/{donor}/summary", headers=h))["transfers"] == 1

    # 7. The pregnancy check
    _ok(client.post(f"/vet/transfers/{tid}/pregnancy-checks",
                    json={"check_date": date.today().isoformat(), "result": "Pregnant"}, headers=h), 201)
    after = _ok(client.get("/public/results"))["first_check"]
    assert after["with_result"] == before_public["first_check"]["with_result"] + 1
    assert after["awaiting"] == before_public["first_check"]["awaiting"]
    assert "pregnancy_check" in [e["kind"] for e in _ok(client.get(f"/case-timeline/{tid}/timeline", headers=h))["events"]]
    listed = [c["kind"] for c in _ok(client.get("/vet/worklist", headers=h))["checks"] if c["transfer_id"] == tid]
    assert listed == ["second"], listed  # pregnant at the first check: the second is now what is due
    donor_after = _ok(client.get(f"/lab/donors/{donor}/summary", headers=h))
    assert (donor_after["transfers_with_outcome"], donor_after["pregnancies"]) == (1, 1)
