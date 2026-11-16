"""Regression: sign-up reasons and consultation requests (SRS FR1.12, FR1.25, FR10.3; migration 030, PLAN step 3.2,
DEC-102).

A prospective client signed up with a name, an email and a password only, and could not ask for a consultation. Now a
sign-up gives a phone, a farm or business name and a required reason, which the approval queue shows; an approved viewer
sends consultation requests and sees their status; administrators see them and mark them handled.
"""
from app.models import AuditEvent, User

from .two_organizations import add_user, headers, login

SIGN_UP = {"username": "prospect@example.com", "email": "prospect@example.com", "password": "Prospect!2026x",
           "full_name": "A Prospect", "phone": "+92 300 1234567", "business_name": "Green Valley Dairy"}


def test_fr1_12_a_sign_up_needs_a_reason_which_the_approval_queue_shows(client, auth_headers):
    refused = client.post("/auth/register", json=SIGN_UP)
    assert refused.status_code == 422 and "why you are signing up" in refused.text
    assert client.post("/auth/register", json={**SIGN_UP, "signup_reason": "  "}).status_code == 422
    made = client.post("/auth/register", json={**SIGN_UP, "signup_reason": "We want embryos for 40 heifers"})
    assert made.status_code == 201, made.text
    queued = client.get("/admin/users", headers=auth_headers, params={"search": "prospect"}).json()["items"]
    row = next(u for u in queued if u["username"] == SIGN_UP["username"])
    assert (row["approval_status"], row["signup_reason"], row["phone"], row["business_name"]) == (
        "pending", "We want embryos for 40 heifers", "+92 300 1234567", "Green Valley Dairy")


def test_fr1_25_a_viewer_asks_for_a_consultation_and_sees_it_handled(client, auth_headers, db_session, admin_org_id):
    viewer = add_user(db_session, admin_org_id, "consult_viewer", "viewer")
    viewer.phone, viewer.business_name = "+92 300 7654321", "Hill Farm"
    db_session.flush()
    add_user(db_session, admin_org_id, "consult_other", "viewer")
    add_user(db_session, admin_org_id, "consult_vet", "veterinarian")
    me, other, vet = (headers(login(client, name)) for name in ("consult_viewer", "consult_other", "consult_vet"))

    assert client.post("/consultations/", headers=me, json={"message": "hi"}).status_code == 422
    sent = client.post("/consultations/", headers=me, json={"message": "We would like to discuss 20 transfers"})
    assert sent.status_code == 201 and sent.json()["status"] == "Open", sent.text
    assert client.post("/consultations/", headers=vet, json={"message": "staff do not ask"}).status_code == 403
    assert [c["request_id"] for c in client.get("/consultations/mine", headers=me).json()] == [sent.json()["request_id"]]
    assert client.get("/consultations/mine", headers=other).json() == []
    assert client.get("/consultations/", headers=me).status_code == 403

    listed = client.get("/consultations/", headers=auth_headers).json()
    row = next(c for c in listed if c["request_id"] == sent.json()["request_id"])
    assert (row["requester"], row["requester_phone"], row["requester_business"]) == (
        "consult_viewer", "+92 300 7654321", "Hill Farm")
    handled = client.patch(f"/consultations/{row['request_id']}", headers=auth_headers, json={"status": "Handled"})
    assert handled.status_code == 200 and handled.json()["handled_at"], handled.text
    assert client.get("/consultations/mine", headers=me).json()[0]["status"] == "Handled"
    # Handling a request changes no other record: the viewer is still an active viewer.
    db_session.expire_all()
    account = db_session.query(User).filter_by(username="consult_viewer").one()
    assert (account.role, account.active) == ("viewer", True)
    audited = db_session.query(AuditEvent).filter_by(target_type="consultation_request",
                                                     target_id=str(row["request_id"])).count()
    assert audited == 2  # sent, then handled (FR10.3)
