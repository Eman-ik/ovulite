"""Record integrity and quality control, checked live (SEC-14, FR2.13, FR8.7)."""
import pytest

from tests.e2e.helpers import known_gap, unique

pytestmark = pytest.mark.e2e


@known_gap("SEC-14", "2.6")
def test_sec14_update_rejects_unknown_fields(client, headers, admin):
    donor = client.get("/donors/", headers=admin, params={"page_size": 1}).json()["items"][0]
    response = client.put(f"/donors/{donor['donor_id']}", headers=headers["embryologist"],
                          json={"bogus_field": "x", "notes": donor.get("notes")})
    assert response.status_code == 422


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
