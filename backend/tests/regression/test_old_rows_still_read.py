"""SRS REL-10, FR2.49 beyond transfers (demo critical path step 16, DEC-107): a stored OPU session or IVF batch that
breaks an entry rule written later is still listed, opened, exported and counted; only new entries meet the rule.

Transfers are covered by test_transfer_list_with_invalid_rows.py (with ``data_issues``), and every response model by
test_integrity_and_errors.py::test_answers_carry_no_creation_rules. This reads the old rows through the routes the
laboratory screens and the dashboard use. Embryos are left out: the database refuses the same rules (CHECK
constraints), so no such embryo can be stored.
"""
from datetime import date

import pytest

from app.models.donor import Donor
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession

DAY = date(2025, 4, 7)


@pytest.fixture
def old_rows(db_session, admin_org_id):
    donor = Donor(organization_id=admin_org_id, tag_id="REL10-D1")
    db_session.add(donor)
    db_session.flush()
    # 12 oocytes graded of 8 recovered, and 9 recovered of 6 follicles: both refused for a new session.
    session = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=DAY, total_follicles=6,
                         oocytes_recovered=9, grade_a_oocytes=6, grade_b_oocytes=6)
    db_session.add(session)
    db_session.flush()
    # 7 blastocysts of 4 cleaved: refused for a new batch.
    batch = IVFBatch(organization_id=admin_org_id, opu_id=session.opu_id, ivf_date=DAY, oocytes_used=9,
                     cleaved_embryos=4, blastocysts=7)
    db_session.add(batch)
    db_session.flush()
    return {"session": session, "batch": batch, "donor": donor}


def _ok(client, headers, url):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, f"{url}: {response.status_code} {response.text[:200]}"
    return response


def test_rel_10_an_old_opu_session_and_batch_are_listed_and_opened(client, auth_headers, old_rows):
    s, b = old_rows["session"], old_rows["batch"]
    assert s.opu_id in {r["opu_id"] for r in _ok(client, auth_headers, "/opu-sessions/?page_size=100").json()["items"]}
    assert _ok(client, auth_headers, f"/opu-sessions/{s.opu_id}").json()["oocytes_recovered"] == 9
    assert b.ivf_batch_id in {r["ivf_batch_id"] for r in _ok(client, auth_headers, "/ivf-batches/?page_size=100").json()["items"]}
    assert _ok(client, auth_headers, f"/ivf-batches/{b.ivf_batch_id}").json()["blastocysts"] == 7


@pytest.mark.parametrize("url", ["/lab/board", "/lab/inventory", "/dashboard/kpis", "/dashboard/funnel",
                                 "/dashboard/alerts", "/dashboard/pipeline", "/reports/export/opu-sessions"])
def test_rel_10_the_screens_that_count_them_still_load(client, auth_headers, old_rows, url):
    _ok(client, auth_headers, url)


def test_rel_10_its_donor_summary_and_processing_still_load(client, auth_headers, old_rows):
    _ok(client, auth_headers, f"/lab/donors/{old_rows['donor'].donor_id}/summary")
    _ok(client, auth_headers, f"/lab/opu-sessions/{old_rows['session'].opu_id}/processing")


def test_rel_10_an_old_row_can_still_be_edited_where_the_edit_breaks_nothing(client, auth_headers, old_rows):
    s = old_rows["session"]
    response = client.put(f"/opu-sessions/{s.opu_id}", headers=auth_headers, params={"version": s.version},
                          json={"notes": "read again in 2026"})
    assert response.status_code == 200, response.text


def test_rel_10_new_entries_still_meet_the_rules(client, auth_headers, old_rows):
    refused = client.post("/opu-sessions/", headers=auth_headers, json={
        "donor_id": old_rows["donor"].donor_id, "opu_date": "2025-04-08", "oocytes_recovered": 8,
        "grade_a_oocytes": 6, "grade_b_oocytes": 6})
    assert refused.status_code == 422 and "exceed" in refused.text
    refused = client.post("/ivf-batches/", headers=auth_headers, json={
        "opu_id": old_rows["session"].opu_id, "oocytes_used": 9, "cleaved_embryos": 4, "blastocysts": 7})
    assert refused.status_code == 422 and "blastocysts cannot exceed cleaved_embryos" in refused.text
