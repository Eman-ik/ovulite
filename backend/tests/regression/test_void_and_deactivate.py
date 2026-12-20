"""Regression: void instead of delete, deactivate instead of delete (migration 026, PLAN step 3.2, DEC-98;
SRS FR2.13, FR2.47, DR-12, DR-34).

Every delete removed the row for good (QA 1 November: a deleted technician answered 404). Now a record that history
refers to is deactivated, and a clinical record entered in error is voided with a reason: kept, shown to
administrators, and left out of every list, count, statistic and export.
"""
from datetime import date, timedelta

import pytest

from app.models import AuditEvent, Embryo, ETTransfer, InseminationCycle, PregnancyCheck
from tests.et_numbers import next_et_number

from .two_organizations import add_user, headers, login

TODAY = date.today()
REASON = {"reason": "entered twice by mistake"}


def _recipient(client, h):
    return client.post("/recipients/", headers=h, json={"tag_id": f"VOID-{next_et_number()}"}).json()["recipient_id"]


def _transfer(client, h, et_number=None, **fields):
    body = {"et_number": et_number or next_et_number(), "et_date": (TODAY - timedelta(days=40)).isoformat(),
            "recipient_id": _recipient(client, h), **fields}
    created = client.post("/transfers/", headers=h, json=body)
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.parametrize("path,body,key", [
    ("/donors/", {"tag_id": "DEACT-D"}, "donor_id"), ("/sires/", {"name": "DEACT-S"}, "sire_id"),
    ("/recipients/", {"tag_id": "DEACT-R"}, "recipient_id"), ("/protocols/", {"name": "DEACT-P"}, "protocol_id"),
    ("/technicians/", {"name": "DEACT-T"}, "technician_id"),
])
def test_fr2_13_a_record_history_refers_to_is_deactivated_not_deleted(client, auth_headers, path, body, key):
    created = client.post(path, headers=auth_headers, json=body)
    assert created.status_code == 201, created.text
    record_id = created.json()[key]
    assert client.delete(f"{path}{record_id}", headers=auth_headers).status_code == 204
    kept = client.get(f"{path}{record_id}", headers=auth_headers)
    assert kept.status_code == 200 and kept.json()["active"] is False
    back = client.put(f"{path}{record_id}", headers=auth_headers, json={"active": True})
    assert back.status_code == 200 and back.json()["active"] is True


def test_fr2_47_a_voided_transfer_needs_a_reason_and_leaves_every_list(client, auth_headers, db_session, admin_org_id):
    t = _transfer(client, auth_headers)
    before = client.get("/transfers/", headers=auth_headers).json()["total"]
    assert client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers).status_code == 422
    assert client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params={"reason": "  "}).status_code == 422
    assert client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON).status_code == 204
    assert client.get("/transfers/", headers=auth_headers).json()["total"] == before - 1
    assert client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers).status_code == 404
    assert client.get("/transfers/", headers=auth_headers, params={"et_number": t["et_number"]}).json()["total"] == 0
    # Kept, with when, by whom and why, and shown to administrators who ask.
    shown = client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers, params={"include_voided": True})
    assert shown.status_code == 200 and shown.json()["void_reason"] == REASON["reason"] and shown.json()["voided_at"]
    listed = client.get("/admin/voided", headers=auth_headers).json()["items"]
    assert {"kind": "transfer", "id": t["transfer_id"], "label": f"ET {t['et_number']}", "voided_by": "admin",
            "reason": REASON["reason"]}.items() <= next(i for i in listed if i["id"] == t["transfer_id"]).items()
    row = db_session.query(ETTransfer).execution_options(include_voided=True).filter_by(
        transfer_id=t["transfer_id"]).one()
    assert row.voided_at is not None
    audit = db_session.query(AuditEvent).filter_by(event_type="record.updated", target_type="et_transfer",
                                                   target_id=str(t["transfer_id"])).all()
    assert any("void_reason" in (a.detail or {}).get("changed_fields", []) for a in audit)


def test_only_administrators_see_voided_records(client, auth_headers, db_session, admin_org_id):
    t = _transfer(client, auth_headers)
    client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON)
    add_user(db_session, admin_org_id, "void_vet", "veterinarian")
    vet = headers(login(client, "void_vet"))
    assert client.get(f"/transfers/{t['transfer_id']}", headers=vet, params={"include_voided": True}).status_code == 403
    assert client.get("/admin/voided", headers=vet).status_code == 403


def test_a_voided_transfer_frees_its_embryo_and_its_et_number_and_voids_its_checks(client, auth_headers, db_session):
    embryo = client.post("/embryos/", headers=auth_headers,
                         json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"}).json()["embryo_id"]
    t = _transfer(client, auth_headers, embryo_id=embryo)
    check = client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=auth_headers,
                        json={"check_date": (TODAY - timedelta(days=5)).isoformat(), "result": "Open"})
    assert check.status_code == 201, check.text
    assert client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON).status_code == 204
    db_session.expire_all()
    assert db_session.get(Embryo, embryo).status == "Transferable"
    checks = db_session.query(PregnancyCheck).execution_options(include_voided=True).filter_by(
        transfer_id=t["transfer_id"]).all()
    assert checks and all(c.voided_at is not None for c in checks)
    # The record entered correctly can take the same ET number.
    _transfer(client, auth_headers, et_number=t["et_number"], embryo_id=embryo)


def test_a_voided_record_leaves_the_figures_and_exports(client, auth_headers):
    _transfer(client, auth_headers)  # another transfer, so the figures exist once the first is voided
    t = _transfer(client, auth_headers)
    funnel = lambda: client.get("/analytics/funnel", headers=auth_headers).json()["stages"][0]["count"]  # noqa: E731
    rows = lambda: client.get("/reports/export/transfers", headers=auth_headers).text.count("\n")  # noqa: E731
    transferred, lines = funnel(), rows()
    client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON)
    assert funnel() == transferred - 1 and rows() == lines - 1


def test_a_record_others_stand_on_is_not_voided_under_them(client, auth_headers):
    # The transfer is 40 days ago; its fresh embryo is then seven days old (FR4.13).
    opu_day, ivf_day = ((TODAY - timedelta(days=days)).isoformat() for days in (48, 47))
    donor = client.post("/donors/", headers=auth_headers, json={"tag_id": f"VOID-D-{next_et_number()}"}).json()
    session = client.post("/opu-sessions/", headers=auth_headers,
                          json={"donor_id": donor["donor_id"], "opu_date": opu_day}).json()
    ivm = client.post(f"/lab/opu-sessions/{session['opu_id']}/ivm-batches", headers=auth_headers,
                      json={"ivm_date": opu_day})
    assert ivm.status_code == 201, ivm.text
    batch = client.post("/ivf-batches/", headers=auth_headers,
                        json={"opu_id": session["opu_id"], "ivf_date": ivf_day,
                              "ivm_batch_id": ivm.json()["ivm_batch_id"]})
    assert batch.status_code == 201, batch.text
    embryo = client.post("/embryos/", headers=auth_headers, json={
        "stage": 7, "grade": 1, "status": "Transferable", "ivf_batch_id": batch.json()["ivf_batch_id"],
        "opu_id": session["opu_id"]})
    assert embryo.status_code == 201, embryo.text
    t = _transfer(client, auth_headers, embryo_id=embryo.json()["embryo_id"])
    for path in (f"/embryos/{embryo.json()['embryo_id']}", f"/ivf-batches/{batch.json()['ivf_batch_id']}",
                 f"/opu-sessions/{session['opu_id']}"):
        refused = client.delete(path, headers=auth_headers, params=REASON)
        assert refused.status_code == 409 and "void" in refused.json()["detail"], (path, refused.text)
    # Voided from the top down, each goes once nothing stands on it.
    for path in (f"/transfers/{t['transfer_id']}", f"/embryos/{embryo.json()['embryo_id']}",
                 f"/ivf-batches/{batch.json()['ivf_batch_id']}", f"/opu-sessions/{session['opu_id']}"):
        assert client.delete(path, headers=auth_headers, params=REASON).status_code == 204, path


def test_a_transfer_with_a_recorded_calving_is_not_voided(client, auth_headers):
    t = _transfer(client, auth_headers)
    calving = client.post(f"/vet/transfers/{t['transfer_id']}/calving", headers=auth_headers,
                          json={"outcome": "Abortion", "recorded_as": "Abort 120 days"})
    assert calving.status_code == 201, calving.text
    refused = client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON)
    assert refused.status_code == 409 and "calving" in refused.text


def test_a_voided_check_no_longer_sets_the_first_check_result(client, auth_headers):
    t = _transfer(client, auth_headers)
    check = client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=auth_headers,
                        json={"check_date": (TODAY - timedelta(days=5)).isoformat(), "result": "Pregnant"}).json()
    assert client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers).json()["pc1_result"] == "Pregnant"
    voided = client.delete(f"/vet/pregnancy-checks/{check['check_id']}", headers=auth_headers, params=REASON)
    assert voided.status_code == 204, voided.text
    assert client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers).json()["pc1_result"] is None


def test_the_right_check_can_be_entered_on_the_date_of_a_voided_one(client, auth_headers):
    """One live check per transfer per day (a partial unique index): a voided check does not block the right one."""
    t = _transfer(client, auth_headers)
    path, day = f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", (TODAY - timedelta(days=5)).isoformat()
    wrong = client.post(path, headers=auth_headers, json={"check_date": day, "result": "Open"}).json()
    assert client.post(path, headers=auth_headers, json={"check_date": day, "result": "Pregnant"}).status_code == 409
    client.delete(f"/vet/pregnancy-checks/{wrong['check_id']}", headers=auth_headers, params=REASON)
    right = client.post(path, headers=auth_headers, json={"check_date": day, "result": "Pregnant"})
    assert right.status_code == 201, right.text
    assert client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers).json()["pc1_result"] == "Pregnant"
    assert client.post(path, headers=auth_headers, json={"check_date": day, "result": "Open"}).status_code == 409


@pytest.mark.parametrize("kind", ["voided transfer", "insemination cycle"])
def test_a_site_that_records_still_point_at_is_hidden_not_deleted(client, auth_headers, db_session, admin_org_id, kind):
    """A voided transfer and an insemination cycle keep pointing at their site: deleting it would break them."""
    site = client.post("/laboratories/", headers=auth_headers, json={"name": f"VOID-SITE-{next_et_number()}"})
    assert site.status_code == 201, site.text
    lab = site.json()["laboratory_id"]
    if kind == "voided transfer":
        t = _transfer(client, auth_headers, laboratory_id=lab)
        assert client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params=REASON).status_code == 204
        counted = "transfers"
    else:
        db_session.add(InseminationCycle(organization_id=admin_org_id, animal_tag="VOID-AI", laboratory_id=lab))
        db_session.flush()
        counted = "inseminations"
    assert client.get(f"/laboratories/{lab}/usage", headers=auth_headers).json()[counted] == 1
    assert client.delete(f"/laboratories/{lab}", headers=auth_headers).status_code == 204
    kept = client.get(f"/laboratories/{lab}", headers=auth_headers)
    assert kept.status_code == 200 and kept.json()["active"] is False


def test_a_protocol_step_with_only_voided_treatments_is_not_deleted(client, auth_headers):
    protocol = client.post("/protocols/", headers=auth_headers, json={"name": f"VOID-P-{next_et_number()}"}).json()
    step = client.post(f"/vet/protocols/{protocol['protocol_id']}/steps", headers=auth_headers,
                       json={"day_offset": 0, "step_name": "GnRH"})
    assert step.status_code == 201, step.text
    t = _transfer(client, auth_headers)
    log = client.post("/protocol-logs/", headers=auth_headers, json={
        "transfer_id": t["transfer_id"], "protocol_id": protocol["protocol_id"], "step_id": step.json()["step_id"],
        "step_date": (TODAY - timedelta(days=50)).isoformat()})
    assert log.status_code == 201, log.text
    assert client.delete(f"/protocol-logs/{log.json()['log_id']}", headers=auth_headers, params=REASON).status_code == 204
    refused = client.delete(f"/vet/protocol-steps/{step.json()['step_id']}", headers=auth_headers)
    assert refused.status_code == 409 and "voided ones included" in refused.text
