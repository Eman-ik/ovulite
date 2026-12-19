"""SRS FR3.13 (the Must gaps, step 20): a laboratory record and the records below it stay consistent.

Refused: a count or a date that the records below (or above) would contradict, naming the record. Followed: what an
embryo inherits from its batch (BR3.4) follows a corrected OPU date, donor, sire or OPU session, each change kept as a
correction of the embryo. Before: any of these could be edited, and the embryos kept the old lineage.
"""
from datetime import date

import pytest

from app.models.embryo import Embryo
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.models.record_correction import RecordCorrection

REASON = {"reason": "the sheet was misread"}


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def _refused(response, *words):
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "FR3.13" in detail and all(w in detail for w in words), detail
    return detail


@pytest.fixture
def chain(client, auth_headers):
    h = auth_headers
    d1 = _ok(client.post("/donors/", json={"tag_id": "LC-D1"}, headers=h), 201)["donor_id"]
    d2 = _ok(client.post("/donors/", json={"tag_id": "LC-D2"}, headers=h), 201)["donor_id"]
    s1 = _ok(client.post("/sires/", json={"name": "LC-S1"}, headers=h), 201)["sire_id"]
    s2 = _ok(client.post("/sires/", json={"name": "LC-S2"}, headers=h), 201)["sire_id"]
    opu = _ok(client.post("/opu-sessions/", json={"donor_id": d1, "opu_date": "2026-03-02", "oocytes_recovered": 20},
                          headers=h), 201)["opu_id"]
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu}/ivm-batches",
                          json={"ivm_date": "2026-03-02", "oocytes_in": 15, "mature_oocytes_out": 12}, headers=h), 201)
    ivf = _ok(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": ivm["ivm_batch_id"], "sire_id": s1,
                                                 "ivf_date": "2026-03-03", "oocytes_used": 10, "cleaved_embryos": 8,
                                                 "blastocysts": 3}, headers=h), 201)
    embryos = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos", json={"embryos": [
        {"stage": 7, "grade": 1, "status": "Transferable"}, {"stage": 6, "grade": 2}]}, headers=h), 201)
    return {"d1": d1, "d2": d2, "s1": s1, "s2": s2, "opu": opu, "ivm": ivm["ivm_batch_id"],
            "ivf": ivf["ivf_batch_id"], "embryos": [e["embryo_id"] for e in embryos]}


def test_fr3_13_recovered_cannot_fall_below_what_was_put_to_maturation(client, auth_headers, chain):
    _refused(client.put(f"/opu-sessions/{chain['opu']}", json={"oocytes_recovered": 14}, headers=auth_headers),
             "14 oocytes recovered", "15")
    _ok(client.put(f"/opu-sessions/{chain['opu']}", json={"oocytes_recovered": 15}, headers=auth_headers))


def test_fr3_13_ivm_and_ivf_counts_stay_within_what_came_before(client, auth_headers, chain):
    h, opu, ivm = auth_headers, chain["opu"], chain["ivm"]
    _refused(client.post(f"/lab/opu-sessions/{opu}/ivm-batches", json={"oocytes_in": 6}, headers=h), "recovered 20", "21")
    _ok(client.post(f"/lab/opu-sessions/{opu}/ivm-batches", json={"oocytes_in": 5}, headers=h), 201)
    _refused(client.patch(f"/lab/ivm-batches/{ivm}", json={"mature_oocytes_out": 9}, headers=h), "already use 10")
    _refused(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": ivm, "oocytes_used": 3}, headers=h),
             "matured 12", "13")
    _ok(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": ivm, "oocytes_used": 2}, headers=h), 201)


def test_fr3_13_a_batch_cannot_record_fewer_embryos_than_come_from_it(client, auth_headers, chain):
    h, ivf = auth_headers, chain["ivf"]
    _refused(client.put(f"/ivf-batches/{ivf}", json={"cleaved_embryos": 1, "blastocysts": 1}, headers=h),
             "2 embryos are recorded")
    _refused(client.put(f"/ivf-batches/{ivf}", json={"blastocysts": 1}, headers=h), "2 of its embryos")
    _ok(client.put(f"/ivf-batches/{ivf}", json={"blastocysts": 2}, headers=h))
    _refused(client.post(f"/lab/ivf-batches/{ivf}/embryos", json={"embryos": [{"stage": 7, "grade": 1}]}, headers=h),
             "records 2 blastocysts")
    _refused(client.post("/embryos/", json={"ivf_batch_id": ivf, "stage": 8, "grade": 1}, headers=h),
             "records 2 blastocysts")
    _ok(client.post(f"/lab/ivf-batches/{ivf}/embryos", json={"embryos": [{"stage": 4, "grade": 1}]}, headers=h), 201)


def test_fr3_13_the_dates_keep_their_order(client, auth_headers, db_session, chain):
    h, opu, ivf, embryo = auth_headers, chain["opu"], chain["ivf"], chain["embryos"][0]
    _refused(client.put(f"/opu-sessions/{opu}", json={"opu_date": "2026-03-05"}, params=REASON, headers=h),
             "IVM batch", "IVF batch")
    _refused(client.post(f"/lab/opu-sessions/{opu}/ivm-batches", json={"ivm_date": "2026-03-01"}, headers=h),
             "before its OPU session")
    _refused(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": chain["ivm"], "ivf_date": "2026-03-01"},
                         headers=h), "before its OPU session")
    _ok(client.post(f"/lab/embryos/{embryo}/observations",
                    json={"observation_date": "2026-03-09", "day_number": 7, "stage": 7, "grade": 1}, headers=h), 201)
    _refused(client.put(f"/ivf-batches/{ivf}", json={"ivf_date": "2026-03-10"}, params=REASON, headers=h),
             f"embryo {db_session.get(Embryo, embryo).code} observed on 2026-03-09")  # named by its code (DEC-188)


def test_fr3_13_embryos_follow_a_corrected_opu_date_and_donors(client, auth_headers, db_session, chain):
    h, opu = auth_headers, chain["opu"]
    _ok(client.put(f"/opu-sessions/{opu}", json={"opu_date": "2026-03-01"}, params=REASON, headers=h))
    db_session.expire_all()
    embryos = [db_session.get(Embryo, e) for e in chain["embryos"]]
    assert all(str(e.opu_date) == "2026-03-01" for e in embryos)
    kept = db_session.query(RecordCorrection).filter(RecordCorrection.record_type == "embryo",
                                                     RecordCorrection.field == "opu_date").all()
    assert len(kept) == 2 and all(k.reason == f"Follows OPU session #{opu}: the sheet was misread" for k in kept)

    _ok(client.put(f"/opu-sessions/{opu}", json={"donor_ids": [chain["d1"], chain["d2"]]}, params=REASON, headers=h))
    db_session.expire_all()
    assert all(db_session.get(Embryo, e).donor_id is None for e in chain["embryos"])  # pooled: mixed lineage
    _ok(client.put(f"/opu-sessions/{opu}", json={"donor_ids": [chain["d2"]]}, params=REASON, headers=h))
    db_session.expire_all()
    assert all(db_session.get(Embryo, e).donor_id == chain["d2"] for e in chain["embryos"])


def test_fr3_13_embryos_follow_a_corrected_sire_and_session(client, auth_headers, db_session, chain):
    h, ivf = auth_headers, chain["ivf"]
    _ok(client.put(f"/ivf-batches/{ivf}", json={"sire_id": chain["s2"]}, params=REASON, headers=h))
    db_session.expire_all()
    assert all(db_session.get(Embryo, e).sire_id == chain["s2"] for e in chain["embryos"])

    other = _ok(client.post("/opu-sessions/", json={"donor_id": chain["d2"], "opu_date": "2026-02-27"}, headers=h), 201)
    other_ivm = _ok(client.post(f"/lab/opu-sessions/{other['opu_id']}/ivm-batches", json={"ivm_date": "2026-02-27"},
                                headers=h), 201)
    _ok(client.put(f"/ivf-batches/{ivf}", json={"opu_id": other["opu_id"], "ivm_batch_id": other_ivm["ivm_batch_id"]},
                   params=REASON, headers=h))
    db_session.expire_all()
    for e in (db_session.get(Embryo, e) for e in chain["embryos"]):
        assert (e.opu_id, str(e.opu_date), e.donor_id) == (other["opu_id"], "2026-02-27", chain["d2"])


def test_fr3_13_a_record_imported_inconsistent_stays_editable_in_its_other_fields(client, auth_headers, db_session,
                                                                                  admin_org_id, chain):
    old = OPUSession(organization_id=admin_org_id, donor_id=chain["d1"], opu_date=date(2025, 5, 5), oocytes_recovered=5)
    db_session.add(old)
    db_session.flush()
    db_session.add(IVMBatch(organization_id=admin_org_id, opu_id=old.opu_id, oocytes_in=9))  # more than recovered
    db_session.flush()
    _ok(client.put(f"/opu-sessions/{old.opu_id}", json={"notes": "checked again"}, headers=auth_headers))
    _refused(client.put(f"/opu-sessions/{old.opu_id}", json={"oocytes_recovered": 6}, headers=auth_headers), "9")
