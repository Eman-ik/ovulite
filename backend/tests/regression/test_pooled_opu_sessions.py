"""Regression: several donors per OPU session (schema proposal change 1, migration 021, PLAN step 3.2, DEC-94).

`opu_sessions.donor_id` held one donor, so the 135 sessions where the lab pooled two cows' oocytes could not be
stored. A session now lists its donors in `opu_session_donors`, in the order recorded. The owner's rule (SRS FR3.9,
OI-6): a pooled session counts for each of its donors, flagged as pooled, and its totals are never split.
"""
from datetime import date

from app.models import Donor, OPUSession, OPUSessionDonor

from .two_organizations import add_organization

DAY = "2026-01-15"


def _donors(db_session, organization_id, *tags):
    rows = [Donor(organization_id=organization_id, tag_id=tag, breed="Holstein Friesian") for tag in tags]
    db_session.add_all(rows)
    db_session.flush()
    return [row.donor_id for row in rows]


def _session(client, headers, **fields):
    # Every session here is on one day, some with the same donor: confirmed, as a person would (DEC-206 asks).
    return client.post("/opu-sessions/", headers=headers, params={"confirm_mismatch": True}, json={"opu_date": DAY, **fields})


def test_a_pooled_session_lists_its_donors_in_the_order_recorded(client, auth_headers, db_session, admin_org_id):
    first, second = _donors(db_session, admin_org_id, "POOL-612", "POOL-2/4")
    created = _session(client, auth_headers, donor_ids=[second, first], oocytes_recovered=23)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["pooled"] is True and body["donor_id"] is None
    assert [(d["donor_id"], d["position"]) for d in body["donors"]] == [(second, 1), (first, 2)]
    assert body["donor_tag"] == "POOL-2/4 + POOL-612 (pooled)"
    # The total stays on the session: nothing records how it splits.
    assert body["oocytes_recovered"] == 23
    links = db_session.query(OPUSessionDonor).filter_by(opu_id=body["opu_id"]).all()
    assert all(link.oocytes_recovered is None for link in links)


def test_a_single_donor_session_works_as_before(client, auth_headers, db_session, admin_org_id):
    (donor,) = _donors(db_session, admin_org_id, "SINGLE-1")
    created = _session(client, auth_headers, donor_id=donor)
    assert created.status_code == 201, created.text
    assert created.json()["pooled"] is False and created.json()["donor_id"] == donor
    assert [d["donor_id"] for d in created.json()["donors"]] == [donor]
    # Code that still writes donor_id alone (the case intake, older tests) gets the donor row too.
    direct = OPUSession(organization_id=admin_org_id, donor_id=donor, opu_date=date(2026, 2, 1))
    db_session.add(direct)
    db_session.flush()
    assert direct.donor_ids == [donor]


def test_a_pooled_session_counts_for_each_donor_and_says_so(client, auth_headers, db_session, admin_org_id):
    first, second = _donors(db_session, admin_org_id, "COUNT-A", "COUNT-B")
    pooled = _session(client, auth_headers, donor_ids=[first, second], oocytes_recovered=20).json()["opu_id"]
    own = _session(client, auth_headers, donor_id=first, oocytes_recovered=5).json()["opu_id"]
    for donor, expected in ((first, {pooled, own}), (second, {pooled})):
        listed = client.get("/opu-sessions/", headers=auth_headers, params={"donor_id": donor}).json()["items"]
        assert {s["opu_id"] for s in listed} == expected
    summary = client.get(f"/lab/donors/{second}/summary", headers=auth_headers).json()
    assert summary["opu_sessions"] == 1 and summary["pooled_sessions"] == 1
    assert summary["oocytes_recovered_total"] == 20 and summary["oocytes_recovered_in_pooled_sessions"] == 20
    assert "pooled" in summary["note"]
    kpis = client.get("/dashboard/kpis", headers=auth_headers,
                      params={"donor_id": first, "date_from": "2026-01-01", "date_to": "2026-01-31"}).json()["kpis"]
    oocytes = next(k for k in kpis if k["key"] == "oocytes_recovered")
    assert oocytes["value"] == 25 and "1 pooled session" in oocytes["detail"]


def test_the_donors_are_checked(client, auth_headers, db_session, admin_org_id):
    first, second = _donors(db_session, admin_org_id, "CHECK-A", "CHECK-B")
    other = add_organization(db_session, "pooled-elsewhere")
    (foreign,) = _donors(db_session, other.organization_id, "ELSEWHERE-1")
    for body in ({}, {"donor_ids": []}, {"donor_ids": [first, first]},
                 {"donor_id": first, "donor_ids": [first, second]}, {"donor_ids": [first, foreign]},
                 {"donor_ids": [first, 999999]}):
        refused = _session(client, auth_headers, **body)
        assert refused.status_code == 422, (body, refused.text)
        # The test client shares one session across requests; a real request's session is closed after a refusal.
        for instance in list(db_session.new):
            if instance in db_session:
                db_session.expunge(instance)


def test_an_update_changes_the_donors(client, auth_headers, db_session, admin_org_id):
    first, second, third = _donors(db_session, admin_org_id, "MOVE-A", "MOVE-B", "MOVE-C")
    opu_id = _session(client, auth_headers, donor_id=first).json()["opu_id"]
    # A session's donors are a recorded animal link: changing them needs a reason (FR2.46, migration 027).
    why = {"reason": "the second donor was left off the sheet"}
    pooled = client.put(f"/opu-sessions/{opu_id}", headers=auth_headers, json={"donor_ids": [second, first]}, params=why)
    assert pooled.status_code == 200, pooled.text
    assert pooled.json()["donor_id"] is None and [d["donor_id"] for d in pooled.json()["donors"]] == [second, first]
    single = client.put(f"/opu-sessions/{opu_id}", headers=auth_headers, json={"donor_id": third}, params=why)
    assert single.status_code == 200, single.text
    assert single.json()["donor_id"] == third and [d["donor_id"] for d in single.json()["donors"]] == [third]
    assert single.json()["pooled"] is False
