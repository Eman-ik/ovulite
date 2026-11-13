"""Record integrity and quality control, checked live (SEC-14, FR2.13, FR8.7)."""
import pytest

from tests.e2e.helpers import known_gap, unique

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
    embryo = client.post("/embryos/", headers=lab, json={"donor_id": donor["donor_id"], "stage": 7, "grade": 1})
    assert embryo.status_code == 201, embryo.text
    refused = client.put(f"/embryos/{embryo.json()['embryo_id']}", headers=lab, json={"stage": 99})
    assert refused.status_code == 422, "an edit used to reach the database's own check and answer 500"


def test_fr10_11_fr10_7_an_export_describes_itself_and_runs_no_formula(client, headers):
    lab = headers["embryologist"]
    tag = unique("=QA")
    donor = client.post("/donors/", headers=lab, json={"tag_id": tag}).json()
    assert client.post("/embryos/", headers=lab, json={"donor_id": donor["donor_id"], "stage": 7}).status_code == 201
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


@known_gap("FR2.13", "3.2")
def test_fr2_13_delete_keeps_the_record(client, admin):
    created = client.post("/technicians/", headers=admin, json={"name": unique("QA technician")})
    assert created.status_code == 201
    technician_id = created.json()["technician_id"]
    client.delete(f"/technicians/{technician_id}", headers=admin)
    kept = client.get(f"/technicians/{technician_id}", headers=admin)
    assert kept.status_code == 200 and kept.json().get("active") is False


def test_fr8_7_only_administrators_run_qc(client, headers):
    assert client.post("/qc/run", headers=headers["veterinarian"]).status_code == 403
    assert client.post("/qc/run", headers=headers["admin"]).status_code == 200
