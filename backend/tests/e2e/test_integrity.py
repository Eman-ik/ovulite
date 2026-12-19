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


def test_fr8_2_fr8_6_fr8_8_fr8_14_a_strange_month_is_found_raised_once_and_resolved(client, headers, admin):
    """Phase 7f (DEC-144), on PostgreSQL: the real records hold 11 operator months, one short, so the run stops and says
    why (FR8.8). A twelfth, with every CL measured twice the others', is Critical; an administrator acknowledges and
    resolves it (FR8.6); later runs do not raise it again (FR8.14). Only administrators act; an embryologist reads no
    alert about a person (FR7.27). Its transfers are voided at the end, and leave quality control with them."""
    vet = headers["veterinarian"]
    before = client.get("/qc/summary", headers=admin).json()
    if before["observations"] < before["observations_required"]:
        stopped = client.post("/qc/run", headers=admin).json()
        assert stopped["stopped"] is True and "12 are needed" in stopped["reason"], stopped
        assert client.get("/qc/anomalies", headers=admin, params={"status": "Open"}).json()["alerts"] == []
    operator = client.post("/technicians/", headers=vet, json={"name": unique("QA operator")}).json()
    made = []
    for day in range(1, 13):
        cow = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-QC")}).json()
        transfer = client.post("/transfers/", headers=vet, json={
            "et_number": next_et_number(), "et_date": f"2026-01-{day:02d}", "recipient_id": cow["recipient_id"],
            "technician_id": operator["technician_id"], "cl_measure_mm": 34, "pc1_result": "Open", "pc1_date": "2026-02-25"})
        assert transfer.status_code == 201, transfer.text
        made.append(transfer.json())
    run = client.post("/qc/run", headers=admin).json()
    assert run["stopped"] is False and run["new_alerts"] >= 1, run
    subject = f"technician:{operator['technician_id']}"
    alerts = client.get("/qc/anomalies", headers=admin).json()["alerts"]
    alert = next(a for a in alerts if a["entity_id"] == subject and a["metric"] == "avg_cl_measure")
    assert alert["severity"] == "critical" and alert["metric_value"] > alert["expected_high"], alert
    assert any("Operators worked in different months" in c for c in alert["cautions"])  # FR8.17, on the real records
    lab = headers["embryologist"]
    theirs = client.get("/qc/anomalies", headers=lab).json()
    assert theirs["operator_alerts_hidden"] is True and not [a for a in theirs["alerts"] if a["entity_type"] == "operator"]
    assert client.post("/qc/alerts", headers=lab, json={"fingerprint": alert["fingerprint"]}).status_code == 403
    acknowledged = client.post("/qc/alerts", headers=admin, json={"fingerprint": alert["fingerprint"], "note": "QA live check"})
    assert acknowledged.status_code == 201 and acknowledged.json()["status"] == "Acknowledged", acknowledged.text
    assert client.post("/qc/alerts", headers=admin, json={"fingerprint": alert["fingerprint"]}).status_code == 409
    resolved = client.post(f"/qc/alerts/{acknowledged.json()['alert_id']}/resolve", headers=admin,
                           json={"resolution": "QA live check: reviewed, no action needed"})
    assert resolved.status_code == 200 and resolved.json()["status"] == "Resolved", resolved.text
    again = client.post("/qc/run", headers=admin).json()
    assert again["new_alerts"] == 0 and again["run_key"] == run["run_key"], again
    seen = {a["fingerprint"]: a for a in client.get("/qc/anomalies", headers=admin).json()["alerts"]}
    assert seen[alert["fingerprint"]]["status"] == "Resolved" and seen[alert["fingerprint"]]["first_run_key"] == run["run_key"]
    report = client.get("/reports/export/qc-audit", headers=admin)
    assert report.status_code == 200 and run["run_key"] in report.text and "reviewed" in report.text, report.text[:300]
    for transfer in made:
        voided = client.delete(f"/transfers/{transfer['transfer_id']}", headers=vet, params={"reason": "QA live check"})
        assert voided.status_code == 204, voided.text
    after = client.get("/qc/summary", headers=admin).json()
    assert after["observations"] == before["observations"]


def test_fr8_16_one_history_for_a_person_recorded_twice(client, headers, admin):
    vet = headers["veterinarian"]
    old, new = (client.post("/technicians/", headers=vet, json={"name": unique("QA twice")}).json() for _ in range(2))
    url = f"/technicians/{old['technician_id']}/same-person"
    body = {"same_person_as_id": new["technician_id"], "reason": "QA: the same person under a new name"}
    assert client.post(url, headers=vet, json=body).status_code == 403  # administrators only
    linked = client.post(url, headers=admin, json=body, params={"version": old["version"]})
    assert linked.status_code == 200 and linked.json()["same_person_as_id"] == new["technician_id"], linked.text
    assert client.post(url, headers=admin, json=body, params={"version": old["version"]}).status_code == 409  # a stale screen
    assert client.post(url, headers=admin, json={"same_person_as_id": None}).json()["same_person_as_id"] is None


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


def test_fr5_23_fr5_14_fr5_24_the_registry_and_monitoring_on_the_real_records(client, headers, admin):
    """Phase 7g (DEC-145), on PostgreSQL: the version in use is registered as serving; only an administrator changes one;
    monitoring says how many outcomes it has, and the training rate stands beside the programme's since."""
    researcher = headers["researcher"]
    registry = client.get("/predict/models", headers=researcher)
    assert registry.status_code == 200, registry.text
    serving = {v["kind"]: v for v in registry.json()["versions"] if v["status"] == "serving"}
    if "pregnancy" in serving:
        info = client.get("/predict/model-info", headers=admin).json()
        assert info["model_version"] == serving["pregnancy"]["version"] and info["model_sha256"] == serving["pregnancy"]["sha256"]
        rate = client.get("/predict/performance", headers=researcher).json()["training_rate"]
        assert rate["training_n"] and "Trained on" in rate["statement"] and rate["programme_n"] > 0
        again = client.post(f"/predict/models/{serving['pregnancy']['model_version_id']}/serve", headers=admin, json={"reason": "already"})
        assert again.status_code == 409
    for role in ("researcher", "veterinarian", "embryologist"):
        assert client.post("/predict/retrain-requests/check", headers=headers[role]).status_code == 403
    assert client.get("/predict/models", headers=headers["veterinarian"]).status_code == 403
    body = client.get("/predict/monitoring", headers=researcher).json()
    for window in body["windows"]:
        for part in ("recent", "baseline"):
            figures = window[part]
            assert (figures["brier_score"] is None) == (figures["outcomes"] < figures["required"])
    checked = client.post("/predict/retrain-requests/check", headers=admin)
    assert checked.status_code == 200 and checked.json()["message"]


def test_fr6_20_an_embryo_is_described_by_its_id_and_fr9_16_a_retracted_paper_is_marked(client, headers, admin):
    lab = headers["embryologist"]
    embryo = client.post("/embryos/", headers=lab, json={"origin": "Brought in", "stage": 7, "grade": 1}).json()
    described = client.get(f"/embryos/{embryo['embryo_id']}/description", headers=headers["veterinarian"])
    assert described.status_code == 200, described.text
    parts = {x["title"]: x["text"] for x in described.json()["parts"]}
    assert parts["AI grade (decision support)"] == "No AI grade: no image of this embryo has been graded."
    assert "donor" in parts["Not recorded"]
    text = ("The trial recorded quinoa husk bedding in recipients over two seasons and described the housing, the feeding and the "
            "heat detection in detail. Quinoa husk bedding increased the pregnancy rate of recipients in this trial.")
    paper = client.post("/literature/documents", headers=headers["admin"], json={"title": unique("QA paper"), "authors": "QA", "year": 2021,
                        "source_url": "https://example.org/qa", "source_kind": "peer_reviewed", "rights": "QA only", "content": text + " " + unique("QA")})
    assert paper.status_code == 201, paper.text
    url = f"/literature/documents/{paper.json()['document_id']}/retraction"
    assert client.put(url, headers=headers["veterinarian"], json={"retracted_on": "2026-01-05", "note": "QA notice"}).status_code == 403
    assert client.put(url, headers=headers["admin"], json={"retracted_on": "2026-01-05", "note": "QA live check: retraction notice"}).status_code == 200
    answer = client.post("/literature/query", headers=headers["researcher"], json={"question": "Does quinoa husk bedding change the pregnancy rate?"}).json()
    assert paper.json()["document_id"] not in {c["document_id"] for c in answer["citations"]}
