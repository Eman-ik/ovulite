"""Laboratory records, checked live on PostgreSQL (schema proposal change 1, migration 021, DEC-94; SRS FR3.9, FR3.12;
the frozen embryo bank, migration 029, FR3.16 to FR3.20).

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
    created = client.post("/opu-sessions/", headers=headers["veterinarian"], json={"opu_date": "2026-01-15", "donor_ids": donors,
                                                                                   "oocytes_recovered": 18})
    assert created.status_code == 201, created.text
    assert created.json()["pooled"] is True and [d["donor_id"] for d in created.json()["donors"]] == donors
    for donor in donors:
        listed = _all_sessions(client, lab, donor_id=donor)
        assert [s["opu_id"] for s in listed] == [created.json()["opu_id"]]
        summary = client.get(f"/lab/donors/{donor}/summary", headers=lab).json()
        assert summary["pooled_sessions"] == 1 and summary["oocytes_recovered_total"] == 18


def test_fr3_16_to_3_20_a_frozen_embryo_waits_in_one_straw_until_its_thaw(client, headers):
    """Migration 029 (DEC-101), on PostgreSQL: one embryo per straw, a frozen embryo is transferred only after its thaw
    is recorded, and the thaw frees the straw (BR3.20)."""
    from datetime import date, datetime, timedelta, timezone

    from tests.et_numbers import next_et_number

    lab, vet = headers["embryologist"], headers["veterinarian"]
    straw = client.post("/storage-locations/", headers=lab, json={"tank": unique("QA-TANK").replace("_", "-"), "canister": "C",
                                                                  "cane": "1", "position": "1"})
    assert straw.status_code == 201, straw.text
    embryos = [client.post("/embryos/", headers=lab, json={"origin": "Brought in", "stage": 7, "grade": 1, "fresh_or_frozen": "Frozen",
                                                           "status": "Frozen"}).json()["embryo_id"] for _ in range(2)]
    day = (date.today() - timedelta(days=1)).isoformat()
    first = client.post(f"/embryos/{embryos[0]}/moves", headers=lab,
                        json={"to_location_id": straw.json()["location_id"], "moved_on": day})
    assert first.status_code == 201, first.text
    second = client.post(f"/embryos/{embryos[1]}/moves", headers=lab,
                         json={"to_location_id": straw.json()["location_id"], "moved_on": day})
    assert second.status_code == 409 and "one embryo per straw" in second.text
    recipient = client.post("/recipients/", headers=vet, json={"tag_id": unique("QA-BANK")}).json()["recipient_id"]
    transfer = {"et_number": next_et_number(), "et_date": date.today().isoformat(), "recipient_id": recipient,
                "embryo_id": embryos[0]}
    refused = client.post("/transfers/", headers=vet, json=transfer)
    assert refused.status_code == 409 and "Record its thaw first" in refused.text
    thawed = client.post(f"/embryos/{embryos[0]}/thaw", headers=vet, json={
        "thawed_at": (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(), "survived": True})
    assert thawed.status_code == 201 and thawed.json()["status"] == "Thawed", thawed.text
    assert client.post("/transfers/", headers=vet, json=transfer).status_code == 201
    # The straw is free again for the other embryo.
    assert client.post(f"/embryos/{embryos[1]}/moves", headers=lab,
                       json={"to_location_id": straw.json()["location_id"], "moved_on": day}).status_code == 201
