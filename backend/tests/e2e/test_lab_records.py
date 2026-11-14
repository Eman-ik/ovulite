"""Laboratory records, checked live on PostgreSQL (schema proposal change 1, migration 021, DEC-94; SRS FR3.9, FR3.12).

The workbook's 135 pooled OPU sessions (two cows' oocytes collected together) were held back because a session could
hold one donor. They are now imported with their donors, and a pooled session counts for each of its donors, flagged.
"""
import pytest

from tests.e2e.helpers import unique

pytestmark = pytest.mark.e2e


def _all_sessions(client, headers, **params):
    items, page = [], 1
    while True:
        body = client.get("/opu-sessions/", headers=headers, params={"page": page, "page_size": 100, **params}).json()
        items += body["items"]
        if page >= body["pages"]:
            return items
        page += 1


def test_fr3_12_the_imported_pooled_sessions_keep_their_donors(client, headers):
    pooled = [s for s in _all_sessions(client, headers["embryologist"]) if s["pooled"]]
    assert len(pooled) >= 135
    assert all(s["donor_id"] is None and len(s["donors"]) >= 2 and s["donor_tag"].endswith("(pooled)") for s in pooled)


def test_fr3_9_a_pooled_session_counts_for_each_donor_flagged(client, headers):
    lab = headers["embryologist"]
    donors = [client.post("/donors/", headers=lab, json={"tag_id": unique("QA-POOL")}).json()["donor_id"] for _ in range(2)]
    created = client.post("/opu-sessions/", headers=lab, json={"opu_date": "2026-01-15", "donor_ids": donors,
                                                               "oocytes_recovered": 18})
    assert created.status_code == 201, created.text
    assert created.json()["pooled"] is True and [d["donor_id"] for d in created.json()["donors"]] == donors
    for donor in donors:
        listed = _all_sessions(client, lab, donor_id=donor)
        assert [s["opu_id"] for s in listed] == [created.json()["opu_id"]]
        summary = client.get(f"/lab/donors/{donor}/summary", headers=lab).json()
        assert summary["pooled_sessions"] == 1 and summary["oocytes_recovered_total"] == 18
