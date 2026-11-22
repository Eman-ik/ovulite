"""Record integrity and quality control, checked live (SEC-14, FR2.13, FR2.46, FR2.47, FR8.7, REL-8)."""
import pytest

from tests.e2e.helpers import unique
from tests.et_numbers import next_et_number

pytestmark = pytest.mark.e2e


def test_sec14_update_rejects_unknown_fields(client, headers, admin):
    """Closed by PLAN 2.6: an unknown field is refused by name, and nothing is saved."""
    donor = client.get("/donors/", headers=admin, params={"page_size": 1}).json()["items"][0]
    response = client.put(f"/donors/{donor['donor_id']}", headers=headers["embryologist"],
                          json={"bogus_field": "x", "notes": "changed by a refused update"})
    assert response.status_code == 422
    assert [e["loc"] for e in response.json()["detail"]] == [["body", "bogus_field"]]
    after = client.get(f"/donors/{donor['donor_id']}", headers=admin).json()
    assert after.get("notes") == donor.get("notes")


def test_sec14_an_update_meets_the_rules_of_a_new_record(client, headers):
    lab = headers["embryologist"]
    donor = client.post("/donors/", headers=lab, json={"tag_id": unique("QA-D")}).json()
    assert client.put(f"/donors/{donor['donor_id']}", headers=lab, json={"tag_id": None}).status_code == 422
    embryo = client.post("/embryos/", headers=lab, json={"origin": "Brought in", "donor_id": donor["donor_id"], "stage": 7, "grade": 1})
    assert embryo.status_code == 201, embryo.text
    refused = client.put(f"/embryos/{embryo.json()['embryo_id']}", headers=lab, json={"stage": 99})
    assert refused.status_code == 422, "an edit used to reach the database's own check and answer 500"


def test_fr10_11_fr10_7_an_export_describes_itself_and_runs_no_formula(client, headers):
    lab = headers["embryologist"]
    tag = unique("=QA")
    donor = client.post("/donors/", headers=lab, json={"tag_id": tag}).json()
    assert client.post("/embryos/", headers=lab, json={"origin": "Brought in", "donor_id": donor["donor_id"], "stage": 7}).status_code == 201
    exported = client.get("/reports/export/embryos", headers=lab)
    assert exported.status_code == 200
    lines = exported.text.splitlines()
    assert lines[0].startswith("# Ovulite export: embryos")
    assert any(line.startswith("# Generated: ") for line in lines) and any(line.startswith("# Rows: ") for line in lines)
    assert "# Filters: none: every record" in lines
    assert f",'{tag}," in exported.text and f",{tag}," not in exported.text


def test_sec18_a_fixed_message_carries_the_request_id(client, admin):
    response = client.get("/donors/0", headers=admin)
    assert response.status_code == 404
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_fr2_13_delete_keeps_the_record(client, admin):
    """Closed by migration 026 (DEC-98): a technician history may refer to is deactivated, never deleted."""
    created = client.post("/technicians/", headers=admin, json={"name": unique("QA technician")})
    assert created.status_code == 201
    technician_id = created.json()["technician_id"]
    client.delete(f"/technicians/{technician_id}", headers=admin)
    kept = client.get(f"/technicians/{technician_id}", headers=admin)
    assert kept.status_code == 200 and kept.json().get("active") is False


def test_fr8_7_only_administrators_run_qc(client, headers):
    assert client.post("/qc/run", headers=headers["veterinarian"]).status_code == 403
    assert client.post("/qc/run", headers=headers["admin"]).status_code == 200


def test_fr8_6_a_qc_alert_is_acknowledged_then_resolved(client, headers, admin):
    """Migration 031 (DEC-103), on PostgreSQL: an administrator acknowledges an Open alert from the real records and
    resolves it, saying how; the lab sees it Resolved. Only administrators act (FR8.7)."""
    listed = client.get("/qc/anomalies", headers=admin)
    assert listed.status_code == 200, listed.text
    open_alerts = [a for a in listed.json()["alerts"] if a["status"] == "Open" and a["fingerprint"]]
    if not open_alerts:
        pytest.skip("this database's records raise no Open QC alert to act on")
    alert = open_alerts[0]
    lab = headers["embryologist"]
    assert client.post("/qc/alerts", headers=lab, json={"fingerprint": alert["fingerprint"]}).status_code == 403
    acknowledged = client.post("/qc/alerts", headers=admin, json={"fingerprint": alert["fingerprint"],
                                                                  "note": "QA live check"})
    assert acknowledged.status_code == 201 and acknowledged.json()["status"] == "Acknowledged", acknowledged.text
    assert client.post("/qc/alerts", headers=admin, json={"fingerprint": alert["fingerprint"]}).status_code == 409
    alert_id = acknowledged.json()["alert_id"]
    resolved = client.post(f"/qc/alerts/{alert_id}/resolve", headers=admin,
                           json={"resolution": "QA live check: reviewed, no action needed"})
    assert resolved.status_code == 200 and resolved.json()["status"] == "Resolved", resolved.text
    seen = {a["fingerprint"]: a for a in client.get("/qc/anomalies", headers=lab).json()["alerts"]}
    assert seen[alert["fingerprint"]]["status"] == "Resolved"
    assert seen[alert["fingerprint"]]["resolution"] == "QA live check: reviewed, no action needed"


def test_fr2_48_an_imported_question_is_answered_then_closed(client, headers, admin):
    """Migration 032 (DEC-104), on PostgreSQL: a veterinarian records the vet team's answer to a real imported question;
    only an administrator closes it, saying what was done."""
    vet = headers["veterinarian"]
    queue = client.get("/review-flags/", headers=vet, params={"status": "Open", "limit": 5})
    assert queue.status_code == 200, queue.text
    if not queue.json()["items"]:
        pytest.skip("this database has no Open review flag")
    flag = queue.json()["items"][0]
    assert client.get("/review-flags/", headers=headers["embryologist"]).status_code == 403
    answered = client.post(f"/review-flags/{flag['flag_id']}/answer", headers=vet,
                           json={"answer": "QA live check: the vet team's answer"})
    assert answered.status_code == 200 and answered.json()["status"] == "Answered", answered.text
    assert client.post(f"/review-flags/{flag['flag_id']}/close", headers=vet,
                       json={"action_taken": "QA live check"}).status_code == 403
    closed = client.post(f"/review-flags/{flag['flag_id']}/close", headers=admin,
                         json={"action_taken": "QA live check: nothing to change"})
    assert closed.status_code == 200 and closed.json()["status"] == "Closed", closed.text
    on_case = client.get("/review-flags/", headers=vet, params={"transfer_id": flag["transfer_id"]}).json()["items"]
    assert any(f["flag_id"] == flag["flag_id"] and f["status"] == "Closed" for f in on_case)


def test_fr4_20_a_recipient_that_could_not_be_checked_is_lost_to_follow_up(client, headers, admin):
    """Migration 033 (DEC-105), on PostgreSQL: lost to follow-up with a reason; no check follows; an administrator
    clears it only as a correction with a reason."""
    vet = headers["veterinarian"]
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-LOST")}).json()["recipient_id"]
    created = client.post("/transfers/", headers=vet, json={"et_number": next_et_number(), "et_date": "2026-01-15",
                                                           "recipient_id": recipient})
    assert created.status_code == 201, created.text
    url = f"/vet/transfers/{created.json()['transfer_id']}/lost-to-follow-up"
    lost = client.post(url, headers=vet, json={"lost_on": "2026-02-01", "reason": "Died", "note": "QA live check"})
    assert lost.status_code == 200 and lost.json()["follow_up_lost_reason"] == "Died", lost.text
    check = client.post(f"/vet/transfers/{created.json()['transfer_id']}/pregnancy-checks", headers=vet,
                        json={"check_date": "2026-02-10", "result": "Pregnant", "method": "Blood Test (P4)"})
    assert check.status_code == 409
    assert client.delete(url, headers=admin).status_code == 422
    cleared = client.delete(url, headers=admin, params={"reason": "QA live check: recorded on the wrong transfer"})
    assert cleared.status_code == 200 and cleared.json()["follow_up_lost_on"] is None, cleared.text


def test_fr2_47_a_voided_transfer_is_kept_and_left_out(client, headers, admin):
    """Migration 026 (DEC-98), on PostgreSQL: a transfer entered in error is voided with a reason, leaves the lists,
    stays readable by an administrator, and its ET number can be used again."""
    vet = headers["veterinarian"]
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-VOID")}).json()["recipient_id"]
    et_number = next_et_number()
    created = client.post("/transfers/", headers=vet, json={"et_number": et_number, "et_date": "2026-01-15",
                                                           "recipient_id": recipient})
    assert created.status_code == 201, created.text
    transfer_id = created.json()["transfer_id"]
    assert client.delete(f"/transfers/{transfer_id}", headers=vet).status_code == 422
    assert client.delete(f"/transfers/{transfer_id}", headers=vet, params={"reason": "entered twice"}).status_code == 204
    assert client.get(f"/transfers/{transfer_id}", headers=vet).status_code == 404
    assert client.get("/transfers/", headers=admin, params={"et_number": et_number}).json()["total"] == 0
    shown = client.get(f"/transfers/{transfer_id}", headers=admin, params={"include_voided": True})
    assert shown.status_code == 200 and shown.json()["void_reason"] == "entered twice"
    assert any(i["id"] == transfer_id for i in client.get("/admin/voided", headers=admin).json()["items"])



def test_fr2_46_a_recorded_result_changes_only_with_a_reason(client, headers):
    """Migration 027 (DEC-99), on PostgreSQL: AT-35. A recorded first-check result is not overwritten without a reason;
    with one, the old and new values are kept with the reason and shown with the case."""
    vet = headers["veterinarian"]
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-CORR")}).json()["recipient_id"]
    created = client.post("/transfers/", headers=vet, json={"et_number": next_et_number(), "et_date": "2026-01-15",
                                                           "recipient_id": recipient, "pc1_date": "2026-02-14",
                                                           "pc1_result": "Pregnant"})
    assert created.status_code == 201, created.text
    path = f"/transfers/{created.json()['transfer_id']}"
    refused = client.put(path, headers=vet, json={"pc1_result": "Open"})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "correction_reason_required", refused.text
    assert client.get(path, headers=vet).json()["pc1_result"] == "Pregnant"
    changed = client.put(path, headers=vet, json={"pc1_result": "Open"}, params={"reason": "read from the wrong row"})
    assert changed.status_code == 200 and changed.json()["pc1_result"] == "Open", changed.text
    kept = client.get("/corrections/", headers=vet, params={"transfer_id": created.json()["transfer_id"]}).json()["items"]
    assert [(c["field"], c["old_value"], c["new_value"], c["reason"]) for c in kept] == [
        ("pc1_result", "Pregnant", "Open", "read from the wrong row")]


def test_rel8_the_second_of_two_saves_is_refused_with_who_and_when(client, headers, admin):
    """Migration 028 (DEC-100), on PostgreSQL: AT-38. Two people edit the same transfer; the save made from the older
    version is refused with who changed the record and when, and the first save stands."""
    vet = headers["veterinarian"]
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-VER")}).json()["recipient_id"]
    created = client.post("/transfers/", headers=vet, json={"et_number": next_et_number(), "et_date": "2026-01-15",
                                                           "recipient_id": recipient, "cl_measure_mm": 10})
    assert created.status_code == 201, created.text
    path, read = f"/transfers/{created.json()['transfer_id']}", created.json()["version"]
    first = client.put(path, headers=admin, json={"cl_measure_mm": 12}, params={"version": read})
    assert first.status_code == 200 and first.json()["version"] == read + 1, first.text
    second = client.put(path, headers=vet, json={"cl_measure_mm": 14}, params={"version": read})
    assert second.status_code == 409, second.text
    detail = second.json()["detail"]
    assert detail["code"] == "changed_since_read" and detail["changed_at"] and detail["version"] == read + 1
    assert float(client.get(path, headers=vet).json()["cl_measure_mm"]) == 12
