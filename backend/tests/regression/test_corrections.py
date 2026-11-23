"""Regression: a recorded key field changes only with a reason (SRS FR2.46, AT-35; migration 027, PLAN step 3.2, DEC-99).

A recorded outcome, date, animal link or ET number used to be overwritten with no reason, and only the names of the
fields changed were kept. Now the change is refused (422) without a reason; with one, the old and new values are kept
with the reason, who and when, and the change reaches the figures and the linked predictions.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import (CalvingRecord, Embryo, EmbryoObservation, ETTransfer, IVFBatch, IVMBatch, OPUSession,
                        PregnancyCheck, Prediction, ProtocolLog, RecipientEvaluation, SynchronizationEnrollment)
from app.services.corrections import key_fields
from tests.et_numbers import next_et_number

from .two_organizations import add_user, headers, login

TODAY = date.today()
WHY = {"reason": "typed from the wrong sheet"}


def _day(days_ago: int) -> str:
    return (TODAY - timedelta(days=days_ago)).isoformat()


def _recipient(client, h):
    return client.post("/recipients/", headers=h, json={"tag_id": f"CORR-{next_et_number()}"}).json()["recipient_id"]


def _transfer(client, h, **fields):
    body = {"et_number": next_et_number(), "et_date": _day(40), "recipient_id": _recipient(client, h), **fields}
    created = client.post("/transfers/", headers=h, json=body)
    assert created.status_code == 201, created.text
    return created.json()


def _refused(response) -> dict:
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "correction_reason_required", detail
    return detail


def _corrections(client, h, **where):
    listed = client.get("/corrections/", headers=h, params=where)
    assert listed.status_code == 200, listed.text
    return listed.json()["items"]


def test_the_key_fields_are_dates_outcomes_animal_links_and_the_et_number():
    """Measurements, statuses and notes stay freely editable; a new date or link column is covered without a list."""
    assert key_fields(ETTransfer) == {"et_number", "et_date", "pc1_date", "pc1_result", "pc2_date", "pc2_result",
                                      "fetal_sexing", "recipient_id", "embryo_id",
                                      "follow_up_lost_on",  # lost to follow-up, migration 033
                                      "estrus_date"}  # the observed estrus date, migration 039 (FR4.27)
    assert key_fields(PregnancyCheck) == {"check_date", "result", "transfer_id"}
    assert key_fields(CalvingRecord) == {"calving_date", "outcome", "calf_sex", "transfer_id"}
    assert key_fields(Embryo) == {"donor_id", "sire_id", "opu_id", "ivf_batch_id", "opu_date", "freezing_date",
                                  "storage_end_date",  # the bank's end date, migration 029
                                  "released_on"}  # the release, migration 050 (set only by the release)
    assert key_fields(OPUSession) == {"donor_id", "opu_date"}
    assert key_fields(IVFBatch) == {"ivf_date", "opu_id", "ivm_batch_id", "sire_id"}
    assert key_fields(IVMBatch) == {"ivm_date", "opu_id"}
    assert key_fields(ProtocolLog) == {"step_date", "transfer_id", "enrollment_id"}
    assert key_fields(SynchronizationEnrollment) == {"start_date", "recipient_id", "transfer_id",
                                                     "outcome", "ended_on"}  # how the cycle ended, migration 035
    assert key_fields(RecipientEvaluation) == {"evaluation_date", "recipient_id", "transfer_id"}
    assert key_fields(EmbryoObservation) == {"observation_date", "embryo_id"}


def test_at_35_a_recorded_outcome_changes_only_with_a_reason_and_the_figures_follow(client, auth_headers):
    _transfer(client, auth_headers, pc1_result="Open", pc1_date=_day(10))  # another transfer, so the figures exist
    t = _transfer(client, auth_headers, pc1_result="Pregnant", pc1_date=_day(10))
    path = f"/transfers/{t['transfer_id']}"

    def pregnant():
        stages = client.get("/analytics/funnel", headers=auth_headers).json()["stages"]
        return next(stage["count"] for stage in stages if stage["stage"] == "Pregnant")

    before = pregnant()
    assert _refused(client.put(path, headers=auth_headers, json={"pc1_result": "Open"}))["fields"] == ["pc1_result"]
    _refused(client.put(path, headers=auth_headers, json={"pc1_result": "Open"}, params={"reason": "  "}))
    assert client.get(path, headers=auth_headers).json()["pc1_result"] == "Pregnant"
    changed = client.put(path, headers=auth_headers, json={"pc1_result": "Open"}, params=WHY)
    assert changed.status_code == 200 and changed.json()["pc1_result"] == "Open", changed.text
    assert [(c["record_type"], c["field"], c["old_value"], c["new_value"], c["reason"], c["corrected_by"])
            for c in _corrections(client, auth_headers, transfer_id=t["transfer_id"])] == [
        ("et_transfer", "pc1_result", "Pregnant", "Open", WHY["reason"], "admin")]
    assert pregnant() == before - 1


def test_filling_a_blank_or_editing_a_measurement_needs_no_reason(client, auth_headers):
    t = _transfer(client, auth_headers, bc_score=3, cl_measure_mm=10)
    path = f"/transfers/{t['transfer_id']}"
    filled = client.put(path, headers=auth_headers, json={"pc1_result": "Pregnant", "pc1_date": _day(10)})
    assert filled.status_code == 200, filled.text
    measured = client.put(path, headers=auth_headers, json={"bc_score": 3.5, "cl_measure_mm": 12.25})
    assert measured.status_code == 200, measured.text
    same = client.put(path, headers=auth_headers, json={"pc1_result": "Pregnant", "et_date": t["et_date"]})
    assert same.status_code == 200, same.text
    assert _corrections(client, auth_headers, transfer_id=t["transfer_id"]) == []


def _check(client, h):
    t = _transfer(client, h)
    check = client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=h,
                        json={"check_date": _day(10), "result": "Open"})
    assert check.status_code == 201, check.text
    return "PATCH", f"/vet/pregnancy-checks/{check.json()['check_id']}", {"result": "Pregnant"}, check.json()["check_id"]


def _calving(client, h):
    t = _transfer(client, h)
    calving = client.post(f"/vet/transfers/{t['transfer_id']}/calving", headers=h,
                          json={"outcome": "Abortion", "recorded_as": "Abort 120 days"})
    assert calving.status_code == 201, calving.text
    return "PATCH", f"/vet/calving/{calving.json()['calving_id']}", {"outcome": "Stillbirth"}, calving.json()["calving_id"]


def _session(client, h):
    donor = client.post("/donors/", headers=h, json={"tag_id": f"CORR-D-{next_et_number()}"}).json()["donor_id"]
    session = client.post("/opu-sessions/", headers=h, json={"donor_id": donor, "opu_date": "2026-01-10"})
    assert session.status_code == 201, session.text
    return session.json()["opu_id"]


def _opu(client, h):
    opu = _session(client, h)
    return "PUT", f"/opu-sessions/{opu}", {"opu_date": "2026-01-09"}, opu


def _ivm(client, h, opu=None):
    opu = opu or _session(client, h)
    ivm = client.post(f"/lab/opu-sessions/{opu}/ivm-batches", headers=h, json={"ivm_date": "2026-01-10"})
    assert ivm.status_code == 201, ivm.text
    return "PATCH", f"/lab/ivm-batches/{ivm.json()['ivm_batch_id']}", {"ivm_date": "2026-01-11"}, ivm.json()["ivm_batch_id"]


def _ivf(client, h):
    opu = _session(client, h)
    ivm = _ivm(client, h, opu)[3]
    batch = client.post("/ivf-batches/", headers=h, json={"opu_id": opu, "ivf_date": "2026-01-11", "ivm_batch_id": ivm})
    assert batch.status_code == 201, batch.text
    return "PUT", f"/ivf-batches/{batch.json()['ivf_batch_id']}", {"ivf_date": "2026-01-12"}, batch.json()["ivf_batch_id"]


def _embryo(client, h):
    embryo = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable",
                                                       "opu_date": "2026-01-10"})
    assert embryo.status_code == 201, embryo.text
    return "PUT", f"/embryos/{embryo.json()['embryo_id']}", {"opu_date": "2026-01-09"}, embryo.json()["embryo_id"]


def _observation(client, h):
    embryo = _embryo(client, h)[3]
    seen = client.post(f"/lab/embryos/{embryo}/observations", headers=h,
                       json={"observation_date": "2026-01-17", "day_number": 7})
    assert seen.status_code == 201, seen.text
    return ("PATCH", f"/lab/observations/{seen.json()['observation_id']}", {"observation_date": "2026-01-18"},
            seen.json()["observation_id"])


def _treatment(client, h):
    t = _transfer(client, h)
    log = client.post("/protocol-logs/", headers=h, json={"transfer_id": t["transfer_id"], "step_date": _day(50),
                                                          "step_name": "GnRH"})
    assert log.status_code == 201, log.text
    return "PUT", f"/protocol-logs/{log.json()['log_id']}", {"step_date": _day(49)}, log.json()["log_id"]


def _enrollment(client, h):
    protocol = client.post("/protocols/", headers=h, json={"name": f"CORR-P-{next_et_number()}"}).json()["protocol_id"]
    enrolled = client.post("/vet/enrollments", headers=h, json={"recipient_id": _recipient(client, h),
                                                                "protocol_id": protocol, "start_date": _day(0)})
    assert enrolled.status_code == 201, enrolled.text
    return ("PATCH", f"/vet/enrollments/{enrolled.json()['enrollment_id']}", {"start_date": _day(1)},
            enrolled.json()["enrollment_id"])


def _evaluation(client, h):
    evaluated = client.post(f"/vet/recipients/{_recipient(client, h)}/evaluations", headers=h,
                            json={"evaluation_date": _day(41)})
    assert evaluated.status_code == 201, evaluated.text
    return ("PATCH", f"/vet/evaluations/{evaluated.json()['evaluation_id']}", {"evaluation_date": _day(42)},
            evaluated.json()["evaluation_id"])


@pytest.mark.parametrize("make,record_type,field", [
    (_check, "pregnancy_check", "result"), (_calving, "calving_record", "outcome"),
    (_opu, "opu_session", "opu_date"), (_ivm, "ivm_batch", "ivm_date"), (_ivf, "ivf_batch", "ivf_date"),
    (_embryo, "embryo", "opu_date"), (_observation, "embryo_observation", "observation_date"),
    (_treatment, "protocol_log", "step_date"), (_enrollment, "synchronization_enrollment", "start_date"),
    (_evaluation, "recipient_evaluation", "evaluation_date"),
])
def test_every_clinical_record_needs_a_reason_to_change_a_key_field(client, auth_headers, make, record_type, field):
    method, path, body, record_id = make(client, auth_headers)
    _refused(client.request(method, path, headers=auth_headers, json=body))
    changed = client.request(method, path, headers=auth_headers, json=body, params=WHY)
    assert changed.status_code == 200, changed.text
    kept = _corrections(client, auth_headers, record_type=record_type, record_id=record_id)
    assert [(c["field"], c["new_value"], c["reason"]) for c in kept] == [(field, body[field], WHY["reason"])]


def test_an_opu_session_s_donors_are_one_key_field_single_or_pooled(client, auth_headers):
    opu = _session(client, auth_headers)
    first = client.get(f"/opu-sessions/{opu}", headers=auth_headers).json()["donor_id"]
    other = client.post("/donors/", headers=auth_headers, json={"tag_id": f"CORR-D-{next_et_number()}"}).json()["donor_id"]
    pooled = {"donor_ids": [first, other]}
    assert _refused(client.put(f"/opu-sessions/{opu}", headers=auth_headers, json=pooled))["fields"] == ["donors"]
    assert client.put(f"/opu-sessions/{opu}", headers=auth_headers, json=pooled, params=WHY).status_code == 200
    [kept] = _corrections(client, auth_headers, record_type="opu_session", record_id=opu)
    assert (kept["field"], kept["old_value"], kept["new_value"]) == ("donors", str(first), f"{first}, {other}")


def test_a_corrected_first_check_result_reaches_the_predictions_that_recorded_it(
        client, auth_headers, db_session, admin_org_id):
    t = _transfer(client, auth_headers)
    check = client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=auth_headers,
                        json={"check_date": _day(10), "result": "Pregnant"}).json()
    recorded, unrecorded = (Prediction(organization_id=admin_org_id, transfer_id=t["transfer_id"], model_name="test",
                                       probability=Decimal("0.6"), actual_outcome=outcome)
                            for outcome in ("Pregnant", None))
    db_session.add_all([recorded, unrecorded])
    db_session.flush()
    path = f"/vet/pregnancy-checks/{check['check_id']}"
    _refused(client.patch(path, headers=auth_headers, json={"result": "Open"}))
    assert client.patch(path, headers=auth_headers, json={"result": "Open"}, params=WHY).status_code == 200
    db_session.expire_all()
    assert (recorded.actual_outcome, unrecorded.actual_outcome) == ("Open", None)
    kept = {(c["record_type"], c["field"], c["old_value"], c["new_value"])
            for c in _corrections(client, auth_headers, transfer_id=t["transfer_id"])}
    assert {("pregnancy_check", "result", "Pregnant", "Open"), ("prediction", "actual_outcome", "Pregnant", "Open")} <= kept
    # Voiding the check that gave the result: the transfer has no first-check result, and the prediction no outcome.
    assert client.delete(path, headers=auth_headers, params={"reason": "entered twice"}).status_code == 204
    db_session.expire_all()
    assert recorded.actual_outcome is None


def test_the_reason_is_on_the_case_timeline_and_in_the_case_audit(client, auth_headers):
    t = _transfer(client, auth_headers)
    moved = client.put(f"/transfers/{t['transfer_id']}", headers=auth_headers, json={"et_date": _day(41)}, params=WHY)
    assert moved.status_code == 200, moved.text
    timeline = client.get(f"/case-timeline/{t['transfer_id']}/timeline", headers=auth_headers).json()
    assert [(c["field"], c["old_value"], c["new_value"], c["reason"]) for c in timeline["corrections"]] == [
        ("et_date", _day(40), _day(41), WHY["reason"])]
    assert timeline["audit"][0]["action"] == "correction" and timeline["audit"][0]["details"]["reason"] == WHY["reason"]


def test_corrections_are_read_by_those_who_read_the_record(client, auth_headers, db_session, admin_org_id):
    method, path, body, opu = _opu(client, auth_headers)
    client.request(method, path, headers=auth_headers, json=body, params=WHY)
    t = _transfer(client, auth_headers)
    client.put(f"/transfers/{t['transfer_id']}", headers=auth_headers, json={"et_date": _day(41)}, params=WHY)
    add_user(db_session, admin_org_id, "corr_vet", "veterinarian")
    vet = headers(login(client, "corr_vet"))
    assert client.get("/corrections/", headers=vet, params={"record_type": "opu_session", "record_id": opu}).status_code == 403
    assert len(_corrections(client, vet, transfer_id=t["transfer_id"])) == 1
    assert client.get("/corrections/", headers=vet).status_code == 422
    # A voided case's corrections go with it: administrators only, who ask.
    client.delete(f"/transfers/{t['transfer_id']}", headers=auth_headers, params={"reason": "entered twice"})
    assert client.get("/corrections/", headers=vet, params={"transfer_id": t["transfer_id"]}).status_code == 404
    assert len(_corrections(client, auth_headers, transfer_id=t["transfer_id"], include_voided=True)) == 1


def test_a_correction_refreshes_the_cached_figures_whatever_the_clock(db_session, admin_org_id):
    """Analytics and QC are cached until the records change. A correction changes them even when the corrected
    record's update time cannot show it: a clock counting whole seconds gives a create and a correction the same time."""
    from app.models import RecordCorrection
    from app.services import analytics_data, qc_data

    def fingerprints():
        return analytics_data._fingerprint(db_session, admin_org_id), qc_data._fingerprint(db_session, admin_org_id)

    before = fingerprints()
    db_session.add(RecordCorrection(organization_id=admin_org_id, record_type="et_transfer", record_id=1,
                                    field="et_date", old_value="2026-01-01", new_value="2026-01-02", reason="a test"))
    db_session.flush()
    after = fingerprints()
    assert before[0] != after[0] and before[1] != after[1]
