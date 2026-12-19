"""Regression: pregnancy checks due reach the bell of those who do or oversee them (DEC-170; SRS FR4.12, FR4.21, FR4.37).

The owner, 8 December: when a first check (PC1), a recheck or a second check (PC2) is due, the veterinarian, the
embryologist and the administrator are told. Before, only the home pages counted them (the veterinarian's "due", the
administrator's "overdue", nothing for the embryologist) and the bell said nothing. The groups come from the worklist's
own rows, so the bell and the worklist cannot disagree.
"""
from app.models import ETTransfer

from .test_vet_worklist import _ago, _transfer
from .two_organizations import add_user, headers, login


def _checks(client, h):
    response = client.get("/notifications/checks", headers=h)
    assert response.status_code == 200, response.text
    return response.json()


def test_dec170_each_check_due_is_grouped_for_the_bell_as_the_worklist_lists_it(client, auth_headers, db_session,
                                                                                admin_org_id):
    org = admin_org_id
    t = {
        "first due": _transfer(db_session, org, 30), "first due 2": _transfer(db_session, org, 26),
        "first overdue": _transfer(db_session, org, 70), "too early": _transfer(db_session, org, 10),
        "lost to follow-up": _transfer(db_session, org, 70, follow_up_lost_on=_ago(5), follow_up_lost_reason="Sold"),
        "recheck overdue": _transfer(db_session, org, 50, (30, "Recheck")),
        "recheck due": _transfer(db_session, org, 40, (5, "Recheck")),
        "second": _transfer(db_session, org, 90, (60, "Pregnant")),
        "open": _transfer(db_session, org, 60, (30, "Open")),
    }
    body = _checks(client, auth_headers)
    groups = {a["key"]: a for a in body["alerts"]}
    assert list(groups) == ["pc1_overdue", "recheck_overdue", "pc1_due", "recheck_due", "pc2_to_schedule"]
    ids = {key: set(a["transfer_ids"]) for key, a in groups.items()}
    assert ids == {"pc1_overdue": {t["first overdue"].transfer_id}, "recheck_overdue": {t["recheck overdue"].transfer_id},
                   "pc1_due": {t["first due"].transfer_id, t["first due 2"].transfer_id},
                   "recheck_due": {t["recheck due"].transfer_id}, "pc2_to_schedule": {t["second"].transfer_id}}
    assert groups["pc1_due"]["count"] == 2 and set(groups["pc1_due"]["et_numbers"]) == {
        t["first due"].et_number, t["first due 2"].et_number}
    assert [groups[k]["severity"] for k in groups] == ["critical", "critical", "warning", "warning", "info"]
    assert all(a["link"] == "/activity" for a in body["alerts"])
    assert "25 to 60 days" in groups["pc1_due"]["detail"] and "PC1" in groups["pc1_due"]["title"]
    assert "PC2" in groups["pc2_to_schedule"]["title"]

    # The worklist lists exactly these transfers: the two cannot disagree.
    listed = client.get("/vet/worklist", headers=auth_headers).json()["checks"]
    assert {c["transfer_id"] for c in listed} == set().union(*ids.values())

    # A transfer that leaves the worklist (here lost to follow-up) leaves the bell at once.
    record = db_session.get(ETTransfer, t["first overdue"].transfer_id)
    record.follow_up_lost_on, record.follow_up_lost_reason = _ago(1), "Sold"
    db_session.flush()
    assert "pc1_overdue" not in {a["key"] for a in _checks(client, auth_headers)["alerts"]}


def test_dec170_the_vet_the_embryologist_and_the_administrator_are_told_and_no_one_else(client, auth_headers, db_session,
                                                                                        admin_org_id):
    _transfer(db_session, admin_org_id, 30)
    for role in ("veterinarian", "embryologist", "organization_admin", "et team"):
        user = add_user(db_session, admin_org_id, f"bell_{role.replace(' ', '_')}", role)
        body = _checks(client, headers(login(client, user.username)))
        assert [a["key"] for a in body["alerts"]] == ["pc1_due"], role
    for role in ("researcher", "viewer"):
        user = add_user(db_session, admin_org_id, f"bell_{role}", role)
        assert client.get("/notifications/checks", headers=headers(login(client, user.username))).status_code == 403
    assert client.get("/notifications/checks").status_code == 401


def test_dec170_with_nothing_due_the_bell_has_no_check_alert(client, auth_headers):
    assert _checks(client, auth_headers)["alerts"] == []
