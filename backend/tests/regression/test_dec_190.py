"""The bell keeps what each person cleared on the server (the review's item 15, DEC-190)."""
from app.auth import view_as
from tests.regression.two_organizations import add_user, headers, login

MARKS = {"alerts": ["pc1_due|3 due"], "waiting": {"messages": 2}, "checks": ["first:overdue:12"],
         "orders": ["order:ivf:7:1:2026-12-01:overdue:yours"]}


def test_what_a_person_cleared_follows_them_and_is_theirs_alone(client, auth_headers, db_session, admin_org_id):
    assert client.get("/notifications/seen", headers=auth_headers).json() == {"alerts": [], "waiting": {}, "checks": [], "orders": []}
    saved = client.put("/notifications/seen", headers=auth_headers, json=MARKS)
    assert saved.status_code == 200, saved.text
    # Another computer: the same account reads the same marks.
    assert client.get("/notifications/seen", headers=auth_headers).json() == MARKS
    # Saved again, the marks are replaced, not added to.
    client.put("/notifications/seen", headers=auth_headers, json={**MARKS, "orders": []})
    assert client.get("/notifications/seen", headers=auth_headers).json()["orders"] == []

    # A colleague's bell is their own.
    add_user(db_session, admin_org_id, "bell_vet", "veterinarian")
    db_session.commit()
    vet = headers(login(client, "bell_vet"))
    assert client.get("/notifications/seen", headers=vet).json()["alerts"] == []


def test_the_marks_keep_their_limits(client, auth_headers):
    assert client.put("/notifications/seen", headers=auth_headers, json={**MARKS, "extra": 1}).status_code == 422
    assert client.put("/notifications/seen", headers=auth_headers, json={**MARKS, "alerts": ["x" * 601]}).status_code == 422
    assert client.put("/notifications/seen", headers=auth_headers,
                      json={**MARKS, "waiting": {"messages": -1}}).status_code == 422


def test_viewing_as_another_role_keeps_nothing(client, auth_headers):
    seen_as = {**auth_headers, view_as.HEADER: "veterinarian"}
    assert client.put("/notifications/seen", headers=seen_as, json=MARKS).status_code == 403
    client.get("/auth/me", headers=auth_headers)
    assert client.get("/notifications/seen", headers=auth_headers).json()["alerts"] == []


def test_a_visitor_is_not_offered_ivf_as_a_service(client, admin_org_id):
    # IVF is a step of an embryo transfer, not a service of its own (owner, 13 December).
    lead = {"name": "Visitor IVF", "email": "visitor@example.org", "phone": "+92 300 1112224", "message": "We want calves next season.",
            "farm": "Test farm"}
    assert client.post("/public/inquiries", json={**lead, "service": "IVF"}).status_code == 422
    assert client.post("/public/inquiries", json={**lead, "service": "Embryo transfer"}).status_code == 201
